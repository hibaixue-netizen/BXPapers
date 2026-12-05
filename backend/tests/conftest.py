"""Isolate tests from the demo database by pointing RGW_DB_PATH at a temp file.

This must run before `app.config` is imported (which reads the env var), so it
executes at conftest import time.
"""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="rgw_test_")
os.environ["RGW_DB_PATH"] = str(Path(_tmp) / "test.db")
