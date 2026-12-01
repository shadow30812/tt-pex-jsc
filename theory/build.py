"""Build the theory pages: theory/src/NN_name.md -> theory/html/NN_name.html (+ index.html).

    python3 theory/build.py          # HTML pages, plus html/book.html (everything in one page)
    python3 theory/build.py --pdf    # also theory/pex_theory.pdf (dark) and pex_theory_light.pdf, phone-sized (needs Chrome)

No packages needed. The Markdown subset understood here:
  # / ## / ### headings, paragraphs, - and 1. lists (one level, plus indented continuation
  lines), | tables |, ``` code blocks ```, > quotes, > **Note** / **In PEX** / **Pitfall**
  callouts, **bold**, *italic*, `code`, [links](x), ![images](x), and raw HTML lines (a line
  starting with '<' is copied as is, up to the next blank line).
The first line of each source is '# Title'; the second, '<!-- summary: ... -->'.
"""
import html
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = os.path.join(HERE, "src"), os.path.join(HERE, "html")
REPO = "https://github.com/shadow30812/tt-pex-jsc/blob/main/"
FIGS = os.path.join(HERE, "..", "docs", "figures")      # copied to html/figures, so html/ stands alone


def inline(t):
    t = html.escape(t, quote=False)
    codes = []

    def keep(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"
    t = re.sub(r"``\s?(.+?)\s?``", keep, t)               # ``code with a ` inside``
    t = re.sub(r"`([^`]+)`", keep, t)
    t = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", lambda m: f'<img src="{fix_link(m.group(2))}" alt="{m.group(1)}">', t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: f'<a href="{fix_link(m.group(2))}">{m.group(1)}</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    return re.sub("\x00(\\d+)\x00", lambda m: f"<code>{codes[int(m.group(1))]}</code>", t)


def fix_link(href):
    """Chapter links are written as NN_name.md in the sources; repo files as ../../path (they
    point to GitHub, so the pages work anywhere); docs/figures images become figures/."""
    href = href.replace("../../docs/figures/", "figures/")
    href = re.sub(r"^\.\./\.\./", REPO, href)          # other repo files: link to GitHub
    return re.sub(r"^(\d\d_[\w]+)\.md", r"\1.html", href)


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"<.*?>", "", t).lower()).strip("-")


def convert(md):
    lines = md.split("\n")
    out, toc, i = [], [], 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s:
            i += 1
        elif s.startswith("```"):
            lang = s[3:].strip()
            j = i + 1
            while not lines[j].strip().startswith("```"):
                j += 1
            body = html.escape("\n".join(lines[i + 1:j]))
            out.append(f'<pre class="{lang}"><code>{body}</code></pre>')
            i = j + 1
        elif s.startswith("<"):
            j = i
            while j < len(lines) and lines[j].strip():
                j += 1
            out.append("\n".join(lines[i:j]))
            i = j
        elif m := re.match(r"(#{1,4})\s+(.*)", s):
            n, text = len(m.group(1)), inline(m.group(2))
            sid = slug(m.group(2))
            if n in (2, 3):
                toc.append((n, sid, text))
            out.append(f'<h{n} id="{sid}">{text}</h{n}>')
            i += 1
        elif s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not re.match(r"^:?-+:?$", r[0])]
            t = ['<div class="table"><table><thead><tr>']
            t += [f"<th>{inline(c)}</th>" for c in head]
            t.append("</tr></thead><tbody>")
            for r in body:
                t.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
            out.append("".join(t) + "</tbody></table></div>")
        elif s.startswith(">"):
            block = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                block.append(lines[i].strip()[1:].strip())
                i += 1
            kind = "quote"
            m = re.match(r"\*\*(Note|In PEX|Pitfall|Try it)\*\*\s*(.*)", block[0])
            if m:
                kind = slug(m.group(1))
                block[0] = m.group(2)
                label = f'<div class="label">{m.group(1)}</div>'
            else:
                label = ""
            inner = convert("\n".join(block))[0]
            out.append(f'<div class="callout {kind}">{label}{inner}</div>')
        elif re.match(r"(-|\d+\.)\s", s):
            ordered = s[0].isdigit()
            items = []
            while i < len(lines):
                t = lines[i]
                if re.match(r"\s*(-|\d+\.)\s", t) and not t.startswith("    "):
                    items.append(re.sub(r"^\s*(-|\d+\.)\s+", "", t))
                elif t.startswith("  ") and t.strip() and items:
                    items[-1] += " " + t.strip()
                else:
                    break
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(
                    r"\s*(#|```|\||>|-\s|\d+\.\s|<)", lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out), toc


CSS = """
:root{--bg:#fbfaf7;--fg:#1d1f23;--muted:#5d636b;--line:#e2ddd3;--panel:#f3efe7;--accent:#1f5fa8;
--code:#f1ede4;--note:#e8f0fa;--note-b:#1f5fa8;--pex:#eaf5ec;--pex-b:#2e7d4f;--pit:#fbeee6;--pit-b:#b5532a;
--try:#f4eefa;--try-b:#6b4aa0;--side:#f3efe7}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#16181c;--fg:#e4e2dd;--muted:#a0a4aa;
--line:#2d3138;--panel:#1d2026;--accent:#7fb0ea;--code:#22262d;--note:#1b2633;--note-b:#7fb0ea;--pex:#1a2a20;
--pex-b:#7cc79a;--pit:#2e211b;--pit-b:#e39a76;--try:#251f30;--try-b:#b9a0e3;--side:#1b1e23}}
:root[data-theme=dark]{--bg:#16181c;--fg:#e4e2dd;--muted:#a0a4aa;--line:#2d3138;--panel:#1d2026;--accent:#7fb0ea;
--code:#22262d;--note:#1b2633;--note-b:#7fb0ea;--pex:#1a2a20;--pex-b:#7cc79a;--pit:#2e211b;--pit-b:#e39a76;
--try:#251f30;--try-b:#b9a0e3;--side:#1b1e23}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.65 Charter,"Bitstream Charter","Iowan Old Style",Georgia,serif}
.wrap{display:grid;grid-template-columns:270px minmax(0,1fr);min-height:100vh}
nav.side{background:var(--side);border-right:1px solid var(--line);padding:22px 18px;position:sticky;top:0;
height:100vh;overflow:auto;font:14px/1.45 system-ui,sans-serif}
nav.side a{color:var(--fg);text-decoration:none;display:block;padding:4px 8px;border-radius:6px}
nav.side a:hover{background:var(--panel)} nav.side a.cur{background:var(--accent);color:var(--bg)}
nav.side .brand{font-weight:700;font-size:15px;margin:0 8px 14px}
nav.side .num{color:var(--muted);display:inline-block;width:2.1em} nav.side a.cur .num{color:inherit}
main{max-width:860px;padding:40px 48px 80px;width:100%}
h1{font-size:2.1em;line-height:1.2;margin:.2em 0 .3em} .summary{color:var(--muted);font-size:1.08em;margin-bottom:1.6em}
h2{font-size:1.45em;margin-top:2.1em;padding-top:.4em;border-top:1px solid var(--line)}
h3{font-size:1.15em;margin-top:1.7em} h4{font-size:1em;margin-top:1.3em}
a{color:var(--accent)} code{background:var(--code);padding:.1em .35em;border-radius:4px;font-size:.86em;
font-family:"JetBrains Mono",Menlo,Consolas,monospace}
pre{background:var(--code);padding:14px 16px;border-radius:8px;overflow:auto;font-size:.84em;line-height:1.5}
pre code{background:none;padding:0;font-size:1em}
.table{overflow-x:auto;margin:1em 0} table{border-collapse:collapse;font-size:.9em;width:100%}
th,td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top} th{background:var(--panel)}
.callout{border-left:4px solid var(--note-b);background:var(--note);padding:10px 16px;border-radius:0 8px 8px 0;margin:1.2em 0}
.callout p{margin:.4em 0} .callout .label{font:700 12px system-ui,sans-serif;text-transform:uppercase;
letter-spacing:.06em;color:var(--note-b)}
.callout.in-pex{background:var(--pex);border-color:var(--pex-b)} .callout.in-pex .label{color:var(--pex-b)}
.callout.pitfall{background:var(--pit);border-color:var(--pit-b)} .callout.pitfall .label{color:var(--pit-b)}
.callout.try-it{background:var(--try);border-color:var(--try-b)} .callout.try-it .label{color:var(--try-b)}
.callout.quote{background:var(--panel);border-color:var(--line)}
img{max-width:100%;background:#fff;border-radius:6px;border:1px solid var(--line)}
figure{margin:1.4em 0;text-align:center} figure svg{max-width:100%;height:auto}
figcaption{color:var(--muted);font-size:.9em;margin-top:.4em}
svg text{font-family:system-ui,sans-serif}
.toc{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 18px;
font:14px/1.5 system-ui,sans-serif;margin-bottom:2em} .toc a{text-decoration:none} .toc .h3{margin-left:1.2em}
.pager{display:flex;justify-content:space-between;gap:16px;margin-top:3em;border-top:1px solid var(--line);
padding-top:1em;font:15px system-ui,sans-serif}
.theme{font:13px system-ui,sans-serif;background:var(--panel);color:var(--fg);border:1px solid var(--line);
border-radius:6px;padding:4px 10px;cursor:pointer}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px;margin:1.5em 0}
.card{border:1px solid var(--line);border-radius:10px;padding:14px 16px;background:var(--panel);text-decoration:none;color:var(--fg)}
.card:hover{border-color:var(--accent)} .card b{display:block;margin-bottom:4px} .card span{color:var(--muted);font-size:.88em}
.navbtn{font:13px system-ui,sans-serif;background:var(--panel);color:var(--fg);border:1px solid var(--line);
border-radius:6px;padding:4px 10px;cursor:pointer;margin-right:8px}
.bar{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
html.nonav .wrap{grid-template-columns:minmax(0,1fr)} html.nonav nav.side{display:none}
html.nonav main{margin:0 auto}
@media (max-width:860px){.wrap{display:block} nav.side{position:static;height:auto;border-right:0;
border-bottom:1px solid var(--line)} main{padding:24px 16px 60px}}
@media print{nav.side,.bar{display:none} .wrap{display:block}}
"""

THEME_JS = """<script>
(function(){var r=document.documentElement,k='pex-theory-theme';
try{var t=localStorage.getItem(k);if(t)r.setAttribute('data-theme',t);}catch(e){}
var nk='pex-theory-nav',nv=null;try{nv=localStorage.getItem(nk);}catch(e){}
if(nv==='hidden'||(nv===null&&matchMedia('(max-width: 860px)').matches))r.classList.add('nonav');
window.toggleNav=function(){var h=r.classList.toggle('nonav');try{localStorage.setItem(nk,h?'hidden':'shown');}catch(e){}};
window.toggleTheme=function(){var d=r.getAttribute('data-theme')||
(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');var n=d==='dark'?'light':'dark';
r.setAttribute('data-theme',n);try{localStorage.setItem(k,n);}catch(e){}};})();
</script>"""


def page(title, body, nav, cur):
    links = [f'<a href="index.html" class="{"cur" if cur == "index" else ""}">Start here</a>']
    for name, num, t, _ in nav:
        c = "cur" if name == cur else ""
        links.append(f'<a href="{name}.html" class="{c}"><span class="num">{num}</span>{t}</a>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{CSS}</style>{THEME_JS}</head>
<body><div class="wrap"><nav class="side"><div class="brand">PEX theory</div>{''.join(links)}</nav>
<main><div class="bar"><button class="navbtn" onclick="toggleNav()">&#9776; Contents</button>
<button class="theme" onclick="toggleTheme()">Light / dark</button></div>{body}</main></div></body></html>
"""


PRINT_CSS = """
@page{size:110mm 196mm;margin:0}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact;background:var(--bg)}
body{font-size:10.5pt;line-height:1.5;background:var(--bg)}
main{max-width:none;padding:9mm 7mm 10mm;box-decoration-break:clone;-webkit-box-decoration-break:clone}
/* page margins print white, so the margin is padding repeated on every page (clone) */
h1{font-size:1.7em;break-before:page;margin-top:0} h1.book{break-before:auto;font-size:2.2em;margin-top:30%}
h2{font-size:1.3em;break-after:avoid} h3,h4{break-after:avoid}
.toc,.pager,.theme,.navbtn,.bar{display:none}
table{font-size:.78em} th,td{padding:3px 5px}
pre{white-space:pre-wrap;word-break:break-word;font-size:.72em}
.callout,figure,tr,pre{break-inside:avoid} figure svg,img{max-width:100%;height:auto}
.contents a{display:block;text-decoration:none;color:var(--fg);padding:2px 0}
"""


def book(nav, bodies, intro, theme="dark"):
    """All chapters in one page (html/book.html), for printing. Chapter links become in-page
    anchors; heading ids get a chapter prefix so they stay unique."""
    parts = [f'<h1 class="book">PEX theory</h1><p class="summary">From transistors to a verified chip: '
             f'the theory behind everything the PEX project does, in {len(nav)} chapters.</p>',
             intro.split('<h2 id="chapters">')[0],
             '<h2>Contents</h2><div class="contents">' +
             "".join(f'<a href="#{n}">{num}. {t}</a>' for n, num, t, _ in nav) + "</div>"]
    for name, num, title, summary in nav:
        body, _ = convert(bodies[name])
        body = re.sub(r'id="([^"]+)"', lambda m: f'id="{name[:2]}-{m.group(1)}"', body)
        body = re.sub(r'href="#([^"]+)"', lambda m: f'href="#{name[:2]}-{m.group(1)}"', body)
        body = re.sub(r'href="(\d\d_\w+)\.html(#[^"]*)?"', lambda m: f'href="#{m.group(1)}"', body)
        parts.append(f'<h1 id="{name}">{num}. {title}</h1><p class="summary">{inline(summary)}</p>{body}')
    return (f'<!doctype html><html lang="en" data-theme="{theme}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>PEX theory</title>'
            f'<style>{CSS}{PRINT_CSS}</style></head><body><main>{"".join(parts)}</main></body></html>')


def pdf(src, dst):
    """Print src to dst with headless Chrome (the only extra tool the PDF needs)."""
    import subprocess
    import tempfile
    chrome = next((c for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
                   if shutil.which(c)), None)
    if not chrome:
        raise SystemExit("--pdf needs Chrome or Chromium on PATH")
    # A throwaway profile, never the user's, in a short path: Chrome aborts if the path of its
    # singleton socket (under TMPDIR) is too long.
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="pexpdf") as prof:
        subprocess.run([chrome, "--headless", "--disable-gpu", f"--user-data-dir={prof}",
                        "--no-pdf-header-footer", "--generate-pdf-document-outline",
                        f"--print-to-pdf={dst}", "file://" + src],
                       check=True, capture_output=True, env=dict(os.environ, TMPDIR=prof))


def main():
    os.makedirs(os.path.join(OUT, "figures"), exist_ok=True)
    for f in os.listdir(FIGS):
        shutil.copyfile(os.path.join(FIGS, f), os.path.join(OUT, "figures", f))
    files = sorted(f for f in os.listdir(SRC) if re.match(r"\d\d_.*\.md$", f))
    nav, bodies = [], {}
    for f in files:
        md = open(os.path.join(SRC, f), encoding="utf-8").read()
        title = md.split("\n", 1)[0].lstrip("# ").strip()
        m = re.search(r"<!-- summary: (.*?) -->", md)
        summary = m.group(1) if m else ""
        name = f[:-3]
        nav.append((name, name[:2], title, summary))
        bodies[name] = md.split("\n", 1)[1].replace(m.group(0), "") if m else md.split("\n", 1)[1]
    for k, (name, num, title, summary) in enumerate(nav):
        body, toc = convert(bodies[name])
        t = "".join(f'<div class="h{n}"><a href="#{sid}">{text}</a></div>' for n, sid, text in toc)
        prev = f'<a href="{nav[k - 1][0]}.html">&larr; {nav[k - 1][2]}</a>' if k else '<a href="index.html">&larr; Start here</a>'
        nxt = f'<a href="{nav[k + 1][0]}.html">{nav[k + 1][2]} &rarr;</a>' if k + 1 < len(nav) else "<span></span>"
        full = (f"<h1>{num}. {title}</h1><p class='summary'>{inline(summary)}</p>"
                f"<div class='toc'><b>On this page</b>{t}</div>{body}"
                f"<div class='pager'>{prev}{nxt}</div>")
        with open(os.path.join(OUT, name + ".html"), "w", encoding="utf-8") as fh:
            fh.write(page(f"{num}. {title}", full, nav, name))
    intro, _ = convert(open(os.path.join(SRC, "index.md"), encoding="utf-8").read())
    cards = "".join(f'<a class="card" href="{n}.html"><b>{num}. {t}</b><span>{inline(s)}</span></a>'
                    for n, num, t, s in nav)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(page("PEX theory", intro.replace("<!-- cards -->", f'<div class="cards">{cards}</div>'),
                      nav, "index"))
    with open(os.path.join(OUT, "book.html"), "w", encoding="utf-8") as fh:
        fh.write(book(nav, bodies, intro))
    with open(os.path.join(OUT, "book_light.html"), "w", encoding="utf-8") as fh:
        fh.write(book(nav, bodies, intro, theme="light"))
    print(f"wrote {len(nav) + 1} pages and book.html to {os.path.relpath(OUT)}")
    if "--pdf" in sys.argv:
        for src, name in (("book.html", "pex_theory.pdf"), ("book_light.html", "pex_theory_light.pdf")):
            dst = os.path.join(HERE, name)
            pdf(os.path.join(OUT, src), dst)
            print(f"wrote {os.path.relpath(dst)}")


if __name__ == "__main__":
    main()
