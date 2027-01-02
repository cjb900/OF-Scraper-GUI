"""Questions and messages for the user, without saying how they are shown.

The front end shows them: PyQt6's message boxes while that GUI runs, or
whatever ``set_front`` was given. With nobody to ask, the answer is the
careful one: No.
"""
from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

log = logging.getLogger("shared")

_front = None


@dataclass
class Question:
    title: str
    text: str
    details: str = ""  # more, below the text
    rich: bool = False  # the texts are HTML
    icon: str = "question"  # question | warning | critical
    yes: str = ""  # the buttons' own words; "" = Yes / No
    no: str = ""
    default_yes: bool = False
    checkbox: str = ""  # e.g. "Don't ask again"


@dataclass
class Answer:
    yes: bool = False
    checked: bool = False  # the checkbox


def set_front(front) -> None:
    """Who shows the questions: an object with ``ask(question, parent)`` and
    ``tell(title, text, icon, parent)``. None = find out (PyQt6, or nobody)."""
    global _front
    _front = front


def _current_front():
    if _front is not None:
        return _front
    widgets = sys.modules.get("PyQt6.QtWidgets")
    if widgets is not None and isinstance(widgets.QApplication.instance(), widgets.QApplication):
        from ofscraper.gui.core import qt_front

        return qt_front
    return None


def ask(question: Question, parent=None) -> Answer:
    front = _current_front()
    if front is None:
        log.warning(f"[GUI] nobody to ask, so the answer is No: {question.title}")
        return Answer()
    return front.ask(question, parent)


def tell(title: str, text: str, icon: str = "information", parent=None) -> None:
    front = _current_front()
    if front is None:
        log.warning(f"[GUI] {title}: {text}")
        return
    front.tell(title, text, icon, parent)
