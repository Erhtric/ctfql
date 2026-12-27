"""The examples and links in the README and in docs/ work."""

import doctest
import re
from pathlib import Path

import pytest

import ctfql

ROOT = Path(__file__).parent.parent
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
BLOCK = re.compile(r"^```(\w*)\n(.*?)^```$", re.MULTILINE | re.DOTALL)

pages = pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)


def prose(text):
    return BLOCK.sub("", text)


def anchors(page):
    titles = re.findall(r"^#+ (.+)$", prose(page.read_text(encoding="utf-8")), re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}


@pages
def test_examples(page):
    names = {}
    for number, (language, code) in enumerate(BLOCK.findall(page.read_text(encoding="utf-8"))):
        if ">>>" not in code:
            if language == "python":
                compile(code, f"{page.name}, block {number}", "exec")
            continue
        shown_error = re.search(r"^(\w+Error: .*)", code, re.MULTILINE | re.DOTALL)
        if shown_error:  # shown without the traceback, which doctest would need
            with pytest.raises(ctfql.QuerySyntaxError) as info:
                eval(code.splitlines()[0].removeprefix(">>> "), {"ctfql": ctfql})
            assert f"QuerySyntaxError: {info.value}" == shown_error[1].rstrip()
            continue
        example = doctest.DocTestParser().get_doctest(
            code, {"ctfql": ctfql, **names}, f"{page.name}, block {number}", None, 0
        )
        result = doctest.DocTestRunner().run(example, clear_globs=False)
        assert result.failed == 0
        names = example.globs


@pages
def test_links(page):
    for link in re.findall(r"\]\(([^)]+)\)", prose(page.read_text(encoding="utf-8"))):
        if link.startswith("http"):
            continue
        path, _, anchor = link.partition("#")
        target = (page.parent / path).resolve() if path else page
        assert target.exists(), link
        assert not anchor or anchor in anchors(target), link


@pages
def test_queries_in_tables_are_valid(page):
    for line in prose(page.read_text(encoding="utf-8")).splitlines():
        for text in re.findall(r"`(P\(.+?\))`(?= \|)", line) if line.startswith("|") else []:
            if "\u2026" not in text and not re.search(r"\b[AB]\b(?!=)", text):
                ctfql.parse(text.replace("\\|", "|"))
