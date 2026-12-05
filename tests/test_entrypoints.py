"""Both launchers expose the same version, self-test and GUI dispatch."""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
from obmiarownia import __version__
from obmiarownia.cli import main


@pytest.mark.parametrize('launcher', [['main.py'], ['-m', 'obmiarownia']])
def test_version_from_both_launchers(launcher):
    result = subprocess.run(
        [sys.executable, *launcher, '--version'],
        cwd=Path(__file__).resolve().parents[1], capture_output=True,
        text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == __version__
    assert result.stderr == ''


@pytest.mark.parametrize('args', [[], ['legacy-unrecognized-argument']])
def test_default_launch_dispatches_to_gui(monkeypatch, args):
    calls = []
    monkeypatch.setitem(sys.modules, 'obmiarownia.gui', SimpleNamespace(main=lambda: calls.append(True)))
    assert main(args) == 0
    assert calls == [True]


def test_selftest_dispatch_preserves_path_and_exit_code(monkeypatch):
    calls = []
    def run(folder):
        calls.append(folder)
        return 1
    monkeypatch.setitem(sys.modules, 'obmiarownia.selftest', SimpleNamespace(run=run))
    assert main(['--self-test', 'output/path with spaces']) == 1
    assert calls == ['output/path with spaces']
