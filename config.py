"""WealthLens settings, read once from the .env file next to this file.

Real values live only in .env (ignored by git). See .env.example.
"""

import os

from dotenv import load_dotenv

# Find .env beside this file, so it works from any folder.
# Values already set in the real environment win over .env.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))


def _required(name):
    """Return the setting called name, or stop with a clear message if it is missing."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is missing. Copy .env.example to .env and fill it in.")
    return value


def _flag(name, default="false"):
    """Return True only when the setting is the word "true" (any case)."""
    return os.environ.get(name, default).strip().lower() == "true"


DATABASE_URL = _required("DATABASE_URL")
SECRET_KEY = _required("SECRET_KEY")
ENABLE_NAV = _flag("ENABLE_NAV")
