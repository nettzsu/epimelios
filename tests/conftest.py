import os

import pytest

from epimelios import config


@pytest.fixture(autouse=True)
def runtime(monkeypatch, tmp_path):
    monkeypatch.delenv("EPIMELIOS_CONFIG", raising=False)
    monkeypatch.delenv("EPIMELIOS_SOCKET", raising=False)
    monkeypatch.setattr(config, "DEFAULT_CONFIG", tmp_path / "missing.toml")
    monkeypatch.setenv("EPIMELIOS_UID", str(os.getuid()))
    monkeypatch.setenv("EPIMELIOS_HC", "/nonexistent/hc")
    monkeypatch.setenv("EPIMELIOS_AGY", "/opt/bin/agy")
    monkeypatch.setenv("EPIMELIOS_CWD", "/work")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
