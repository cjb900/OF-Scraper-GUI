"""v533: a site tab whose channel to the tab window ends while the window
still runs stays open (on Windows the OnlyFans tab closed itself seconds
after starting: "[GUI] the tab window's channel closed")."""
from __future__ import annotations

import inspect
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.unit

from ofscraper.gui import site_context  # noqa: E402


def test_children_learn_the_windows_pid():
    env = site_context.child_environment(True)
    assert env[site_context.ENV_HOST_PID] == str(os.getpid())
    assert site_context.ENV_HOST_PID not in site_context.standalone_environment(env)


def test_process_alive():
    assert site_context.process_alive(os.getpid()) is True
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    assert site_context.process_alive(proc.pid) is False
    assert site_context.process_alive(None) is None
    assert site_context.process_alive("x") is None
    assert site_context.process_alive(0) is None


def test_host_alive_reads_the_variable(monkeypatch):
    monkeypatch.setenv(site_context.ENV_HOST_PID, str(os.getpid()))
    assert site_context.host_alive() is True
    monkeypatch.delenv(site_context.ENV_HOST_PID)
    assert site_context.host_alive() is None


def test_a_lost_channel_closes_the_tab_only_when_the_window_is_gone():
    src = inspect.getsource(site_context)
    i = src.index('log.info("[GUI] the tab window\'s channel closed")')
    block = src[i:i + 2000]
    assert "if host_alive():" in block
    assert "host_alive() is False" in block
    assert block.index("if host_alive():") < block.index("bridge.quit_requested.emit()")
    assert '_cd.breadcrumb("channel_lost"' in block


def test_channel_end_details_name_threads():
    assert "threads=" in site_context._channel_end_details()
