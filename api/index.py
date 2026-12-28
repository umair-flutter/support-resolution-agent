"""Vercel entry point. Vercel runs this file as a Python serverless function.

Vercel's disk is read-only except /tmp, so the database lives there. It is
temporary: each new server instance starts again with fresh demo data.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DATA_DIR", "/tmp/data")

from app.main import factory  # noqa: E402

app = factory()
