"""Configuration is editable; no credentials or business data are embedded."""
import os
from pathlib import Path
import tomllib

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=False)


def load_config():
    path = Path(os.environ.get("UDYOG_CONFIG", str(ROOT / "config.toml")))
    with path.open("rb") as handle:
        return tomllib.load(handle)


def database_path():
    return Path(os.environ.get("UDYOG_DB_PATH", str(ROOT / "data" / "udyog.sqlite3")))
