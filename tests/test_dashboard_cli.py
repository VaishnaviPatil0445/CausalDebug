"""
tests/test_dashboard_cli.py
============================
Automated tests for the `causaldebug-dashboard` CLI entry point.
"""

import sys
import pytest
from unittest.mock import patch
from causaldebug.dashboard_cli import main


def test_dashboard_cli_help(capsys):
    with patch.object(sys, "argv", ["causaldebug-dashboard", "--help"]):
        with pytest.raises(SystemExit) as exc_info:
            main()
        assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "CausalDebug Standalone Interactive Web Dashboard" in captured.out or "CausalDebug" in captured.out


def test_dashboard_cli_import():
    import causaldebug.dashboard_cli as cli
    assert hasattr(cli, "main")
