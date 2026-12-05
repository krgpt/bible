# -*- coding: utf-8 -*-
"""Build the lazy-loaded book-summary payload from the Korean DOCX files.

The web app runs from file://, so the summaries are published as a plain
``data/summary.js`` script rather than fetched over HTTP.
"""
from __future__ import annotations

import html
import io
import json
import os
import re

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "성경요약")
META = os.path.join(ROOT, "data", "meta.js")
OUT = os.path.join(ROOT, "data", "summary.js")

INK = re.compile(r"^\d+\s*")
HEADING = re.compile(r"^(?:✅\s*\d+\.|📘|📜|#{1,6}\s)")
POINT_HEADING = re.compile(r"^📍\s*\d+\.")
NUMBERED = re.compile(r"^\d+\.\s")
BULLET = re.compile(r"^(?:▶\s*|📅|📌|🔹|•|▪|◦)")
KEY_VALUE = re.compile(r"^[^:：]{1,24}[:：]\s")

# DOCX에서 확인된 오타. 재생성할 때도 같은 오타가 남지 않도록 교정한다.
TEXT_FIXES = (
    ("유월절(6월절)", "유월절"),
    ("6월절", "유월절"),
)


def clean_text(text: str) -> str:
    text = (text or "").replace("\u00a0", " ").strip()
    text = text.replace("**", "").replace("__", "")
    for wrong, right in TEXT_FIXES:
        text = text.replace(wrong, right)
    return text


def paragraph_html(paragraph) -> str:
    text = clean_text(paragraph.text)
    if not text:
        return ""

    style = (paragraph.style.name if paragraph.style else "") or ""
    runs = [run for run in paragraph.runs if clean_text(run.text)]
    escaped = html.escape(text).replace("\n", "<br>")
    if runs and all(run.bold for run in runs):
        escaped = "<strong>%s</strong>" % escaped

    if style.lower().startswith("heading") or HEADING.match(text) or POINT_HEADING.match(text):
        return '<h3 class="sum-h">%s</h3>' % escaped
    if BULLET.match(text):
        return '<p class="sum-p sum-bullet">%s</p>' % escaped
    if NUMBERED.match(text) and len(text) < 140:
        return '<p class="sum-p sum-item">%s</p>' % escaped
    if KEY_VALUE.match(text) and len(text) < 220:
        return '<p class="sum-p sum-kv">%s</p>' % escaped
    return '<p class="sum-p">%s</p>' % escaped


def table_html(table) -> str:
    rows = []
    for row in table.rows:
        cells = [html.escape(clean_text(cell.text)) for cell in row.cells]
        deduped = []
        for cell in cells:
            if not deduped or deduped[-1] != cell:
                deduped.append(cell)
        if any(deduped):
            rows.append(deduped)
    if not rows:
        return ""
    body = "".join(
        "<tr>" + "".join("<td>%s</td>" % cell for cell in row) + "</tr>"
        for row in rows
    )
    return '<div class="sum-table-wrap"><table class="sum-table">%s</table></div>' % body


def load_book_names() -> dict[int, str]:
    with io.open(META, encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(r"window\.MD_BIBLE\.meta=(\{.*\});?\s*$", text, re.S)
    if not match:
        raise RuntimeError("could not read data/meta.js")
    meta = json.loads(match.group(1))
    return {book["i"]: book["ko"] for book in meta["books"]}


def source_files() -> list[tuple[int, str]]:
    found = []
    for name in os.listdir(SRC):
        if not name.lower().endswith(".docx"):
            continue
        match = INK.match(name)
        if not match:
            raise RuntimeError("DOCX filename has no book number: %s" % name)
        found.append((int(match.group(0)), name))
    found.sort()
    numbers = [number for number, _ in found]
    if len(found) != 66 or numbers != list(range(1, 67)):
        raise RuntimeError("expected one DOCX for each book 1-66, found %r" % numbers)
    return found


def iter_blocks(document):
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document)


def build_book(number: int, filename: str, names: dict[int, str]) -> dict:
    document = Document(os.path.join(SRC, filename))
    blocks = []
    for block in iter_blocks(document):
        if isinstance(block, Paragraph):
            rendered = paragraph_html(block)
        else:
            rendered = table_html(block)
        if rendered:
            blocks.append(rendered)
    return {
        "i": number,
        "title": names[number],
        "html": "\n".join(blocks),
    }


def main() -> None:
    names = load_book_names()
    books = [build_book(number, filename, names) for number, filename in source_files()]

    payload = json.dumps(books, ensure_ascii=False, separators=(",", ":"))
    with io.open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("window.MD_BIBLE=window.MD_BIBLE||{};\n")
        handle.write("window.MD_BIBLE.summary=" + payload + ";\n")

    print("wrote %s (%d books, %.1f KB)" % (OUT, len(books), os.path.getsize(OUT) / 1024))
    for book in (books[0], books[1], books[-1]):
        print("  %d. %s: %d chars" % (book["i"], book["title"], len(book["html"])))


if __name__ == "__main__":
    main()
