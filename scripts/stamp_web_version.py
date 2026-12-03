"""Stamp every module import, stylesheet and data URL of the web terminal with a content hash (?v=<hash>).

Browsers cache ES modules aggressively and relative imports do not inherit the page's query string, so without
this a returning visitor can run a mix of old and new modules. Run after any change under web/app or web/data.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
APP = WEB / "app"
STAMP = re.compile(r"\?v=[0-9A-Za-z._-]+")


def content_hash() -> str:
    h = hashlib.sha256()
    files = sorted(APP.glob("*.js")) + sorted(APP.glob("*.css")) + sorted((WEB / "data").glob("*.json")) + [WEB / "index.html"]
    for p in files:
        h.update(p.name.encode())
        h.update(STAMP.sub("", p.read_text(encoding="utf-8")).encode())
    return h.hexdigest()[:10]


def stamp(text: str, v: str) -> str:
    # static and dynamic imports of sibling modules
    text = re.sub(r'((?:from|import)\s*\(?\s*")(\./[\w-]+\.js)(\?v=[0-9A-Za-z._-]+)?(")', rf"\g<1>\g<2>?v={v}\g<4>", text)
    # page-level assets
    text = re.sub(r'(app/(?:main\.js|hmd\.css))(\?v=[0-9A-Za-z._-]+)?', rf"\g<1>?v={v}", text)
    # data version constant in main.js
    text = re.sub(r'(const VERSION = ")[^"]*(";)', rf"\g<1>{v}\g<2>", text)
    return text


def main():
    v = content_hash()
    for p in list(APP.glob("*.js")) + [WEB / "index.html"]:
        old = p.read_text(encoding="utf-8")
        new = stamp(old, v)
        if new != old:
            p.write_text(new, encoding="utf-8", newline="\n")
    print("web version", v)
    return v


if __name__ == "__main__":
    main()
