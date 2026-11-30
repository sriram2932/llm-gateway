"""In-memory cache for repeated prompts.

The key is a hash of the prompt plus the model id, so the same
prompt sent to a different model is a different cache entry. A
cache hit returns the stored reply and costs nothing extra. The
cache lives only while the service runs. Restarting clears it.
"""

import hashlib


def cache_key(prompt, model_id):
    """Hash of prompt plus model id."""
    raw = f"{model_id}\n{prompt.strip()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class ResponseCache:
    """A small dict-backed cache with hit and miss counts."""

    def __init__(self):
        self._store = {}
        self.hits = 0
        self.misses = 0

    def get(self, prompt, model_id):
        """Return the cached reply dict, or None on a miss."""
        key = cache_key(prompt, model_id)
        if key in self._store:
            self.hits += 1
            return self._store[key]
        self.misses += 1
        return None

    def put(self, prompt, model_id, reply):
        """Store a reply for this prompt and model."""
        key = cache_key(prompt, model_id)
        self._store[key] = reply

    def stats(self):
        """Cache stats for GET /stats."""
        total = self.hits + self.misses
        return {
            "cache_hits": self.hits,
            "cache_misses": self.misses,
            "cache_size": len(self._store),
            "cache_hit_rate": round(self.hits / total, 4) if total else 0.0,
        }

    def clear(self):
        """Empty the cache and reset the counters."""
        self._store.clear()
        self.hits = 0
        self.misses = 0
