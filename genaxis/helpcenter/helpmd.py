"""A small, safe Markdown renderer for the help center and the blog.

Everything the author types is HTML-escaped first, so raw HTML never reaches the page; only the constructs below are
turned into tags, and link/image targets are limited to http(s), mailto, same-site paths and anchors.

    # Heading (1-6) or Setext (=== / ---)      **bold**  *italic*  ~~strike~~  `code`  \\* escapes
    [text](url "title")   ![alt](image-url "title")   [![badge](img)](url)   <https://auto>   bare https://links
    - bullets / 1. numbered lists, nested by indentation, loose or tight, task items "- [x]"
    > quotes      --- rule      ```fenced``` or ~~~fenced~~~ code      two trailing spaces or "\\" = line break
    | tables | with | :alignment: |

`render(text)` returns `(html, toc)` where `toc` is `[(level, id, title)]` for the h2/h3 headings.
"""
import html
import re

from django.utils.safestring import mark_safe
from django.utils.text import slugify

SAFE_URL = re.compile(r"^(?:https?://[^\s]+|mailto:[^\s]+|/(?!/)[^\s]*|#[^\s]*)$", re.I)
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#.-]*)\s*$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^(?P<indent>[ \t]*)(?P<marker>[-*+]|\d{1,9}[.)])[ \t]+(?P<text>.*)$")
RULE = re.compile(r"^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$")
SETEXT = re.compile(r"^\s{0,3}(=+|-+)\s*$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
TASK = re.compile(r"^\[([ xX])\]\s+(.*)$")

_CODE = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~>])")
_IMAGE = re.compile(r"!\[([^\]\n]*)\]\(([^)\s]+)(?:\s+&quot;([^)]*?)&quot;)?\)")
_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)(?:\s+&quot;([^)]*?)&quot;)?\)")
_AUTOLINK = re.compile(r"&lt;((?:https?://|mailto:)[^\s&]+(?:&amp;[^\s&]+)*)&gt;")
_BARE = re.compile(r"(?<![\w/\"'=])(https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]])")
_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])")
_STRIKE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")
_STASH = re.compile(r"\x00(\d+)\x00")


def _safe(url):
    return url if SAFE_URL.match(url) else ""


def _is_external(url):
    return url.lower().startswith(("http://", "https://"))


def inline(text):
    """Inline formatting of one already-escaped chunk of text."""
    stash = []

    def keep(markup):
        stash.append(markup)
        return f"\x00{len(stash) - 1}\x00"

    text = _CODE.sub(lambda m: keep(f"<code>{m.group(2).strip()}</code>"), text)
    text = _ESCAPE.sub(lambda m: keep(m.group(1)), text)

    def image(m):
        alt, url, title = m.group(1), _safe(m.group(2)), m.group(3)
        if not url:
            return alt
        t = f' title="{title}"' if title else ""
        return keep(f'<img src="{url}" alt="{alt}"{t} loading="lazy" class="img-fluid rounded border">')

    def anchor(label, url, title=None):
        url = _safe(url)
        if not url:
            return label
        t = f' title="{title}"' if title else ""
        extra = ' target="_blank" rel="noopener noreferrer nofollow"' if _is_external(url) else ""
        return keep(f'<a href="{url}"{t}{extra}>{label}</a>')

    text = _IMAGE.sub(image, text)
    for _ in range(2):                                    # [![badge](img)](url): the inner image is already stashed, then the link
        text = _LINK.sub(lambda m: anchor(m.group(1), m.group(2), m.group(3)), text)
    text = _AUTOLINK.sub(lambda m: anchor(m.group(1), m.group(1)), text)
    text = _BARE.sub(lambda m: anchor(m.group(1), m.group(1)), text)
    text = _BOLD.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", text)
    text = _ITALIC.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", text)
    text = _STRIKE.sub(lambda m: f"<del>{m.group(1)}</del>", text)
    for _ in range(3):                                    # stashed pieces can contain stashed pieces
        text = _STASH.sub(lambda m: stash[int(m.group(1))], text)
    return text


def _cells(line):
    line = line.strip().replace("\\|", "\x02").strip("|")        # \| is a literal pipe inside a cell
    return [c.strip().replace("\x02", "|") for c in line.split("|")]


def _aligns(sep):
    out = []
    for c in _cells(sep):
        left, right = c.startswith(":"), c.endswith(":")
        out.append("center" if left and right else "right" if right else "left" if left else "")
    return out


def _kind(marker):
    return marker[-1] if marker[0].isdigit() else marker


def _indent(line):
    return len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip(" "))


class _Renderer:
    def __init__(self):
        self.toc, self.used = [], set()

    def heading_id(self, title):
        base = slugify(re.sub(r"[`*_~]", "", title)) or "section"
        slug, n = base, 2
        while slug in self.used:
            slug, n = f"{base}-{n}", n + 1
        self.used.add(slug)
        return slug

    def heading(self, level, title):
        hid = self.heading_id(title)
        if level in (2, 3):
            self.toc.append((level, hid, re.sub(r"[`*_~]", "", title)))
        return f'<h{level} id="{hid}">{inline(html.escape(title))}</h{level}>'

    @staticmethod
    def starts_block(line, nxt=None):
        return bool(FENCE.match(line) or HEADING.match(line) or LIST_ITEM.match(line) or RULE.match(line)
                    or line.lstrip().startswith(">"))

    def blocks(self, lines):
        out, i = [], 0
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
                continue

            fence = FENCE.match(line)
            if fence:
                marker, lang = fence.group(1), re.sub(r"[^\w+#.-]", "", fence.group(2))
                i += 1
                code = []
                closing = re.compile(r"^\s{0,3}" + re.escape(marker[0]) + "{" + str(len(marker)) + r",}\s*$")
                while i < len(lines) and not closing.match(lines[i]):
                    code.append(lines[i])
                    i += 1
                i += 1
                cls = f' class="language-{lang}"' if lang else ""
                out.append(f'<pre class="help-code"><code{cls}>{html.escape(chr(10).join(code))}</code></pre>')
                continue

            h = HEADING.match(line)
            if h:
                out.append(self.heading(len(h.group(1)), h.group(2)))
                i += 1
                continue

            if RULE.match(line):
                out.append("<hr>")
                i += 1
                continue

            if line.lstrip().startswith(">"):
                quote = []
                while i < len(lines) and lines[i].strip() and lines[i].lstrip().startswith(">"):
                    quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                out.append(f'<blockquote class="help-quote">{"".join(self.blocks(quote))}</blockquote>')
                continue

            if LIST_ITEM.match(line):
                html_list, i = self.list(lines, i)
                out.append(html_list)
                continue

            if "|" in line and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1]) and ("|" in lines[i + 1] or ":" in lines[i + 1]):
                head, aligns = _cells(line), _aligns(lines[i + 1])
                i += 2
                rows = []
                while i < len(lines) and "|" in lines[i] and lines[i].strip():
                    rows.append(_cells(lines[i]))
                    i += 1

                def cell(tag, text, n):
                    style = f' style="text-align:{aligns[n]}"' if n < len(aligns) and aligns[n] else ""
                    return f"<{tag}{style}>{inline(html.escape(text))}</{tag}>"

                th = "".join(cell("th", c, n) for n, c in enumerate(head))
                body = "".join("<tr>" + "".join(cell("td", c, n) for n, c in enumerate(r)) + "</tr>" for r in rows)
                out.append(f'<div class="table-responsive"><table class="table table-sm help-table"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>')
                continue

            para = [line]
            i += 1
            while i < len(lines) and lines[i].strip():
                setext = SETEXT.match(lines[i])
                if setext and len(para) == 1:                    # "Title\n=====" / "Title\n-----"
                    out.append(self.heading(1 if setext.group(1)[0] == "=" else 2, para[0].strip()))
                    para = None
                    i += 1
                    break
                if self.starts_block(lines[i]):
                    break
                para.append(lines[i])
                i += 1
            if para is not None:
                out.append(f"<p>{self.paragraph(para)}</p>")
        return out

    @staticmethod
    def paragraph(lines):
        parts = []
        for n, raw in enumerate(lines):
            hard = raw.endswith("  ") or raw.rstrip().endswith("\\")
            text = raw.strip()
            if raw.rstrip().endswith("\\") and not raw.rstrip().endswith("\\\\"):
                text = text[:-1].rstrip()
            parts.append(inline(html.escape(text)) + ("\x01" if hard and n < len(lines) - 1 else ""))
        return inline_join(parts)

    def list(self, lines, i):
        first = LIST_ITEM.match(lines[i])
        base = _indent(lines[i])
        ordered = first.group("marker")[0].isdigit()
        kind = _kind(first.group("marker"))                   # "-" "*" "+" or "." ")": a different marker starts a new list
        start = int(re.match(r"\d+", first.group("marker")).group()) if ordered else 1
        items, loose = [], False
        while i < len(lines):
            m = LIST_ITEM.match(lines[i])
            if not m or _indent(lines[i]) != base or _kind(m.group("marker")) != kind:
                break
            content = [m.group("text")]
            width = _indent(lines[i]) + len(m.group("marker")) + 1
            i += 1
            blank = False
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    blank = True
                    i += 1
                    continue
                if _indent(nxt) > base:                           # belongs to this item (continuation or nested block)
                    if blank:
                        content.append("")
                        loose = True
                    blank = False
                    content.append(nxt.expandtabs(4)[min(width, _indent(nxt)):])
                    i += 1
                    continue
                sibling = LIST_ITEM.match(nxt)
                if blank and sibling and _indent(nxt) == base and _kind(sibling.group("marker")) == kind:
                    loose = True                                  # blank line between sibling items = loose list
                break
            items.append(content)
        li = []
        for content in items:
            task = TASK.match(content[0])
            box = ""
            if task:
                content[0] = task.group(2)
                box = f'<input class="form-check-input me-1" type="checkbox" disabled{" checked" if task.group(1) in "xX" else ""}> '
            inner = "".join(self.blocks(content))
            if not loose:
                inner = re.sub(r"^<p>(.*?)</p>", r"\1", inner, count=1, flags=re.S)       # tight list: no paragraph around the text
            li.append(f'<li class="task-list-item">{box}{inner}</li>' if task else f"<li>{box}{inner}</li>")
        tag = "ol" if ordered else "ul"
        attr = f' start="{start}"' if ordered and start != 1 else ""
        return f"<{tag}{attr}>" + "".join(li) + f"</{tag}>", i


def inline_join(parts):
    return " ".join(p for p in parts).replace("\x01 ", "\x01").replace("\x01", "<br>")


def render(text):
    r = _Renderer()
    out = r.blocks((text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    return mark_safe("\n".join(out)), r.toc


def plain_text(text, limit=200):
    """Markdown stripped to a short plain-text excerpt (search results, summaries)."""
    t = re.sub(r"(`{3,}|~{3,}).*?\1", " ", text or "", flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?", "", t, flags=re.M)
    t = re.sub(r"[#>*_`|~]+|^-{3,}$|^=+$", " ", t, flags=re.M)
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"
