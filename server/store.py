"""One JSON document per name ("<panel>:<feature>"), in Redis if configured,
otherwise a SQLite file, so saving one thing doesn't rewrite everything else."""

import json
import os
import sqlite3
import threading


class SqliteStore:
    def __init__(self, path, import_from=None):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS docs (name TEXT PRIMARY KEY, body TEXT NOT NULL)")
        if import_from and os.path.exists(import_from):
            self._import(import_from)

    def _import(self, path):
        """Bring over the data file the server used to write, once. It is left as it was."""
        with self.lock:
            if self.db.execute("SELECT 1 FROM docs LIMIT 1").fetchone():
                return
            with open(path, encoding="utf-8") as f:
                everything = json.load(f)
            self.db.execute("BEGIN")
            self.db.executemany("INSERT INTO docs VALUES (?, ?)",
                                [(name, json.dumps(doc)) for name, doc in everything.items()])
            self.db.execute("COMMIT")

    def load(self, name):
        with self.lock:
            row = self.db.execute("SELECT body FROM docs WHERE name = ?", (name,)).fetchone()
        return json.loads(row[0]) if row else {}

    def save(self, name, doc):
        body = json.dumps(doc)
        with self.lock:
            self.db.execute("INSERT INTO docs VALUES (?, ?) "
                            "ON CONFLICT(name) DO UPDATE SET body = excluded.body", (name, body))

    def delete(self, name):
        with self.lock:
            self.db.execute("DELETE FROM docs WHERE name = ?", (name,))

    def close(self):
        with self.lock:
            self.db.close()


class RedisStore:
    def __init__(self, url):
        import redis

        self.redis = redis.Redis.from_url(url, decode_responses=True)
        self.redis.ping()

    def load(self, name):
        raw = self.redis.get("panel:" + name)
        return json.loads(raw) if raw else {}

    def save(self, name, doc):
        self.redis.set("panel:" + name, json.dumps(doc))

    def delete(self, name):
        self.redis.delete("panel:" + name)

    def close(self):
        self.redis.close()


def open_store(config):
    if config.redis_url:
        return RedisStore(config.redis_url)
    path, old = config.data_file, None
    if path.endswith(".json"):
        path, old = path[:-len(".json")] + ".db", path
    return SqliteStore(path, old)
