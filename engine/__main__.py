"""Run the rules engine service: python -m engine [--db engine.db] [--port 8401]. Listens on localhost only."""
import argparse

import uvicorn

from engine.wiring import make_engine_app

ap = argparse.ArgumentParser()
ap.add_argument("--db", default="data/engine.db")
ap.add_argument("--port", type=int, default=8401)
a = ap.parse_args()
uvicorn.run(make_engine_app(a.db), host="127.0.0.1", port=a.port)
