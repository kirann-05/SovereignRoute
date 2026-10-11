import json
from pathlib import Path

import pytest

from scripts.models import CONFIGS, build_lock, not_cached, read_lock

REV = "a" * 40


def cache_with(*configs):
    """A stand-in for the local cache that holds the given configs at the revision REV."""
    repos = {CONFIGS[c] for c in configs}
    return lambda repo, revision: Path(f"/cache/{REV}") if repo in repos and revision in (None, REV) else None


def test_the_lock_records_the_cached_revision_of_each_model():
    lock = build_lock(cache_with("S_4bit", "L_4bit"))
    assert lock == {
        "S_4bit": {"repo": CONFIGS["S_4bit"], "revision": REV},
        "L_4bit": {"repo": CONFIGS["L_4bit"], "revision": REV},
    }


def test_a_model_that_is_not_cached_is_reported_and_left_out(capsys):
    assert "S_bf16" not in build_lock(cache_with("S_4bit"))
    assert "S_bf16" in capsys.readouterr().out


def test_models_missing_from_the_cache_are_found_by_revision():
    lock = build_lock(cache_with("S_4bit", "L_4bit"))
    assert not_cached(lock, cache_with("S_4bit", "L_4bit")) == []
    assert not_cached(lock, cache_with("S_4bit")) == ["L_4bit"]
    other_revision = lambda repo, revision: Path("/cache/" + "b" * 40) if revision is None else None  # noqa: E731
    assert not_cached(lock, other_revision) == ["S_4bit", "L_4bit"]


def test_a_lock_file_is_read_back_and_malformed_ones_are_refused(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"S_4bit": {"repo": "a/b", "revision": REV}}))
    assert read_lock(good) == {"S_4bit": {"repo": "a/b", "revision": REV}}
    for bad_entry in ({"repo": "a/b"}, {"repo": "a/b", "revision": "main"}, {"repo": "a/b", "revision": REV, "extra": 1}):
        bad = tmp_path / "bad.json"
        bad.write_text(json.dumps({"S_4bit": bad_entry}))
        with pytest.raises(ValueError, match="40-character"):
            read_lock(bad)
