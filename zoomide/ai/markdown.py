"""Small markdown renderer for chat bubbles.

Qt labels understand a subset of HTML. This covers the constructs that show
up in model replies: paragraphs, emphasis, lists, inline code, and fences.
An unclosed fence still renders as code so a stream looks right mid-reply.
"""

from __future__ import annotations

import html
import re

from zoomide.theme import BLUE, SURFACE_CANVAS, TEXT_BODY, TEXT_TITLE

_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_BOLD = re.compile(r"\*\*([^*\n]+)\*\*")
_ITALIC = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")
_HEADING = re.compile(r"^(#{1,3})\s+(.*)$")
_BULLET = re.compile(r"^\s*[-*]\s+")


def render_markdown(source: str) -> str:
    """Return Qt rich text for ``source``."""
    if not source:
        return ""
    parts: list[str] = []
    for kind, language, text in _split_fences(source):
        if kind == "code":
            parts.append(_render_code(language, text))
        else:
            rendered = _render_text(text)
            if rendered:
                parts.append(rendered)
    return "".join(parts)


def _split_fences(source: str) -> list[tuple[str, str, str]]:
    pieces: list[tuple[str, str, str]] = []
    text_lines: list[str] = []
    code_lines: list[str] = []
    language = ""
    in_code = False
    for line in source.split("\n"):
        if not in_code:
            if line.startswith("```"):
                if text_lines:
                    pieces.append(("text", "", "\n".join(text_lines)))
                    text_lines = []
                in_code = True
                language = line[3:].strip()
                continue
            text_lines.append(line)
            continue
        if line.strip() == "```":
            pieces.append(("code", language, "\n".join(code_lines)))
            in_code = False
            language = ""
            code_lines = []
            continue
        code_lines.append(line)
    if in_code:
        pieces.append(("code", language, "\n".join(code_lines)))
    elif text_lines:
        pieces.append(("text", "", "\n".join(text_lines)))
    return pieces


def _render_text(source: str) -> str:
    stripped = source.strip("\n")
    if not stripped.strip():
        return ""
    paragraphs = re.split(r"\n{2,}", stripped)
    rendered: list[str] = []
    for paragraph in paragraphs:
        lines = paragraph.split("\n")
        content = [line for line in lines if line.strip()]
        if content and all(_BULLET.match(line) for line in content):
            items = "".join(
                f"<li>{_inline(_BULLET.sub('', line, count=1))}</li>" for line in content
            )
            rendered.append(f"<ul>{items}</ul>")
            continue
        formatted: list[str] = []
        for line in lines:
            heading = _HEADING.match(line)
            if heading:
                formatted.append(f"<b>{_inline(heading.group(2))}</b>")
            else:
                formatted.append(_inline(line))
        rendered.append("<br>".join(formatted))
    return "<br><br>".join(rendered)


def _inline(text: str) -> str:
    slots: list[str] = []

    def hold(match: re.Match[str]) -> str:
        slots.append(html.escape(match.group(1)))
        return f"\x00{len(slots) - 1}\x00"

    protected = _INLINE_CODE.sub(hold, text)
    escaped = html.escape(protected)
    escaped = _BOLD.sub(lambda match: f"<b>{match.group(1)}</b>", escaped)
    escaped = _ITALIC.sub(lambda match: f"<i>{match.group(1)}</i>", escaped)

    def restore(match: re.Match[str]) -> str:
        code = slots[int(match.group(1))]
        return (
            f'<span style="font-family: \'JetBrains Mono\', \'DejaVu Sans Mono\', monospace; '
            f'color: {BLUE};">{code}</span>'
        )

    return re.sub(r"\x00(\d+)\x00", restore, escaped)


def _render_code(language: str, code: str) -> str:
    body = "<br>".join(_code_line(line) for line in code.split("\n")) or "&nbsp;"
    label = ""
    if language:
        label = (
            f'<span style="color: {TEXT_BODY}; font-size: 11px;">'
            f"{html.escape(language)}</span><br>"
        )
    return (
        '<table width="100%" cellspacing="0" cellpadding="8" '
        f'bgcolor="{SURFACE_CANVAS}"><tr><td>'
        f"{label}"
        f'<span style="font-family: \'JetBrains Mono\', \'DejaVu Sans Mono\', monospace; '
        f'color: {TEXT_TITLE};">{body}</span>'
        "</td></tr></table>"
    )


def _code_line(line: str) -> str:
    raw = line.replace("\t", "    ")
    if not raw:
        return "&nbsp;"
    leading = len(raw) - len(raw.lstrip(" "))
    return ("&nbsp;" * leading) + html.escape(raw[leading:])
