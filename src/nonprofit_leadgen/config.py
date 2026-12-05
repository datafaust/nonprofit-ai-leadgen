"""Optional checkout-local settings. Never discover or execute environment files."""
import os
from io import StringIO
from pathlib import Path

from dotenv import dotenv_values

# This repository uses src-layout/editable installs. Wheels have no checkout .env.
_PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ENV = _PACKAGE_DIR.parents[1] / '.env' if _PACKAGE_DIR.parent.name == 'src' else None
ENV_KEYS = ('OPENROUTER_API_KEY', 'OPENROUTER_MODEL', 'OPENROUTER_PROVIDER',
            'OPENROUTER_SEARCH_ENGINE', 'OPENROUTER_FETCH_ENGINE', 'OLLAMA_MODEL')
MAX_ENV_BYTES = 65536


def load_project_env():
    """Load supported literal values; existing environment values always take priority."""
    try:
        if PROJECT_ENV is None or not PROJECT_ENV.is_file():
            return
        with PROJECT_ENV.open('rb') as stream:
            raw = stream.read(MAX_ENV_BYTES + 1)
        if len(raw) > MAX_ENV_BYTES:
            raise ValueError()
        values = dotenv_values(stream=StringIO(raw.decode('utf-8-sig')), interpolate=False)
    except (OSError, UnicodeError, ValueError):
        raise ValueError('Cannot load project .env; check permissions, UTF-8 encoding and 64 KiB size limit') from None
    for key in ENV_KEYS:
        if values.get(key) is not None:
            os.environ.setdefault(key, values[key])
