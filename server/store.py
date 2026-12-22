"""One JSON document per panel, in Redis if configured, otherwise a local file."""

import json
import os
import threading


class FileStore:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def _read(self):
        if not os.path.exists(self.path):
            return {}
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def load(self, name):
        return self._read().get(name) or {}

    def save(self, name, doc):
        with self.lock:
            everything = self._read()
            everything[name] = doc
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(everything, f)
            os.replace(self.path + ".tmp", self.path)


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


def open_store(config):
    return RedisStore(config.redis_url) if config.redis_url else FileStore(config.data_file)
