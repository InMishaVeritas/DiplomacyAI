"""Run the API service: python -m api [--db api.db] [--port 8400] [--engine http://127.0.0.1:8401] [--client client].

The admin key is read from the DIPLOMACYAI_ADMIN_KEY environment variable.
"""
import argparse
import os
import sys
from pathlib import Path

import httpx
import uvicorn

from api.wiring import make_api_app

ap = argparse.ArgumentParser()
ap.add_argument("--db", default="data/api.db")
ap.add_argument("--port", type=int, default=8400)
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--engine", default="http://127.0.0.1:8401")
ap.add_argument("--client", type=Path, default=None, help="folder of the web client, served at /play/")
a = ap.parse_args()
admin_key = os.environ.get("DIPLOMACYAI_ADMIN_KEY")
if not admin_key:
    sys.exit("Set DIPLOMACYAI_ADMIN_KEY")
app = make_api_app(httpx.Client(base_url=a.engine, timeout=30), a.db, admin_key, client_dir=a.client)
uvicorn.run(app, host=a.host, port=a.port, timeout_graceful_shutdown=3)   # do not wait out open long-polls
