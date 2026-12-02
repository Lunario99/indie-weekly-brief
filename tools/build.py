#!/usr/bin/env python3
"""Build one brief's HTML page, then regenerate index.html and feed.xml from briefs/manifest.json.

Usage (run from anywhere):
  python3 tools/build.py --slug 2026-12-02 --headline "One-line headline" --now 2026-12-02T00:34:45Z

Needs: briefs/<slug>.md (and optionally briefs/img/<slug>-cover.png). pip package: markdown.
Slug is the ISO run date, optionally with a suffix (2026-12-02-2). Existing pages are never rebuilt.
"""
import argparse, html, json, pathlib, re
import xml.etree.ElementTree as ET
import markdown

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://lunario99.github.io/indie-weekly-brief/"
FEED_URL = BASE + "feed.xml"
FEED_CAP = 52
SANS = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif'

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1d1f;--muted:#6a6a70;--line:#dcd8cf;--accent:#a3231f;--link:#1f5fa3;--tl:#f3ece2}
@media (prefers-color-scheme:dark){:root{--bg:#141416;--fg:#e9e9ec;--muted:#a1a1a8;--line:#34343a;--accent:#ff7a6b;--link:#7db4ff;--tl:#201b19}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);font:18px/1.7 Georgia,"Iowan Old Style","Times New Roman",serif}
main{max-width:40rem;margin:0 auto;padding:1.25rem 1.1rem 3.5rem}
a{color:var(--link);text-underline-offset:3px;word-break:break-word}
.sans,h1,h2,.t,.m,.s,.back,footer,blockquote{font-family:__SANS__}
.back{display:inline-block;margin:.25rem 0 1rem;font-size:.9rem}
h1{font-size:2.2rem;line-height:1.12;margin:.25rem 0 .6rem;letter-spacing:-.02em}
article>p{margin:.15rem 0;font-family:__SANS__;font-size:.95rem;color:var(--muted)}
article>p strong{font-weight:600;color:var(--fg)}
blockquote{margin:1.4rem 0 0;padding:.1rem 0 .1rem .9rem;border-left:3px solid var(--line);color:var(--muted);font-size:.88rem;line-height:1.55}
blockquote p{margin:.3rem 0}
h2{font-size:.78rem;text-transform:uppercase;letter-spacing:.14em;color:var(--accent);margin:3rem 0 .4rem;padding-top:1rem;border-top:2px solid var(--fg)}
ul{padding-left:1.25rem;margin:.6rem 0}
section.sec>ul{list-style:none;padding:0;margin:0}
section.sec>ul>li{padding:1.15rem 0;border-bottom:1px solid var(--line);display:flow-root;overflow-wrap:anywhere}
section.sec>ul>li:last-child{border-bottom:0}
section.sec>ul>li ul{margin:.5rem 0 0}
section.sec>ul>li ul li{margin:.25rem 0}
li.e .t{font-size:.92rem;font-weight:400;line-height:1.35;color:var(--muted);margin-bottom:.25rem}
li.e .t strong{font-size:1.15rem;font-weight:700;color:var(--fg)}
li.e .m{font-size:.84rem;line-height:1.5;color:var(--muted);margin-bottom:.45rem}
li.e .b{margin-bottom:.35rem}
li.e .s{font-size:.85rem}
li.e .s a{text-decoration:none;font-weight:600}
li.e .s a:hover{text-decoration:underline}
li.cmp{border-left:3px solid var(--accent);padding-left:1rem!important}
li.cmp .b:first-of-type{margin-top:0}
li.e img{display:block;width:100%;height:auto;border-radius:6px;margin:0 0 .7rem;background:var(--line)}
@media (min-width:640px){li.e img{float:right;width:240px;margin:.2rem 0 .6rem 1.1rem}}
section.tldr{margin-top:1.8rem;padding:0 0 .6rem;border-top:2px solid var(--accent);border-bottom:1px solid var(--line)}
section.tldr h2{border-top:0;margin-top:.9rem;padding-top:0}
section.tldr ul{padding-left:1.1rem}
section.tldr li{margin:.55rem 0;font-size:1.04rem;line-height:1.6}
section.tldr li::marker{color:var(--accent)}
.hero{width:100%;height:auto;border-radius:8px;display:block;margin:.5rem 0 1.1rem}
hr{border:0;border-top:1px solid var(--line);margin:2.5rem 0}
footer{color:var(--muted);font-size:.85rem;margin-top:2.5rem}
ul.briefs{list-style:none;padding:0}
ul.briefs li{padding:1rem 0;border-bottom:1px solid var(--line)}
ul.briefs .d{display:block;font-weight:700;font-family:__SANS__}
""".replace("__SANS__", SANS)


def display_date(slug):
    return f"{slug[8:10]}-{slug[5:7]}-{slug[0:4]}"


def plain(x):
    return re.sub(r"<[^>]+>", "", x)


def style_entries(h):
    """Split entry lines (title / stats / summary / source) into styled blocks. Page only, not the feed."""
    def fix(m):
        inner = m.group(1)
        if "<ul>" in inner:
            return m.group(0)
        img = ""
        im = re.match(r"\s*(<img [^>]*>)\s*<br />\s*", inner)
        if im:
            img, inner = im.group(1), inner[im.end():]
        lines = [l.strip() for l in re.split(r"<br />\s*", inner) if l.strip()]
        if len(lines) < 2 and not img:
            return m.group(0)
        cls = "e cmp" if lines and lines[0].startswith("\U0001F6A9") else "e"
        src = ""
        if len(lines) > 1 and "<a " in lines[-1] and len(plain(lines[-1])) < 90:
            src = lines.pop()
        out = [img]
        if lines and len(plain(lines[0])) <= 170:
            out.append(f'<div class="t">{lines[0]}</div>')
            rest = lines[1:]
            if len(rest) >= 2:
                out.append(f'<div class="m">{rest[0]}</div>')
                rest = rest[1:]
        else:
            rest = lines
        out += [f'<div class="b">{r}</div>' for r in rest]
        if src:
            out.append(f'<div class="s">{src}</div>')
        return f'<li class="{cls}">' + "".join(out) + "</li>"
    return re.sub(r"<li>(.*?)</li>", fix, h, flags=re.S)


def render_body(md_text):
    md_text = re.sub(r"(?m)^  - ", "    - ", md_text)  # python-markdown needs 4-space nesting
    body = markdown.Markdown(extensions=["extra", "nl2br", "sane_lists"]).convert(md_text)
    parts = re.split(r"(?=<h2>)", body)
    out = [parts[0]]
    for s in parts[1:]:
        title = re.match(r"<h2>(.*?)</h2>", s).group(1)
        cls = "tldr" if title.strip().lower().startswith("tl;dr") else "sec"
        out.append(f'<section class="{cls}">{s}</section>')
    return re.sub(r"<img ", '<img loading="lazy" ', "".join(out))


def tldr_plain(md_text):
    m = re.search(r"## TL;DR\n(.*?)\n## ", md_text, re.S)
    t = re.sub(r"[*_`]", "", m.group(1) if m else "")
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t).strip()


def cover_info(slug):
    path = ROOT / "briefs" / "img" / f"{slug}-cover.png"
    return (path.exists(), f"img/{slug}-cover.png", f"{BASE}briefs/img/{slug}-cover.png")


def build_page(slug):
    md_text = (ROOT / "briefs" / f"{slug}.md").read_text(encoding="utf-8")
    dd = display_date(slug)
    has_cover, rel, absu = cover_info(slug)
    alt = f"Weekly Indie Releases Brief, {dd}"
    hero = f'<img class="hero" src="{rel}" width="1200" height="630" alt="{alt}">' if has_cover else ""
    og = (f'<meta property="og:image" content="{absu}">\n<meta name="twitter:card" content="summary_large_image">\n'
          if has_cover else "")
    article = hero + style_entries(render_body(md_text))
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weekly Indie Releases Brief — {dd}</title>
<link rel="alternate" type="application/atom+xml" title="Weekly Indie Releases Brief" href="{FEED_URL}">
<meta property="og:title" content="Weekly Indie Releases Brief — {dd}">
{og}<style>{CSS}</style>
</head>
<body>
<main>
<a class="back" href="../index.html">← All briefs</a>
<article>
{article}
</article>
<footer><a href="../index.html">← All briefs</a> · <a href="../feed.xml">RSS feed</a></footer>
</main>
</body>
</html>
"""
    (ROOT / "briefs" / f"{slug}.html").write_text(page, encoding="utf-8")


def build_index(entries):
    items = "\n".join(
        f'<li><span class="d"><a href="briefs/{e["slug"]}.html">{display_date(e["slug"])}</a></span>{html.escape(e["headline"])}</li>'
        for e in entries)
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weekly Indie Releases Brief</title>
<link rel="alternate" type="application/atom+xml" title="Weekly Indie Releases Brief" href="{FEED_URL}">
<style>{CSS}</style>
</head>
<body>
<main>
<h1>Weekly Indie Releases Brief</h1>
<p>A Monday brief on indie releases, with a focus on first-person horror, tactical roguelites and Godot-made games. Subscribe: <a href="feed.xml">feed.xml</a></p>
<ul class="briefs">
{items}
</ul>
</main>
</body>
</html>
"""
    (ROOT / "index.html").write_text(page, encoding="utf-8")


def build_feed(entries, now):
    out = [f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Weekly Indie Releases Brief</title>
  <id>{FEED_URL}</id>
  <link rel="self" type="application/atom+xml" href="{FEED_URL}"/>
  <link rel="alternate" type="text/html" href="{BASE}"/>
  <updated>{now}</updated>
  <author><name>Weekly Indie Releases Brief</name></author>"""]
    for e in entries[:FEED_CAP]:
        slug = e["slug"]
        md_text = (ROOT / "briefs" / f"{slug}.md").read_text(encoding="utf-8")
        has_cover, _, absu = cover_info(slug)
        alt = f"Weekly Indie Releases Brief, {display_date(slug)}"
        hero = f'<p><img src="{absu}" width="1200" height="630" alt="{alt}"></p>' if has_cover else ""
        content = hero + render_body(md_text)
        assert "]]>" not in content
        url = f"{BASE}briefs/{slug}.html"
        out.append(f"""  <entry>
    <id>{url}</id>
    <title>Weekly Indie Releases Brief — {display_date(slug)}</title>
    <link rel="alternate" type="text/html" href="{url}"/>
    <published>{e["published"]}</published>
    <updated>{e["updated"]}</updated>
    <summary type="text">{html.escape(tldr_plain(md_text))}</summary>
    <content type="html"><![CDATA[{content}]]></content>
  </entry>""")
    out.append("</feed>\n")
    (ROOT / "feed.xml").write_text("\n".join(out), encoding="utf-8")
    ET.parse(ROOT / "feed.xml")  # raises if the XML is not valid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--headline", required=True)
    ap.add_argument("--now", required=True, help="RFC 3339 UTC, e.g. 2026-12-07T00:50:00Z")
    a = ap.parse_args()

    mpath = ROOT / "briefs" / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else []
    cur = next((e for e in manifest if e["slug"] == a.slug), None)
    if cur:
        cur["headline"], cur["updated"] = a.headline, a.now
    else:
        manifest.append({"slug": a.slug, "headline": a.headline, "published": a.now, "updated": a.now})
    manifest.sort(key=lambda e: (e["published"], e["slug"]), reverse=True)
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    build_page(a.slug)
    build_index(manifest)
    build_feed(manifest, a.now)
    (ROOT / ".nojekyll").touch()
    print("built", f"{BASE}briefs/{a.slug}.html", "| entries in feed:", min(len(manifest), FEED_CAP))


if __name__ == "__main__":
    main()
