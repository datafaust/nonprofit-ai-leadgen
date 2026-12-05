"""Synthetic streaming limits and bounded acquisition diagnostics; no live sites."""
import io
from unittest.mock import Mock

import pytest

from nonprofit_leadgen import email_grabber as email
from nonprofit_leadgen import verification as v
from nonprofit_leadgen import website_check as net

URL = 'https://example.org/'


def transport(monkeypatch, body, headers=None, failure=None):
    response = Mock(status=200)
    stream = io.BytesIO(body)
    response.read.side_effect = failure or stream.read
    response.getheader.side_effect = (headers or {'Content-Type':'text/html'}).get
    connection = Mock()
    connection.getresponse.return_value = response
    monkeypatch.setattr(net, 'resolve_public_ip', lambda *a: '93.184.216.34')
    monkeypatch.setattr(net, '_PinnedHTTPS', Mock(return_value=connection))
    return response, connection


@pytest.mark.parametrize('extra', [0, 1])
def test_stream_bound_with_and_without_declared_length(monkeypatch, extra):
    for declared in (False, True):
        limit = v.MAX_HTML_BYTES
        headers = {'Content-Type':'text/html'}
        if declared:
            headers['Content-Length'] = str(limit + extra)
        response, connection = transport(monkeypatch, b'x'*(limit+extra), headers)
        result = net._request_once(URL, limit)
        assert result.bytes_received == limit + extra
        assert len(result.body) == limit and result.too_large == bool(extra)
        assert result.declared_content_length == (str(limit+extra) if declared else None)
        assert sum(c.args[0] for c in response.read.call_args_list[:-1]) <= limit + 1
        assert max(c.args[0] for c in response.read.call_args_list) <= 64*1024
        connection.close.assert_called_once()


def test_large_html_only_verification_and_overflow_never_parsed(monkeypatch):
    monkeypatch.setattr(net, '_robots_policy', lambda *a: (None, 0))
    monkeypatch.setattr(net, '_wait_until', lambda *a: None)
    body = b'<p>Published services</p><!--' + b'x'*email.MAX_PAGE_BYTES + b'-->'
    transport(monkeypatch, body)
    with pytest.raises(net.FetchError, match='response size limit exceeded'):
        email._fetch_html(URL, 'example.org', {}, {}, lambda _: None)
    transport(monkeypatch, body)
    docs, rows, _ = v.acquire([URL], None, [])
    assert docs[0]['excerpts'] == ['Published services']
    assert rows[0]['bytes_received'] == len(body)
    assert rows[0]['http_status'] == 200 and rows[0]['content_type'] == 'text/html'
    assert rows[0]['requested_url'] == rows[0]['final_url'] == URL
    assert rows[0]['response_size_limit'] == 2*1024*1024
    assert rows[0]['failure_reason'] is None and rows[0]['acquisition_seconds'] >= 0
    transport(monkeypatch, b'x'*(v.MAX_HTML_BYTES+100))
    parser = Mock(side_effect=AssertionError('overflow must never reach parser'))
    monkeypatch.setattr(v, 'BlockParser', parser)
    docs, rows, _ = v.acquire([URL], None, [])
    assert not docs and rows[0]['failure_reason'] == 'response_too_large'
    assert rows[0]['bytes_received'] == v.MAX_HTML_BYTES+1
    parser.assert_not_called()


@pytest.mark.parametrize('body,mime,reason', [
    (b'<script>hidden only</script>', 'text/html', 'insufficient_usable_content'),
    (b'not HTML', 'application/pdf', 'unsupported_content_type')])
def test_content_failures_distinct(monkeypatch, body, mime, reason):
    monkeypatch.setattr(net, '_robots_policy', lambda *a: (None, 0))
    transport(monkeypatch, body, {'Content-Type':mime})
    docs, rows, _ = v.acquire([URL], None, [])
    assert not docs and rows[0]['failure_reason'] == reason


def test_partial_network_failure_retains_bounded_metadata(monkeypatch):
    response, _ = transport(monkeypatch, b'')
    response.read.side_effect = [b'x'*65536, TimeoutError()]
    monkeypatch.setattr(net, '_robots_policy', lambda *a: (None, 0))
    docs, rows, _ = v.acquire([URL], None, [])
    assert not docs and rows[0]['failure_reason'] == 'network_failure'
    assert rows[0]['bytes_received'] == 65536 and rows[0]['http_status'] == 200


def test_robots_blocks_page_and_records_no_page_bytes(monkeypatch):
    parser = Mock(); parser.can_fetch.return_value = False
    monkeypatch.setattr(net, '_robots_policy', lambda *a: (parser, 0))
    request = Mock(side_effect=AssertionError('robots denial must stop page request'))
    monkeypatch.setattr(net, '_request_once', request)
    docs, rows, _ = v.acquire([URL], None, [])
    assert not docs and rows[0]['failure_reason'] == 'robots_restriction'
    assert rows[0]['bytes_received'] == 0 and rows[0]['http_status'] is None
    request.assert_not_called()


def test_parsing_failure_is_distinct(monkeypatch):
    monkeypatch.setattr(v, '_fetch_html', Mock(return_value=(b'<p>text</p>', URL)))
    monkeypatch.setattr(v, 'BlockParser', Mock(side_effect=ValueError('synthetic')))
    docs, rows, _ = v.acquire([URL], None, [])
    assert not docs and rows[0]['failure_reason'] == 'parsing_failure'


def test_rejected_redirect_does_not_misattribute_previous_response(monkeypatch):
    monkeypatch.setattr(net, '_robots_policy', lambda *a: (None, 0))
    request = Mock(return_value=net.Response(302, 'https://other.example/contact', 'text/html', b'moved'))
    monkeypatch.setattr(net, '_request_once', request)
    docs, rows, _ = v.acquire([URL], None, [])
    assert not docs and rows[0]['failure_reason'] == 'destination_policy_restriction'
    assert rows[0]['final_url'] == 'https://other.example/contact'
    assert rows[0]['http_status'] is None and rows[0]['bytes_received'] == 0
    request.assert_called_once_with(URL, v.MAX_HTML_BYTES)
