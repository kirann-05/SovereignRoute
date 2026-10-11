import hashlib

from study.verify_model import FileSpec, sha256_file, verify


def spec_for(path, data: bytes, lfs=True):
    return FileSpec(path, len(data), hashlib.sha256(data).hexdigest() if lfs else None)


def test_a_matching_snapshot_has_no_problems(tmp_path):
    (tmp_path / "config.json").write_bytes(b"{}")
    (tmp_path / "model.safetensors").write_bytes(b"weights" * 100)
    expected = [spec_for("config.json", b"{}", lfs=False), spec_for("model.safetensors", b"weights" * 100)]
    assert verify(expected, tmp_path) == []


def test_missing_truncated_and_corrupted_files_are_each_reported(tmp_path):
    good = b"weights" * 100
    (tmp_path / "truncated.safetensors").write_bytes(good[:-5])
    (tmp_path / "corrupt.safetensors").write_bytes(b"X" * len(good))
    expected = [
        spec_for("missing.json", b"{}", lfs=False),
        spec_for("truncated.safetensors", good),
        spec_for("corrupt.safetensors", good),
    ]
    problems = verify(expected, tmp_path)
    assert len(problems) == 3
    assert "missing: missing.json" in problems[0]
    assert "wrong size: truncated.safetensors" in problems[1]
    assert "hash mismatch: corrupt.safetensors" in problems[2]


def test_size_only_mode_skips_hashing(tmp_path):
    good = b"weights" * 100
    (tmp_path / "corrupt.safetensors").write_bytes(b"X" * len(good))  # right size, wrong content
    assert verify([spec_for("corrupt.safetensors", good)], tmp_path, check_hash=False) == []


def test_sha256_file_matches_hashlib(tmp_path):
    data = b"abc" * 3_000_000  # larger than one read block
    (tmp_path / "f").write_bytes(data)
    assert sha256_file(tmp_path / "f") == hashlib.sha256(data).hexdigest()
