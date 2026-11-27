"""Composition root + CLI (Phase 11)."""

from __future__ import annotations

from nexxr.cli import main, selfcheck


def test_version(capsys) -> None:
    assert main(["version"]) == 0
    assert "nexxr" in capsys.readouterr().out


def test_no_command_prints_version(capsys) -> None:
    assert main([]) == 0
    assert "nexxr" in capsys.readouterr().out


def test_selfcheck_drives_the_whole_flow(capsys) -> None:
    rc = selfcheck()
    out = capsys.readouterr().out
    assert rc == 0
    assert "report_ok=True" in out
