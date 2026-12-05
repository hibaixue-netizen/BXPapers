from __future__ import annotations

import sqlite3
import time
import uuid
from contextlib import contextmanager

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories(
  id TEXT PRIMARY KEY, parent_id TEXT, name TEXT NOT NULL,
  ord INTEGER DEFAULT 0, created_at TEXT
);
CREATE TABLE IF NOT EXISTS documents(
  id TEXT PRIMARY KEY, category_id TEXT NOT NULL,
  title TEXT, authors TEXT, year INTEGER, venue TEXT, doi TEXT,
  file_path TEXT, lang TEXT, parse_status TEXT DEFAULT '待解析',
  parse_error TEXT, has_text_layer INTEGER DEFAULT 1,
  anchorable INTEGER DEFAULT 1, size INTEGER DEFAULT 0, created_at TEXT
);
CREATE TABLE IF NOT EXISTS docpages(
  doc_id TEXT NOT NULL, page INTEGER NOT NULL, para INTEGER NOT NULL,
  text TEXT NOT NULL, PRIMARY KEY(doc_id, page, para)
);
CREATE TABLE IF NOT EXISTS cards(
  doc_id TEXT PRIMARY KEY, research_question TEXT, method TEXT,
  data TEXT, conclusion TEXT, limitations TEXT
);
CREATE TABLE IF NOT EXISTS tasks(
  id TEXT PRIMARY KEY, name TEXT, category_id TEXT, run_index INTEGER,
  status TEXT DEFAULT '进行中', stage TEXT, progress INTEGER DEFAULT 0,
  started_at TEXT, finished_at TEXT, duration_ms INTEGER,
  provider TEXT, params TEXT, seed INTEGER,
  doc_count INTEGER DEFAULT 0, gap_count INTEGER DEFAULT 0, topic_count INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS gaps(
  id TEXT PRIMARY KEY, task_id TEXT, category_id TEXT, run_index INTEGER,
  description TEXT, dimension TEXT, coverage_count INTEGER DEFAULT 0,
  consistency TEXT, confidence TEXT, is_inference INTEGER DEFAULT 0,
  note TEXT, ord INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS gap_evidence(
  gap_id TEXT, doc_id TEXT, page INTEGER, para INTEGER, quote TEXT, context TEXT
);
CREATE TABLE IF NOT EXISTS topics(
  id TEXT PRIMARY KEY, task_id TEXT, category_id TEXT, run_index INTEGER,
  statement TEXT, source_gap_ids TEXT, innovation TEXT, feasibility TEXT,
  data_basis TEXT, ord INTEGER DEFAULT 0,
  title_zh TEXT, title_en TEXT, research_question TEXT
);
CREATE TABLE IF NOT EXISTS topic_evidence(
  topic_id TEXT, doc_id TEXT, page INTEGER, para INTEGER, quote TEXT, context TEXT
);
CREATE TABLE IF NOT EXISTS reviews(
  key TEXT PRIMARY KEY, target_id TEXT, target_type TEXT,
  system_suggestion TEXT, suggestion_basis TEXT,
  decision TEXT, score INTEGER, comment TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS snapshots(
  id TEXT PRIMARY KEY, task_id TEXT, data TEXT, created_at TEXT
);
"""


def new_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:12]


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def init_db() -> None:
    with conn() as c:
        c.executescript(SCHEMA)
        # 轻量迁移：为既有库补齐 topics 新增列
        cols = {r["name"] for r in c.execute("PRAGMA table_info(topics)").fetchall()}
        for col in ("title_zh", "title_en", "research_question"):
            if col not in cols:
                c.execute(f"ALTER TABLE topics ADD COLUMN {col} TEXT")


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def rows(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    with conn() as c:
        return list(c.execute(sql, params).fetchall())


def one(sql: str, params: tuple = ()) -> sqlite3.Row | None:
    with conn() as c:
        return c.execute(sql, params).fetchone()
