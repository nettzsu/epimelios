import os

import pytest


@pytest.fixture(autouse=True)
def runtime(monkeypatch, tmp_path):
    monkeypatch.setenv("EPIMELIOS_UID", str(os.getuid()))
    monkeypatch.setenv("EPIMELIOS_HC", "/nonexistent/hc")
    monkeypatch.setenv("EPIMELIOS_AGY", "/opt/bin/agy")
    monkeypatch.setenv("EPIMELIOS_CWD", "/work")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
