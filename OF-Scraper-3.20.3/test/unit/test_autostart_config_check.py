"""n12: an auto-started run (Docker ONLYFANS_GUI_ARGS / FANSLY_GUI_ARGS /
GUI_ARGS) waited forever on the "Configuration Warnings ... Continue
anyway?" dialog. Unattended, the result is logged instead."""

import logging

import pytest

from ofscraper.gui.utils import config_validation as cv


class _Result:
    def __init__(self, errors=(), warnings=()):
        self.errors, self.warnings = list(errors), list(warnings)

    ok = property(lambda self: not self.errors)
    has_warnings = property(lambda self: bool(self.warnings))
    format_errors = lambda self: "\n".join(self.errors)  # noqa: E731
    format_warnings = lambda self: "\n".join(self.warnings)  # noqa: E731


@pytest.fixture
def unattended(monkeypatch):
    monkeypatch.setattr(cv, "_unattended", True)

    def no_dialog(*a, **k):
        raise AssertionError("a dialog was shown")

    monkeypatch.setattr(cv, "show_config_validation_dialog", no_dialog)


def test_warnings_are_logged_and_the_run_goes_on(unattended, monkeypatch, caplog):
    monkeypatch.setattr(cv, "validate_config", lambda: _Result(warnings=["FFmpeg Path: missing"]))
    with caplog.at_level(logging.WARNING, logger="shared"):
        assert cv.confirm_config_for_scrape() is True
    assert "FFmpeg Path: missing" in caplog.text


def test_errors_are_logged_and_stop_the_run(unattended, monkeypatch, caplog):
    monkeypatch.setattr(cv, "validate_config", lambda: _Result(errors=["Save Location missing"]))
    with caplog.at_level(logging.ERROR, logger="shared"):
        assert cv.confirm_config_for_scrape() is False
    assert "Auto-start stopped" in caplog.text and "Save Location missing" in caplog.text


def test_a_clicked_run_still_asks(monkeypatch):
    monkeypatch.setattr(cv, "_unattended", False)
    monkeypatch.setattr(cv, "validate_config", lambda: _Result(warnings=["w"]))
    asked = []
    monkeypatch.setattr(cv, "show_config_validation_dialog", lambda *a, **k: asked.append(1) or False)
    assert cv.confirm_config_for_scrape() is False
    assert asked == [1]


def test_the_auto_start_sets_it():
    import inspect

    import ofscraper.gui.main_window as mw

    src = inspect.getsource(mw)
    i = src.index("Unattended CLI auto-start")
    assert "_cfg_check._unattended = True" in src[i:i + 1500]
