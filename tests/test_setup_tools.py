import hashlib
import io
import tarfile

import pytest

from scripts.setup_tools import ChecksumError, Download, check, extract, fetch, find_java, link, sha256_of


def served_file(tmp_path, content=b"payload"):
    path = tmp_path / "served.bin"
    path.write_bytes(content)
    return path


def test_a_download_with_the_right_checksum_is_kept(tmp_path):
    src = served_file(tmp_path)
    d = Download("f.bin", src.as_uri(), hashlib.sha256(b"payload").hexdigest(), 7)
    out = tmp_path / "out"
    out.mkdir()
    assert fetch(d, out).read_bytes() == b"payload"


def test_a_download_with_the_wrong_checksum_is_deleted_and_refused(tmp_path):
    src = served_file(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(ChecksumError, match="publisher lists"):
        fetch(Download("f.bin", src.as_uri(), "0" * 64, 7), out)
    assert not (out / "f.bin").exists()


def test_extraction_unpacks_a_normal_archive(tmp_path):
    archive = tmp_path / "ok.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        data = b"hello"
        info = tarfile.TarInfo("dir/file.txt")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    extract(archive, tmp_path / "dest")
    assert (tmp_path / "dest" / "dir" / "file.txt").read_bytes() == b"hello"


def test_extraction_refuses_a_file_that_escapes_the_destination(tmp_path):
    archive = tmp_path / "evil.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        data = b"owned"
        info = tarfile.TarInfo("../escaped.txt")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    with pytest.raises(tarfile.FilterError):
        extract(archive, tmp_path / "dest")
    assert not (tmp_path / "escaped.txt").exists()


def test_sha256_matches_hashlib(tmp_path):
    p = served_file(tmp_path, b"abc" * 1_000_000)
    assert sha256_of(p) == hashlib.sha256(b"abc" * 1_000_000).hexdigest()


def test_find_java_and_link(tmp_path):
    java = tmp_path / "jre" / "jdk-21+1-jre" / "Contents" / "Home" / "bin" / "java"
    java.parent.mkdir(parents=True)
    java.write_text("")
    assert find_java(tmp_path / "jre") == java
    with pytest.raises(FileNotFoundError):
        find_java(tmp_path / "missing")
    link(java, tmp_path / "bin" / "java")
    link(java, tmp_path / "bin" / "java")  # linking twice replaces rather than fails
    assert (tmp_path / "bin" / "java").resolve() == java.resolve()


def fake_tools(tmp_path, plantuml_body):
    """A tools/ folder whose three programs are small shell scripts, so check() can be tested without the real ones."""
    bin_dir = tmp_path / "tools" / "bin"
    bin_dir.mkdir(parents=True)
    scripts = {"tectonic": "echo Tectonic 9.9", "java": "echo 'openjdk version 21' >&2", "plantuml": plantuml_body}
    for name, body in scripts.items():
        path = bin_dir / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
    return tmp_path / "tools"


def test_check_passes_when_plantuml_draws_a_real_png(tmp_path, capsys):
    tools = fake_tools(tmp_path, "cat > /dev/null; printf '\\211PNG\\r\\n\\032\\nrest'")
    assert check(tools) is True
    assert "drew a diagram" in capsys.readouterr().out


def test_check_fails_when_plantuml_prints_a_version_but_draws_nothing(tmp_path):
    # PlantUML exits non-zero after printing its version; being judged on output, a tool that only talks must fail
    assert check(fake_tools(tmp_path, "cat > /dev/null; echo 'PlantUML version 1'")) is False


def test_check_fails_when_a_tool_is_missing(tmp_path):
    (tmp_path / "tools" / "bin").mkdir(parents=True)
    assert check(tmp_path / "tools") is False
