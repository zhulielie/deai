"""A4 source listings, paginated after measuring and wrapping the full input."""

from __future__ import annotations

import os
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.pdfgen.canvas import Canvas

ROWS = 52
MARGIN = 36
SIZE = 9


@lru_cache(maxsize=1)
def _fonts() -> tuple[str, str]:
    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

    def register(names, fallback):
        for name in names:
            path = folder / name
            if path.is_file():
                try:
                    pdfmetrics.registerFont(TTFont(path.stem, str(path)))
                except (OSError, TTFError):
                    continue
                return path.stem
        return fallback

    return register(["consola.ttf"], "Courier"), register(
        ["simsun.ttc", "msyh.ttc"], "STSong-Light"
    )


def _wrap(line, latin, chinese):
    width = 0.0
    start = 0
    for index, char in enumerate(line):
        advance = pdfmetrics.stringWidth(
            char, latin if char.isascii() else chinese, SIZE
        )
        if width + advance > A4[0] - 2 * MARGIN:
            if line[start:index].strip():
                yield line[start:index]
            start = index
            width = 0.0
        width += advance
    if line[start:].strip():
        yield line[start:]


def export_source_pdf(
    output: str | Path,
    software_name: str,
    version: str,
    lines: Iterable[str],
    files_sha256: dict[str, str],
) -> dict:
    from itertools import groupby

    latin, chinese = _fonts()
    wrapped = []
    raw_count = 0
    for line in lines:
        raw_count += 1
        if line.strip():
            wrapped.extend(_wrap(line.expandtabs(4).rstrip(), latin, chinese))
    if not wrapped:
        raise ValueError("No printable source lines")
    pages = [wrapped[start : start + ROWS] for start in range(0, len(wrapped), ROWS)]
    split = len(pages) > 60
    selected = pages[:30] + pages[-30:] if split else pages
    canvas = Canvas(str(output), pagesize=A4)
    title = f"{software_name} {version}"
    canvas.setTitle(title)
    title_size = min(
        11, 11 * (A4[0] - 2 * MARGIN - 40) / pdfmetrics.stringWidth(title, chinese, 11)
    )
    for number, page in enumerate(selected, 1):
        canvas.setFont(chinese, title_size)
        canvas.drawString(MARGIN, A4[1] - 32, title)
        canvas.setFont(latin, 10)
        canvas.drawRightString(A4[0] - MARGIN, A4[1] - 32, str(number))
        canvas.line(MARGIN, A4[1] - 40, A4[0] - MARGIN, A4[1] - 40)
        for row, line in enumerate(page):
            text = canvas.beginText(MARGIN, A4[1] - 59 - row * 14.5)
            for ascii_run, chars in groupby(line, str.isascii):
                text.setFont(latin if ascii_run else chinese, SIZE)
                text.textOut("".join(chars))
            canvas.drawText(text)
        canvas.showPage()
    canvas.save()
    return {
        "total_raw_lines": raw_count,
        "total_wrapped_lines": len(wrapped),
        "pdf_pages": len(selected),
        "mode": "first_last_30" if split else "all",
        "first_line": wrapped[0],
        "last_line": wrapped[-1],
        "files_sha256": files_sha256,
    }
