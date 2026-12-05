"""Model location and download logic, with a fake opener (no network)."""

import hashlib
import io

import pytest

from swingpositions import models


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_cache_dir_env(monkeypatch, tmp_path):
    monkeypatch.delenv("SWINGPOSITIONS_MODEL", raising=False)
    monkeypatch.setenv("SWINGPOSITIONS_CACHE", str(tmp_path / "c"))
    assert models.cache_dir() == tmp_path / "c"
    assert models.model_path() == tmp_path / "c" / models.MODEL_NAME


def test_xdg_cache(monkeypatch, tmp_path):
    monkeypatch.delenv("SWINGPOSITIONS_MODEL", raising=False)
    monkeypatch.delenv("SWINGPOSITIONS_CACHE", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    if not models.sys.platform.startswith("win"):
        assert models.cache_dir() == tmp_path / "swingpositions"


def test_explicit_model_path(monkeypatch, tmp_path):
    f = tmp_path / "my.task"
    f.write_bytes(b"x")
    monkeypatch.setenv("SWINGPOSITIONS_MODEL", str(f))
    assert models.ensure_model(download=False) == f


def test_missing_model_without_download(monkeypatch, tmp_path):
    monkeypatch.delenv("SWINGPOSITIONS_MODEL", raising=False)
    monkeypatch.setenv("SWINGPOSITIONS_CACHE", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="model download"):
        models.ensure_model(download=False)


def test_download_verifies_checksum(tmp_path):
    payload = b"fake model bytes" * 1000
    good = hashlib.sha256(payload).hexdigest()
    dest = tmp_path / "m.task"
    got = models.download_model(
        url="https://example.invalid/m.task",
        dest=dest,
        expected_sha256=good,
        opener=lambda url: FakeResponse(payload),
        quiet=True,
    )
    assert got == dest and dest.read_bytes() == payload
    bad = tmp_path / "bad.task"
    with pytest.raises(OSError, match="checksum mismatch"):
        models.download_model(
            url="https://example.invalid/m.task",
            dest=bad,
            expected_sha256="0" * 64,
            opener=lambda url: FakeResponse(payload),
            quiet=True,
        )
    assert not bad.exists()
    assert list(tmp_path.glob("*.part")) == []


def test_official_url_is_pinned():
    assert models.MODEL_URL.startswith("https://storage.googleapis.com/mediapipe-models/pose_landmarker/")
    assert "/float16/1/" in models.MODEL_URL
    assert len(models.MODEL_SHA256) == 64
