"""Keep the few-shot prefix caches of several subjects, within a token budget, dropping the least recently used.

One cached prefix per subject means a service that moves between subjects rebuilds a prefix on every switch (two to
seven seconds on a laptop). Keeping a handful lets a demonstration, or any workload that revisits subjects, answer
from cache. The budget bounds the memory: each cached token costs about 115 KB on the 3B model and 131 KB on the 8B.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from typing import Any


class PrefixCacheLRU:
    def __init__(self, max_tokens: int):
        if max_tokens < 0:
            raise ValueError("max_tokens must not be negative")
        self.max_tokens = max_tokens
        self._items: OrderedDict[str, tuple[Any, int]] = OrderedDict()

    @property
    def tokens(self) -> int:
        return sum(n for _, n in self._items.values())

    def __contains__(self, subject: str) -> bool:
        return subject in self._items

    def __len__(self) -> int:
        return len(self._items)

    def get(self, subject: str, build: Callable[[], tuple[Any, int]]) -> tuple[Any, int, bool]:
        """(cache, prefix tokens, built now?). Builds and stores on a miss, then evicts the least recently used
        subjects until the total fits the budget; the subject just asked for is never evicted."""
        if subject in self._items:
            self._items.move_to_end(subject)
            cache, n = self._items[subject]
            return cache, n, False
        cache, n = build()
        self._items[subject] = (cache, n)
        while self.tokens > self.max_tokens and len(self._items) > 1:
            self._items.popitem(last=False)
        return cache, n, True

    def clear(self) -> None:
        self._items.clear()
