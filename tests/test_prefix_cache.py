import pytest

from study.prefix_cache import PrefixCacheLRU


def builder(log, name, n):
    def build():
        log.append(name)
        return f"cache-{name}", n

    return build


def test_a_revisited_subject_comes_from_cache_and_is_not_rebuilt():
    log, lru = [], PrefixCacheLRU(1000)
    assert lru.get("geo", builder(log, "geo", 300)) == ("cache-geo", 300, True)
    lru.get("bio", builder(log, "bio", 300))
    assert lru.get("geo", builder(log, "geo", 300)) == ("cache-geo", 300, False)
    assert log == ["geo", "bio"]


def test_the_least_recently_used_subject_is_dropped_to_stay_within_budget():
    log, lru = [], PrefixCacheLRU(700)
    lru.get("a", builder(log, "a", 300))
    lru.get("b", builder(log, "b", 300))
    lru.get("a", builder(log, "a", 300))  # a is now the most recent
    lru.get("c", builder(log, "c", 300))  # 900 > 700: b goes, not a
    assert "a" in lru and "c" in lru and "b" not in lru and lru.tokens == 600


def test_one_prefix_larger_than_the_budget_is_still_kept_while_in_use():
    lru = PrefixCacheLRU(100)
    cache, n, built = lru.get("law", builder([], "law", 2400))
    assert built and n == 2400 and len(lru) == 1
    lru.get("geo", builder([], "geo", 50))
    assert "law" not in lru and len(lru) == 1


def test_a_zero_budget_behaves_like_a_single_slot_and_negative_is_refused():
    lru = PrefixCacheLRU(0)
    lru.get("a", builder([], "a", 10))
    lru.get("b", builder([], "b", 10))
    assert len(lru) == 1 and "b" in lru
    with pytest.raises(ValueError):
        PrefixCacheLRU(-1)
