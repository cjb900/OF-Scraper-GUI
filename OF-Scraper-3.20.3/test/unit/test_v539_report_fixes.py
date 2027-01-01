"""v539: two small things from the v538 screenshot report."""
import pytest

pytestmark = pytest.mark.unit


def test_actions_badge_text_reads_as_a_link():
    from ofscraper.gui.utils import help_docs as h

    md = (
        '<a href="https://github.com/o/r/actions/workflows/ci.yml">'
        '<img alt="tests (testing branch)" src="https://github.com/o/r/actions/workflows/ci.yml/badge.svg"></a>\n'
    )
    page = h.render_markdown(md, current="README.md")
    assert ">tests (testing branch)</a>" in page.html  # plain text inside the link
    assert "imgnote" not in page.html.split("<body>", 1)[1].split("</a>", 1)[0]


def test_log_panel_drops_rich_escapes():
    from ofscraper.gui.widgets.console_log import _strip_markup

    assert _strip_markup(r"\[[Hidden for Privacy]] 0 new this run") == "[[Hidden for Privacy]] 0 new this run"
    assert _strip_markup(r"Getting \[Pinned] for x") == "Getting [Pinned] for x"
    assert _strip_markup("[bold]name[/bold] C:\\Users\\x") == "name C:\\Users\\x"  # other backslashes stay
