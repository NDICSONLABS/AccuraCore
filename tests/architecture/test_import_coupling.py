from __future__ import annotations

import subprocess
import sys


def test_config_import_does_not_pull_web_stack() -> None:
    """Migrations/config must be importable without the web stack (F: import coupling)."""
    code = (
        "import sys, accura.config; "
        "assert 'accura.bootstrap' not in sys.modules, 'bootstrap eagerly imported'; "
        "assert 'zope.sqlalchemy' not in sys.modules, 'zope.sqlalchemy eagerly imported'; "
        "assert 'pyramid' not in sys.modules, 'pyramid eagerly imported'"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
