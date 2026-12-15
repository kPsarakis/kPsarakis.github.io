#!/usr/bin/env python3
"""Cut the icon fonts down to the icons the built site uses.

Font Awesome Solid and Brands and Academicons hold about 2,100 icons in
some 300 KiB; the site shows about 20 of them. This keeps only those:

1. Reads which codepoint each `fa-*` and `ai-*` class draws, from the
   built main.css and academicons.min.css.
2. Collects the classes the built pages and scripts use (copy_code.js
   adds `fa-clipboard` at run time, so scripts count too).
3. Writes each font's cut-down copy under a name with a hash of its
   content, e.g. fa-solid-900.1a2b3c4d5e.woff2, and points the pages and
   stylesheets at it. A new name whenever the icons change, so Cloudflare's
   31-day cache of /assets/ never serves a copy without a new icon. The
   full fonts stay in place, unreferenced.
4. Gives a linked stylesheet it changed a new cache-busting query, for the
   same reason.

A new icon needs no step here: use its class and the next deploy keeps it.

The icons keep their exact outlines and metrics. On Linux and Android,
FreeType's auto-hinter tunes its snapping to the letters a font holds;
the full fonts hold letter icons and these don't, so an icon can land one
device pixel differently there (the BibTeX quote mark does). Keeping the
letters would make the fonts about three times larger.

Runs in the deploy workflow after `jekyll build` and before
bin/inline-critical-css.mjs, which inlines main.css into each page.
Local builds skip it and use the full fonts.

Usage: python bin/subset-icon-fonts.py [_site]
"""

import hashlib
import pathlib
import re
import sys

from fontTools import subset
from fontTools.ttLib import TTFont

SITE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "_site")
WEBFONTS = SITE / "assets" / "webfonts"
CSS = SITE / "assets" / "css"

# Font file -> the stylesheet that maps its classes to codepoints.
FONTS = {
    "fa-solid-900.woff2": "main.css",
    "fa-brands-400.woff2": "main.css",
    "fa-regular-400.woff2": "main.css",
    "academicons.woff2": "academicons.min.css",
}

# A rule whose selectors include `.fa-name` or `.ai-name::before` and whose
# body sets `--fa: "<glyph>"` (Font Awesome 6) or `content: "<glyph>"`
# (Academicons). The glyph is a literal character or a CSS escape.
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
SELECTOR = re.compile(r"^\.((?:fa|ai)-[a-z0-9-]+)(?:::?before)?$")
GLYPH = re.compile(r'(?:--fa|content)\s*:\s*"(\\[0-9a-fA-F]+\s?|[^"\\])"')
CLASS = re.compile(r"(?<![\w-])((?:fa|ai)-[a-z0-9-]+)")


def fail(message):
    sys.exit(f"subset-icon-fonts: {message}")


def icon_map(stylesheet):
    """Class name -> codepoint, for every icon the stylesheet defines."""
    icons = {}
    for selectors, body in RULE.findall(stylesheet.read_text(encoding="utf-8")):
        glyph = GLYPH.search(body)
        if not glyph:
            continue
        value = glyph.group(1).strip()
        codepoint = int(value[1:], 16) if value.startswith("\\") else ord(value)
        for selector in selectors.split(","):
            name = SELECTOR.match(selector.strip())
            if name:
                icons[name.group(1)] = codepoint
    return icons


def text_files(*patterns):
    for pattern in patterns:
        for path in SITE.rglob(pattern):
            if path.is_file():
                yield path


def cut(font_path, codepoints):
    # Keep the font-wide bounding box as it was: recalculated from the few
    # icons left, it moved some of them by half a pixel in Chrome.
    font = TTFont(font_path, recalcBBoxes=False)
    keep = sorted(set(codepoints) & set(font.getBestCmap()))
    options = subset.Options()
    # Keep every name record: the copyright and licence notices
    # (SIL OFL 1.1) stay in the cut-down font.
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.name_legacy = True
    options.layout_features = ["*"]
    options.notdef_outline = True
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=keep)
    subsetter.subset(font)
    out = font_path.with_suffix(".tmp")
    font.flavor = "woff2"
    font.save(out)
    data = out.read_bytes()
    digest = hashlib.sha256(data).hexdigest()[:10]
    final = font_path.with_name(f"{font_path.stem}.{digest}.woff2")
    out.replace(final)
    return final, len(keep), len(data)


def main():
    if not SITE.is_dir():
        fail(f"no built site at {SITE}; run `jekyll build` first")

    maps = {}
    for sheet in sorted(set(FONTS.values())):
        maps[sheet] = icon_map(CSS / sheet)
    # A format change (e.g. a Font Awesome upgrade) would leave the map
    # empty and every icon blank: stop the deploy instead.
    if len(maps["main.css"]) < 1000 or len(maps["academicons.min.css"]) < 100:
        sizes = {sheet: len(icons) for sheet, icons in maps.items()}
        fail(f"read too few icons from the stylesheets ({sizes}); has their format changed?")

    pages = list(text_files("*.html"))
    scripts = list(text_files("*.js", "*.json"))
    used = set()
    for path in pages + scripts:
        used.update(CLASS.findall(path.read_text(encoding="utf-8", errors="ignore")))
    known = {name for icons in maps.values() for name in icons}
    used &= known
    if not used:
        fail("found no icon classes in the built pages; nothing to keep")
    codepoints = {maps[s][n] for s in maps for n in used if n in maps[s]}

    renames = {}
    for name, sheet in FONTS.items():
        path = WEBFONTS / name
        if not path.is_file():
            fail(f"{path} is missing")
        before = path.stat().st_size
        final, kept, after = cut(path, codepoints)
        renames[name] = final.name
        print(
            f"{name}: kept {kept} glyphs, {before / 1024:.1f} KiB -> "
            f"{after / 1024:.1f} KiB as {final.name}"
        )

    # Point the pages (preloads) and stylesheets (@font-face) at the new names.
    changed_css = set()
    for path in pages + list(CSS.glob("*.css")):
        text = path.read_text(encoding="utf-8")
        new = text
        for old, fresh in renames.items():
            new = new.replace(f"webfonts/{old}", f"webfonts/{fresh}")
        if new != text:
            path.write_text(new, encoding="utf-8")
            if path.suffix == ".css":
                changed_css.add(path.name)

    # A stylesheet linked by URL keeps its old ?hash otherwise, and a cached
    # copy would point at the full font's old name.
    for sheet in changed_css:
        digest = hashlib.sha256((CSS / sheet).read_bytes()).hexdigest()[:20]
        link = re.compile(r"(/assets/css/" + re.escape(sheet) + r")\?[^\"'\s>]*")
        for path in pages:
            text = path.read_text(encoding="utf-8")
            new = link.sub(rf"\g<1>?{digest}", text)
            if new != text:
                path.write_text(new, encoding="utf-8")

    stale = re.compile(r"webfonts/(?:" + "|".join(re.escape(n) for n in FONTS) + r")\b")
    leftovers = [
        str(p.relative_to(SITE))
        for p in pages + list(CSS.glob("*.css"))
        if stale.search(p.read_text(encoding="utf-8"))
    ]
    if leftovers:
        fail(f"still pointing at a full icon font: {', '.join(sorted(leftovers)[:5])}")

    print(f"{len(used)} icons in use: {' '.join(sorted(used))}")


if __name__ == "__main__":
    main()
