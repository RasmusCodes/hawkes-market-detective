"""Stamp the web terminal's bundle and stylesheet URLs with a content hash (?v=<hash>).

web/index.html (and the project page, via scripts/sync_website.py) loads app/hmd.js and app/hmd.css with
?v=<stamp>. The bundle passes its own query string on to every data file it fetches, so one stamp covers the
code, the styles and the data: browsers cache aggressively, and without it a returning visitor could run new code
on old data (or the reverse). scripts/build_web.py runs this after every build; run it after any change under
web/data as well.

Idempotent: the content hash ignores every stamp already in the files, and scripts/web_stamp.json records which
stamp belongs to which content. Running the script on unchanged content leaves every file untouched, so a rebuild
never produces a site "update" that changes nothing.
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
STAMP_IN_FILES = re.compile(r"(?:\.js|\.css)\?v=([0-9A-Za-z._-]+)")
PAGE_ASSET = re.compile(r"(app/(?:hmd\.js|hmd\.css))(\?v=[0-9A-Za-z._-]+)?")


def _files(web: Path) -> list[Path]:
    """Everything the page loads from web/: the bundle and stylesheet, vendored React, the data, the page. Only
    these: a stray file elsewhere in web/app (say, a leftover from before the React port) does not change the stamp."""
    app = web / "app"
    return ([p for p in (app / "hmd.js", app / "hmd.css") if p.exists()] + sorted((web / "vendor").glob("*.js"))
            + sorted((web / "data").glob("*.json")) + [web / "index.html"])


def _normalized(text: str) -> str:
    return STAMP.sub("", text)


def content_hash(web: Path = WEB) -> str:
    """SHA-256 over the terminal's files with all stamps removed (full hex digest)."""
    h = hashlib.sha256()
    for p in _files(web):
        h.update(p.name.encode())
        h.update(_normalized(p.read_text(encoding="utf-8")).encode())
    return h.hexdigest()


def _stamped(web: Path) -> list[Path]:
    """Where stamps are checked: the page, and the bundle (which must have none: it passes the page's stamp on)."""
    return [p for p in (web / "app" / "hmd.js", web / "index.html") if p.exists()]


def stamps_in_files(web: Path = WEB) -> set[str]:
    found = set()
    for p in _stamped(web):
        found.update(STAMP_IN_FILES.findall(p.read_text(encoding="utf-8")))
    return found


def stamp(text: str, v: str) -> str:
    """Set the stamp of the page-level assets (app/hmd.js, app/hmd.css)."""
    return PAGE_ASSET.sub(rf"\g<1>?v={v}", text)


def main(web: Path = WEB, state: Path = STATE) -> str:
    full = content_hash(web)
    st = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    if st.get("content_sha256") == full and stamps_in_files(web) == {st.get("stamp")}:
        print("web version", st["stamp"], "(unchanged)")
        return st["stamp"]
    v = full[:10]
    page = web / "index.html"
    old = page.read_text(encoding="utf-8")
    new = stamp(old, v)
    if new != old:
        page.write_text(new, encoding="utf-8", newline="\n")
    state.write_text(json.dumps({"stamp": v, "content_sha256": full}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("web version", v)
    return v


if __name__ == "__main__":
    main()
