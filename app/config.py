"""Loads settings from the .env file. Other files import values from here."""
import os
from pathlib import Path

from dotenv import load_dotenv

# The project root is one folder above this file's folder (app/).
BASE_DIR = Path(__file__).resolve().parent.parent

# Read the .env file and put its values into environment variables.
load_dotenv(BASE_DIR / ".env")


def _require(name):
    """Return an environment variable, or stop with a clear message if it is missing."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing environment variable {name}. Check your .env file.")
    return value


REGISTRAR_API_URL = _require("REGISTRAR_API_URL")
REGISTRAR_API_KEY = _require("REGISTRAR_API_KEY")
HUB_HMAC_KEY = _require("HUB_HMAC_KEY")
FLASK_SECRET_KEY = _require("FLASK_SECRET_KEY")
DATABASE_PATH = BASE_DIR / "data" / "hub.db"