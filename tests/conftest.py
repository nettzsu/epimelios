import os
from unittest.mock import patch

import pytest

# The NixOS launcher normally sets these before importing the bridge.
with patch.dict(
    os.environ,
    EPIMELIOS_UID=str(os.getuid()),
    EPIMELIOS_HC="/nonexistent/hc",
    EPIMELIOS_CWD="/work",
):
    from epimelios import core


@pytest.fixture(autouse=True)
def runtime(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "RUNTIME", tmp_path)
