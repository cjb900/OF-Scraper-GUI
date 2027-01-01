"""The patch script checks for a running GUI before it installs anything, and
offers to close it."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "patch_ofscraper_3.20.3_gui.py"


@pytest.fixture
def mod(monkeypatch):
    spec = importlib.util.spec_from_file_location("_patch_script_under_test", _SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.calls = []
    monkeypatch.setattr(m, "_ask_gui_to_close", lambda p: m.calls.append("close"))
    monkeypatch.setattr(m, "_force_gui_to_close", lambda p: m.calls.append("force"))
    monkeypatch.setattr(m, "_wait_for_gui_to_close", lambda seconds: True)
    return m


def _scenario(mod, monkeypatch, states, answers):
    """states: whether the GUI runs at each look (the last one stays)."""
    states, answers = list(states), iter(answers)

    def look():
        return {10: 1, 11: 10} if (states.pop(0) if len(states) > 1 else states[0]) else {}

    monkeypatch.setattr(mod, "_gui_processes", look)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))


def test_no_gui_asks_nothing(mod, monkeypatch):
    _scenario(mod, monkeypatch, [False], [])
    assert mod._close_running_gui() is True


def test_close_it_for_me(mod, monkeypatch, capsys):
    _scenario(mod, monkeypatch, [True, True, False], ["1"])
    assert mod._close_running_gui() is True
    assert mod.calls == ["close"]
    out = capsys.readouterr().out
    assert "needs to be closed" in out and "(process 10)" in out


def test_force_is_only_offered_after_asking_it_to_close(mod, monkeypatch, capsys):
    _scenario(mod, monkeypatch, [True, True, True, True, False], ["1", "1"])
    assert mod._close_running_gui() is True
    assert mod.calls == ["close", "force"]
    first, second = capsys.readouterr().out.split("Closing the GUI...")
    assert "Force" not in first and "Force" in second


def test_closed_by_hand_then_check_again(mod, monkeypatch):
    _scenario(mod, monkeypatch, [True, True, False], ["2", "2"])
    assert mod._close_running_gui() is True
    assert mod.calls == []


def test_a_gui_closed_while_the_question_waited_is_not_signalled(mod, monkeypatch):
    _scenario(mod, monkeypatch, [True, False], ["1"])
    assert mod._close_running_gui() is True
    assert mod.calls == []


def test_exit_and_no_console_change_nothing(mod, monkeypatch):
    _scenario(mod, monkeypatch, [True], ["nonsense", "3"])
    assert mod._close_running_gui() is False

    def no_input(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", no_input)
    assert mod._close_running_gui() is False
    assert mod.calls == []


def test_dry_run_only_says_so(mod, monkeypatch, capsys):
    _scenario(mod, monkeypatch, [True], [])
    assert mod._close_running_gui(dry_run=True) is True
    assert "is running" in capsys.readouterr().out


@pytest.mark.parametrize("extra", [[], ["--force"], ["--restore", "/nowhere"]])
def test_main_stops_before_touching_anything(mod, monkeypatch, extra):
    def untouched(*a, **k):
        raise AssertionError("went on with the GUI open")

    for name in ("_detect_install_method", "_install_ofscraper", "apply", "restore"):
        monkeypatch.setattr(mod, name, untouched)
    _scenario(mod, monkeypatch, [True], ["3"])
    monkeypatch.setattr(sys, "argv", ["patch", "-y", *extra])
    assert mod.main() == 6


@pytest.mark.parametrize(("program", "command", "expected"), [
    ("/usr/bin/python3.12", "/v/bin/python /v/bin/ofscraper --gui", True),
    ("/usr/bin/python3.12", "python -m ofscraper --gui --site fansly", True),
    ("python.exe", r'"C:\v\python.exe" "C:\Users\me\.local\bin\ofscraper.exe" --gui', True),
    ("ofscraper.exe", "ofscraper --gui", True),
    ("pythonw.exe", r"C:\v\pythonw.exe C:\v\Scripts\ofscraper-script.pyw --gui", True),
    # not the GUI
    ("python3", "python3 -m ofscraper --username ALL --daemon 120", False),
    ("python3", "python3 patch_ofscraper_3.20.3_gui.py --testing", False),
    ("python3", "python3 /c/gui_updates/run_gui_update.py 5 python3 /c/patch_ofscraper_3.20.3_gui.py", False),
    ("bash", "bash -c ofscraper --gui", False),
    ("cmd.exe", "cmd /c ofscraper --gui", False),
    ("vim", "vim ofscraper --gui", False),
])
def test_what_counts_as_the_gui(mod, program, command, expected):
    assert mod._is_gui_command(program, command) is expected


def test_windows_processes_and_the_one_with_the_window(mod, monkeypatch):
    # ofscraper.exe -> the venv's python.exe -> the real one, which has the window
    gui = r'"C:\v\python.exe" "C:\v\Scripts\ofscraper.exe" --gui'
    rows = [
        {"ProcessId": 20, "ParentProcessId": 5, "Name": "ofscraper.exe", "CommandLine": "ofscraper --gui"},
        {"ProcessId": 21, "ParentProcessId": 20, "Name": "python.exe", "CommandLine": gui},
        {"ProcessId": 22, "ParentProcessId": 21, "Name": "python.exe", "CommandLine": gui},
        {"ProcessId": 23, "ParentProcessId": 22, "Name": "python.exe",
         "CommandLine": "python.exe -m ofscraper --gui --site fansly"},
        {"ProcessId": 30, "ParentProcessId": 5, "Name": "powershell.exe", "CommandLine": "x '%ofscraper%'"},
    ]
    killed = []

    def fake_run(cmd, **kw):
        if cmd[0] == "powershell":
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(rows))
        killed.append(cmd[1:])
        return subprocess.CompletedProcess(cmd, 0 if cmd[-1] == "22" else 1)

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    monkeypatch.setattr(mod.platform, "system", lambda: "Windows")
    found = mod._gui_processes()
    assert found == {20: 5, 21: 20, 22: 21, 23: 22}
    assert mod._gui_roots(found) == [20]
    spec = importlib.util.spec_from_file_location("_fresh", _SCRIPT)
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    fresh._ask_gui_to_close(found)
    # asked down to the window's own process, never the tab's
    assert killed == [["/PID", "20"], ["/PID", "21"], ["/PID", "22"]]
    killed.clear()
    fresh._force_gui_to_close(found)
    assert killed == [["/F", "/T", "/PID", "20"]]
