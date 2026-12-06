"""Build the two portable Field Lab pages from their regular site assets."""
import base64
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = {"signal-detective": "Signal Detective.html", "two-engines-one-bridge": "Two Engines, One Bridge.html"}


def build(folder, name):
    source = ROOT / folder
    html = (source / "index.html").read_text()
    def style(match):
        stylesheet = source / match[1]
        css = stylesheet.read_text()
        def embed_font(font):
            data = (stylesheet.parent / font[1]).read_bytes()
            return 'url("data:font/woff2;base64,' + base64.b64encode(data).decode("ascii") + '")'
        css, count = re.subn(r'url\("([^"]+\.woff2)"\)', embed_font, css)
        if count:
            license_text = (stylesheet.parent / "fonts/OFL.txt").read_text()
            css = "/* " + license_text + " */\n" + css
        return "<style>\n" + css + "</style>"
    def script(match):
        code = (source / match[1]).read_text()
        # Inline classic scripts parse in the same order as the original page.
        return "<script>\n" + code + "\n</script>"
    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">', style, html)
    html = re.sub(r'<script src="([^"]+)"></script>', script, html)
    # Preserve source and dynamically-created firmware links, while fragment-only
    # case navigation must continue to refer to this standalone document.
    for prefix in ("sw", "docs", "playground", "test", "tour"):
        html = html.replace(f"='../{prefix}/", f"='{prefix}/")
        html = html.replace(f'href="../{prefix}/', f'href="{prefix}/')
    html = html.replace('href="export_', 'href="' + folder + '/export_')
    for site, filename in PAGES.items():
        html = html.replace('../' + site + '/index.html', filename)
    html = html.replace('../after-the-freeze/index.html', 'after-the-freeze/index.html')
    (ROOT / name).write_text(html)


if __name__ == "__main__":
    for folder, name in PAGES.items():
        build(folder, name)
