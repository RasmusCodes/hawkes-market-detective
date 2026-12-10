"""Stamp every module import, stylesheet and data URL of the web terminal with a content hash (?v=<hash>).

Browsers cache ES modules aggressively and relative imports do not inherit the page's query string, so without
this a returning visitor can run a mix of old and new modules. Run after any change under web/app or web/data.

Idempotent: the content hash ignores every stamp already in the files (the ?v= values and main.js's VERSION
constant), and scripts/web_stamp.json records which stamp belongs to which content. Running the script on
unchanged content leaves every file untouched, so a rebuild never produces a site "update" that changes nothing.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
STATE = ROOT / "scripts" / "web_stamp.json"
STAMP = re.compile(r"\?v=[0-9A-Za-z._-]+")
VERSION_CONST = re.compile(r'(const VERSION = ")[^"]*(";)')
STAMP_IN_FILES = re.compile(r'(?:\.js|\.css)\?v=([0-9A-Za-z._-]+)|const VERSION = "([^"]*)"')


def _files(web: Path) -> list[Path]:
    app = web / "app"
    return sorted(app.glob("*.js")) + sorted(app.glob("*.css")) + sorted((web / "data").glob("*.json")) + [web / "index.html"]


def _normalized(text: str) -> str:
    return VERSION_CONST.sub(r"\g<1>\g<2>", STAMP.sub("", text))


def content_hash(web: Path = WEB) -> str:
    """SHA-256 over the terminal's files with all stamps removed (full hex digest)."""
    h = hashlib.sha256()
    for p in _files(web):
        h.update(p.name.encode())
        h.update(_normalized(p.read_text(encoding="utf-8")).encode())
    return h.hexdigest()


def stamps_in_files(web: Path = WEB) -> set[str]:
    found = set()
    for p in list((web / "app").glob("*.js")) + [web / "index.html"]:
        for a, b in STAMP_IN_FILES.findall(p.read_text(encoding="utf-8")):
            found.add(a or b)
    return found


def stamp(text: str, v: str) -> str:
    # static and dynamic imports of sibling modules
    text = re.sub(r'((?:from|import)\s*\(?\s*")(\./[\w-]+\.js)(\?v=[0-9A-Za-z._-]+)?(")', rf"\g<1>\g<2>?v={v}\g<4>", text)
    # page-level assets
    text = re.sub(r'(app/(?:main\.js|hmd\.css))(\?v=[0-9A-Za-z._-]+)?', rf"\g<1>?v={v}", text)
    # data version constant in main.js
    text = VERSION_CONST.sub(rf"\g<1>{v}\g<2>", text)
    return text


def main(web: Path = WEB, state: Path = STATE) -> str:
    full = content_hash(web)
    st = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    if st.get("content_sha256") == full and stamps_in_files(web) == {st.get("stamp")}:
        print("web version", st["stamp"], "(unchanged)")
        return st["stamp"]
    v = full[:10]
    for p in list((web / "app").glob("*.js")) + [web / "index.html"]:
        old = p.read_text(encoding="utf-8")
        new = stamp(old, v)
        if new != old:
            p.write_text(new, encoding="utf-8", newline="\n")
    state.write_text(json.dumps({"stamp": v, "content_sha256": full}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("web version", v)
    return v


if __name__ == "__main__":
    main()
