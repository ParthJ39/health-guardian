"""Frontend configuration: where to reach the backend."""

import os

from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
# http -> ws, https -> wss
WS_BASE_URL = "ws" + API_BASE_URL.removeprefix("http")
