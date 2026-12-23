"""Copy the terminal, project page and cover into the personal website sources.

    python scripts/sync_website.py ../website

web/ -> <site>/apps/hawkes-detective/ (the built terminal only: app/hmd.js and app/hmd.css, vendored React, data
and index.html; not the TypeScript sources, tests or build files), site/hawkes-detective.md -> <site>/content/projects/,
docs/figures/cover.png -> <site>/content/media/hawkes-detective/cover.png. The page's ?v= stamps are set to the
current web version so browsers fetch the new bundle and data. Build first: python scripts/build_web.py.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from stamp_web_version import main as stamp  # noqa: E402

SLUG = "hawkes-detective"
APP_FILES = {"hmd.js", "hmd.css"}          # what the page loads from web/app
SKIP = shutil.ignore_patterns("src", "tests", "test", "node_modules", ".vendor-cache", "package.json", "package-lock.json",
                              "tsconfig.json", "vendor.lock.json", "__pycache__", "*.py", "*.md")


def _ignore(folder: str, names: list[str]) -> set[str]:
    skip = set(SKIP(folder, names))
    if Path(folder).resolve() == (ROOT / "web" / "app").resolve():
        skip |= {n for n in names if n not in APP_FILES}
    return skip


def main():
    site = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else (ROOT.parent / "website").resolve()
    v = stamp()
    app = site / "apps" / SLUG
    if app.exists():
        shutil.rmtree(app)
    shutil.copytree(ROOT / "web", app, ignore=_ignore)
    page = (ROOT / "site" / f"{SLUG}.md").read_text(encoding="utf-8")
    page = re.sub(r"(/apps/hawkes-detective/app/(?:hmd\.css|hmd\.js))\?v=[0-9A-Za-z._-]+", rf"\g<1>?v={v}", page)
    (ROOT / "site" / f"{SLUG}.md").write_text(page, encoding="utf-8", newline="\n")
    (site / "content" / "projects" / f"{SLUG}.md").write_text(page, encoding="utf-8", newline="\n")
    media = site / "content" / "media" / SLUG
    media.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "docs" / "figures" / "cover.png", media / "cover.png")
    n = sum(1 for p in app.rglob("*") if p.is_file())
    print(f"synced version {v}: {n} app files, page, cover -> {site}")


if __name__ == "__main__":
    main()
