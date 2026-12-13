#!/usr/bin/env python3
r"""Turn the CV's LaTeX source into data for the website's /cv/ page.

    python bin/cv_from_latex.py _cv/cv.tex _data/cv_tex.json \
        [--updated YYYY-MM-DD] [--pdf-version HASH]

_pages/cv.md renders the JSON this writes (site.data.cv_tex). The deploy
workflow and bin/build_cv.py run it; the JSON is generated, not committed.

Between \begin{document} and \end{document} it reads:

  - \section{...} and \subsection{...};
  - the entry commands defined in cv.tex: \cvjob and \cvteaching
    (title, dates, organisation, place, \item list) and \cvdegree (the same
    four fields, then \cvtopic, \cvthesis, \cvdefense and \cvadvisor rows);
  - itemize lists, nested at most two deep, and plain paragraphs;
  - \cvheader, \pagestyle, \vspace, \newpage, \vfill and \center, which are
    layout or are shown elsewhere on the site, and are skipped.

Sections listed in LINKED_SECTIONS become a link to another page of the site
instead of being copied. Anything else stops the script with the line it is
on, so a new kind of entry fails the build instead of vanishing from the page.
"""

import argparse
import html
import json
import re
import sys

# Sections the web page points to instead of repeating.
LINKED_SECTIONS = {"Publications": "/publications/"}

# Commands that lay out the PDF and have no place on the web page.
SKIPPED = {
    "cvheader": 2,
    "pagestyle": 1,
    "vspace": 1,
    "newpage": 0,
    "clearpage": 0,
    "vfill": 0,
    "center": 1,
}

ENTRY_COMMANDS = {"cvjob", "cvteaching", "cvdegree"}


class CVError(Exception):
    pass


def strip_comments(src):
    """Drop % comments, keeping every newline so line numbers still match.

    A % is literal when escaped (\\%) and inside the URL of \\href or \\url,
    where hyperref reads it as part of the address.
    """
    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            m = re.match(r"\\(?:href|url)\s*\{", src[i:])
            if m:
                end = matching_brace(src, i + m.end() - 1)
                out.append(src[i : end + 1])
                i = end + 1
            else:
                out.append(src[i : i + 2])
                i += 2
        elif c == "%":
            nl = src.find("\n", i)
            i = n if nl == -1 else nl
        else:
            out.append(c)
            i += 1
    return "".join(out)


def matching_brace(s, open_pos):
    """Index of the } closing the { at open_pos."""
    depth = 0
    i = open_pos
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise CVError(f"line {line_of(s, open_pos)}: unclosed {{")


def matching_bracket(s, open_pos):
    """Index of the ] closing the [ at open_pos (an optional argument)."""
    depth = 0
    i = open_pos
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise CVError(f"line {line_of(s, open_pos)}: unclosed [")


def line_of(s, pos):
    return s.count("\n", 0, pos) + 1


class Source:
    """The stripped document, with a cursor. Positions index the whole file,
    so error messages give the line in cv.tex."""

    def __init__(self, text, start, end):
        self.s = text
        self.i = start
        self.end = end

    def fail(self, msg, pos=None):
        raise CVError(f"line {line_of(self.s, self.i if pos is None else pos)}: {msg}")

    def skip_space(self):
        while self.i < self.end and self.s[self.i].isspace():
            self.i += 1

    def at_end(self):
        self.skip_space()
        return self.i >= self.end

    def peek_command(self):
        m = re.match(r"\\([A-Za-z]+)\*?", self.s[self.i : self.end])
        return m.group(1) if m else None

    def read_command(self):
        m = re.match(r"\\([A-Za-z]+)\*?", self.s[self.i : self.end])
        if not m:
            self.fail("expected a command")
        self.i += m.end()
        return m.group(1)

    def read_arg(self):
        """Read one {...} argument and return (text, start position)."""
        self.skip_space()
        if self.i >= self.end or self.s[self.i] != "{":
            self.fail("expected {")
        close = matching_brace(self.s, self.i)
        start = self.i + 1
        self.i = close + 1
        return self.s[start:close], start

    def read_optional(self):
        self.skip_space()
        if self.i < self.end and self.s[self.i] == "[":
            self.i = matching_bracket(self.s, self.i) + 1


# ---------------------------------------------------------------------------
# Inline LaTeX to HTML
# ---------------------------------------------------------------------------

ESCAPED_CHARS = {"&": "&amp;", "%": "%", "_": "_", "#": "#", "$": "$", "{": "{", "}": "}", " ": " "}


def to_html(tex, doc, base):
    """Convert inline LaTeX (one field, item or paragraph) to HTML.

    doc and base locate the text in cv.tex for error messages.
    """
    out = []
    i, n = 0, len(tex)

    def fail(msg):
        raise CVError(f"line {line_of(doc, base + i)}: {msg}")

    def group(at):
        if at >= n or tex[at] != "{":
            fail("expected {")
        close = matching_brace(tex, at)
        return tex[at + 1 : close], at + 1, close + 1

    while i < n:
        c = tex[i]
        if c == "\\":
            if i + 1 < n and tex[i + 1] in ESCAPED_CHARS:
                out.append(ESCAPED_CHARS[tex[i + 1]])
                i += 2
                continue
            if tex.startswith("\\\\", i):
                out.append("<br>")
                i += 2
                continue
            m = re.match(r"\\([A-Za-z]+)\s*", tex[i:])
            if not m:
                fail(f"unsupported command {tex[i:i + 2]}")
            name = m.group(1)
            j = i + m.end()
            if name in ("textbf", "textit", "emph"):
                inner, start, after = group(j)
                tag = "strong" if name == "textbf" else "em"
                out.append(f"<{tag}>{to_html(inner, doc, base + start)}</{tag}>")
                i = after
            elif name == "href":
                url, _, after = group(j)
                k = after
                while k < n and tex[k].isspace():
                    k += 1
                text, start, after = group(k)
                out.append(f'<a href="{link(url)}">{to_html(text, doc, base + start)}</a>')
                i = after
            elif name == "url":
                url, _, after = group(j)
                out.append(f'<a href="{link(url)}">{html.escape(link(url, False))}</a>')
                i = after
            else:
                fail(f"unsupported command \\{name}")
        elif c == "{":
            inner, start, after = group(i)
            out.append(to_html(inner, doc, base + start))
            i = after
        elif c == "$":
            fail("math ($...$) is not supported on the web page")
        elif c == "~":
            out.append("&nbsp;")
            i += 1
        elif tex.startswith("---", i):
            out.append("—")
            i += 3
        elif tex.startswith("--", i):
            out.append("–")
            i += 2
        elif tex.startswith("``", i):
            out.append("“")
            i += 2
        elif tex.startswith("''", i):
            out.append("”")
            i += 2
        elif c == "`":
            out.append("‘")
            i += 1
        elif c == "'":
            out.append("’")
            i += 1
        else:
            out.append(html.escape(c, quote=False))
            i += 1
    return re.sub(r"\s+", " ", "".join(out)).strip()


def link(url, escape=True):
    url = re.sub(r"\\([%#&_])", r"\1", url.strip())
    return html.escape(url) if escape else url


def dates_html(tex, doc, base):
    # "Dec 2026 - Present" reads as a range: use an en dash.
    return to_html(re.sub(r"\s+-\s+", " -- ", tex), doc, base)


# ---------------------------------------------------------------------------
# Block structure
# ---------------------------------------------------------------------------


def split_items(tex, doc, base):
    """Split '\\item a \\item b' at top-level \\item; return [(text, offset)]."""
    items = []
    depth = 0
    i = 0
    starts = []
    while i < len(tex):
        if tex[i] == "\\":
            if tex.startswith("\\begin{itemize}", i):
                depth += 1
            elif tex.startswith("\\end{itemize}", i):
                depth -= 1
            elif depth == 0 and re.match(r"\\item(?![A-Za-z])", tex[i:]):
                starts.append(i)
            i += 2
            continue
        if tex[i] == "{":
            i = matching_brace(tex, i) + 1
            continue
        i += 1
    lead = tex[: starts[0]] if starts else tex
    if lead.strip():
        raise CVError(f"line {line_of(doc, base)}: text before the first \\item")
    for k, s in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(tex)
        body = tex[s + len("\\item") : end]
        if body.lstrip().startswith("["):
            raise CVError(f"line {line_of(doc, base + s)}: \\item[...] labels are not supported")
        items.append((body, base + s + len("\\item")))
    return items


def parse_items(tex, doc, base, depth=1):
    result = []
    for body, offset in split_items(tex, doc, base):
        m = re.search(r"\\begin\{itemize\}", body)
        if not m:
            result.append({"html": to_html(body, doc, offset)})
            continue
        if depth >= 2:
            raise CVError(f"line {line_of(doc, offset + m.start())}: lists nest at most two deep")
        inner_start, inner_end, after = itemize_span(body, m.start(), doc, offset)
        if body[after:].strip():
            raise CVError(f"line {line_of(doc, offset + after)}: text after a nested list")
        result.append(
            {
                "html": to_html(body[: m.start()], doc, offset),
                "children": parse_items(body[inner_start:inner_end], doc, offset + inner_start, depth + 1),
            }
        )
    return result


def itemize_span(tex, begin_pos, doc, base):
    """For \\begin{itemize} at begin_pos: (content start, content end, end of \\end{itemize})."""
    i = begin_pos + len("\\begin{itemize}")
    while i < len(tex) and tex[i].isspace():
        i += 1
    if i < len(tex) and tex[i] == "[":
        i = matching_bracket(tex, i) + 1
    start = i
    depth = 1
    while i < len(tex):
        if tex.startswith("\\begin{itemize}", i):
            depth += 1
            i += len("\\begin{itemize}")
        elif tex.startswith("\\end{itemize}", i):
            depth -= 1
            if depth == 0:
                return start, i, i + len("\\end{itemize}")
            i += len("\\end{itemize}")
        else:
            i += 1
    raise CVError(f"line {line_of(doc, base + begin_pos)}: \\begin{{itemize}} without \\end{{itemize}}")


def parse_degree_rows(tex, doc, base):
    rows = []
    src = Source(doc, base, base + len(tex))
    while not src.at_end():
        name = src.peek_command()
        if name == "cvtopic":
            src.read_command()
            text, at = src.read_arg()
            rows.append({"label": "Topic", "html": to_html(text, doc, at)})
        elif name == "cvthesis":
            src.read_command()
            url, _ = src.read_arg()
            title, at = src.read_arg()
            rows.append({"label": "Thesis", "html": f'<a href="{link(url)}">“{to_html(title, doc, at)}”</a>'})
        elif name == "cvdefense":
            src.read_command()
            text, at = src.read_arg()
            rows.append({"label": "Defended", "html": to_html(text, doc, at)})
        elif name == "cvadvisor":
            src.read_command()
            text, at = src.read_arg()
            rows.append({"label": "Advisor", "html": to_html(text, doc, at)})
        else:
            src.fail("a \\cvdegree may only contain \\cvtopic, \\cvthesis, \\cvdefense and \\cvadvisor")
    return rows


def parse(doc):
    begin = doc.find("\\begin{document}")
    end = doc.find("\\end{document}")
    if begin == -1 or end == -1:
        raise CVError("no \\begin{document} ... \\end{document}")
    src = Source(doc, begin + len("\\begin{document}"), end)

    sections = []
    blocks = None  # blocks of the current section

    while not src.at_end():
        pos = src.i
        name = src.peek_command()

        if name in ("section", "subsection"):
            src.read_command()
            title_tex, at = src.read_arg()
            title = to_html(title_tex, doc, at)
            if name == "section":
                section = {"title": title, "id": slug(title)}
                sections.append(section)
                if title in LINKED_SECTIONS:
                    section["link"] = LINKED_SECTIONS[title]
                    nxt = doc.find("\\section{", src.i, end)
                    src.i = end if nxt == -1 else nxt
                    blocks = None
                else:
                    blocks = section["blocks"] = []
            else:
                need_section(src, blocks, pos).append({"type": "heading", "title": title})

        elif name in SKIPPED:
            src.read_command()
            if name == "cvheader" and sections:
                src.fail("\\cvheader belongs before the first \\section", pos)
            src.read_optional()
            for _ in range(SKIPPED[name]):
                src.read_arg()

        elif name in ENTRY_COMMANDS:
            src.read_command()
            (title, t), (dates, d), (org, o), (place, p), (rest, r) = (src.read_arg() for _ in range(5))
            entry = {
                "type": "entry",
                "title": to_html(title, doc, t),
                "dates": dates_html(dates, doc, d),
                "org": to_html(org, doc, o),
                "place": to_html(place, doc, p),
            }
            if name == "cvdegree":
                entry["details"] = parse_degree_rows(rest, doc, r)
            else:
                entry["items"] = parse_items(rest, doc, r)
            need_section(src, blocks, pos).append(entry)

        elif doc.startswith("\\begin{itemize}", src.i):
            inner_start, inner_end, after = itemize_span(doc, src.i, doc, 0)
            items = parse_items(doc[inner_start:inner_end], doc, inner_start)
            need_section(src, blocks, pos).append({"type": "list", "items": items})
            src.i = after

        elif name is None or name in ("textbf", "textit", "emph", "href", "url"):
            # A paragraph: runs to the next blank line or block-level command.
            m = re.compile(r"\n\s*\n|\\(?:section|subsection|begin|cv[a-z]+|vspace|newpage|vfill|center)\b").search(
                doc, src.i, end
            )
            stop = m.start() if m and m.start() > src.i else end
            need_section(src, blocks, pos).append({"type": "paragraph", "html": to_html(doc[src.i : stop], doc, src.i)})
            src.i = stop

        else:
            src.fail(f"\\{name} is not supported here (see bin/cv_from_latex.py)")

    if not sections:
        raise CVError("no \\section found")
    return sections


def need_section(src, blocks, pos):
    if blocks is None:
        src.fail("content outside a \\section (or inside a linked one)", pos)
    return blocks


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"<[^>]+>", "", title).lower()).strip("-")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tex")
    ap.add_argument("json")
    ap.add_argument("--updated", help="date to show as 'Last updated', YYYY-MM-DD")
    ap.add_argument("--pdf-version", help="added to the PDF link as ?v=..., so browsers fetch a changed PDF")
    args = ap.parse_args()

    with open(args.tex, encoding="utf-8") as f:
        doc = strip_comments(f.read().replace("\r\n", "\n"))
    try:
        sections = parse(doc)
    except CVError as e:
        sys.exit(f"{args.tex}: {e}")

    data = {"sections": sections}
    if args.updated:
        data["updated"] = args.updated
    if args.pdf_version:
        data["pdf_version"] = args.pdf_version
    with open(args.json, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{args.json}: {len(sections)} sections from {args.tex}")


if __name__ == "__main__":
    main()
