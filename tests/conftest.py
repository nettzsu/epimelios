import os
from unittest.mock import patch

import pytest

# The NixOS launcher normally sets these before importing the bridge.
with patch.dict(
    os.environ,
    TALARIA_UID=str(os.getuid()),
    TALARIA_HC="/nonexistent/hc",
    TALARIA_CWD="/work",
):
    from talaria import core


@pytest.fixture(autouse=True)
def runtime(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "RUNTIME", tmp_path)
