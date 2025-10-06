import os
from typing import Optional

from dotenv import load_dotenv


# Load variables from a local .env if present. In deployment, platform env vars override.
load_dotenv(override=False)


def get_env(key: str, default: Optional[str] = None) -> Optional[str]:
    return os.getenv(key, default)


def get_finnhub_api_key() -> str:
    return get_env("FINNHUB_API_KEY")


