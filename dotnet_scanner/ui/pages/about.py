"""About: the project README rendered inside the app.

Kept out of Settings so the product story (features, safety notes, build
instructions) is a destination of its own, below the workspace pages.
"""

from __future__ import annotations

import html
import os
import re
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .common import page_heading

GITHUB_URL = "https://github.com/Mohsyn/dotnet-scanner"


def _readme_candidates():
    candidates = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(os.path.join(meipass, "README.md"))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.normpath(os.path.join(here, "..", "..", "..", "README.md")))
    candidates.append(os.path.join(os.getcwd(), "README.md"))
    exe_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    candidates.append(os.path.join(exe_dir, "README.md"))
    return candidates


def _inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)

    def link(match):
        label, target = match.group(1), match.group(2)
        if target.startswith(("http://", "https://", "mailto:")):
            return '<a href="%s">%s</a>' % (target, label)
        # Relative links (LICENSE, assets/...) have no useful target in-app.
        return label

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)


def markdown_to_html(text: str) -> str:
    """Small Markdown subset: headings, lists, code blocks, bold, links.

    The README uses wrapped paragraphs, bullet lists and 4-space indented code
    blocks. Anything fancier (tables, images, raw HTML) is dropped on purpose:
    the About page is a readable copy, not a pixel-exact rendering.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    paragraph = []
    list_kind = None
    fence = False
    fence_lines = []
    code_lines = []

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            out.append("<p>" + " ".join(_inline(part) for part in paragraph) + "</p>")
            paragraph = []

    def flush_code():
        nonlocal code_lines
        if code_lines:
            out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
            code_lines = []

    def close_list():
        nonlocal list_kind
        if list_kind == "ul":
            out.append("</ul>")
        elif list_kind == "ol":
            out.append("</ol>")
        list_kind = None

    for raw in lines:
        stripped = raw.strip()
        indented = raw.startswith(("    ", "\t"))
        if fence:
            if stripped.startswith("```"):
                out.append("<pre><code>" + html.escape("\n".join(fence_lines)) + "</code></pre>")
                fence_lines = []
                fence = False
            else:
                fence_lines.append(raw)
            continue
        if stripped.startswith("```"):
            flush_paragraph()
            close_list()
            flush_code()
            fence = True
            continue
        if code_lines and not indented:
            flush_code()
        if indented and stripped and list_kind is None:
            # A 4-space indented block outside a list is a code block.
            flush_paragraph()
            code_lines.append(raw[4:] if raw.startswith("    ") else raw[1:])
            continue
        if not stripped:
            flush_paragraph()
            close_list()
            continue
        if (list_kind and out and out[-1].endswith("</li>")
                and (raw.startswith("  ") or raw.startswith("\t"))):
            # Wrapped bullet text continues the previous item (README indents
            # continuations by two spaces).
            out[-1] = out[-1][:-5] + " " + _inline(stripped) + "</li>"
            continue
        if stripped.startswith("<"):
            # The README's centred logo block is raw HTML; skip it.
            flush_paragraph()
            close_list()
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            flush_paragraph()
            close_list()
            level = len(heading.group(1))
            out.append("<h%d>%s</h%d>" % (level, _inline(heading.group(2)), level))
            continue
        bullet = re.match(r"^[-*+]\s+(.*)$", stripped)
        numbered = re.match(r"^\d+\.\s+(.*)$", stripped)
        if bullet or numbered:
            flush_paragraph()
            wanted = "ul" if bullet else "ol"
            if list_kind != wanted:
                close_list()
                out.append("<ul>" if wanted == "ul" else "<ol>")
                list_kind = wanted
            value = (bullet or numbered).group(1)
            out.append("<li>" + _inline(value) + "</li>")
            continue
        if list_kind and not indented:
            close_list()
        paragraph.append(stripped)
    if fence and fence_lines:
        out.append("<pre><code>" + html.escape("\n".join(fence_lines)) + "</code></pre>")
    flush_paragraph()
    close_list()
    flush_code()
    return "".join(out)


def read_readme() -> str:
    for path in _readme_candidates():
        try:
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8-sig") as handle:
                    return handle.read()
        except OSError:
            continue
    return ""


class AboutPage(QWidget):
    """Scrollable README plus the project link."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        layout.addLayout(page_heading(
            "About",
            "What Dotnet Scanner does, how cleanup stays safe, and how the project is built.",
        ))

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._open_link)
        self.view.document().setDocumentMargin(16)
        self.view.document().setDefaultStyleSheet(
            "h1 { font-size: 20pt; margin-top: 0; margin-bottom: 6px; }"
            "h2 { font-size: 14pt; margin-top: 16px; margin-bottom: 4px; }"
            "h3 { font-size: 12pt; margin-top: 12px; margin-bottom: 4px; }"
            "p { margin-top: 3px; margin-bottom: 3px; }"
            "pre { font-family: Consolas, 'Cascadia Mono', monospace;"
            " font-size: 9.5pt; margin: 6px 0 8px 0; }"
            "code { font-family: Consolas, 'Cascadia Mono', monospace; }"
        )
        layout.addWidget(self.view, 1)

        link_row = QLabel(
            'Project page: <a href="%s">%s</a>' % (GITHUB_URL, GITHUB_URL)
        )
        link_row.setOpenExternalLinks(True)
        link_row.setProperty("role", "mutedSmall")
        layout.addWidget(link_row)

        text = read_readme()
        if not text.strip():
            text = (
                "# Dotnet Scanner\n\n"
                "Finds deployed .NET apps, works out which installed runtime versions they "
                "actually resolve to, and helps retire the rest safely.\n\n"
                "The README could not be found next to the application.\n"
            )
        self.view.setHtml(markdown_to_html(text))

    def _open_link(self, url):
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)

    def reload(self):
        text = read_readme()
        if text.strip():
            self.view.setHtml(markdown_to_html(text))
