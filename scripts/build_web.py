"""Build the research terminal (React + TypeScript) without Node.

The official TypeScript compiler (npm ``typescript``) runs inside embedded V8 (the ``mini-racer`` Python package):

1. vendor packages are fetched from the npm registry once, their sha512 checked against the registry's integrity
   field and recorded in web/vendor.lock.json (a later build refuses a different tarball);
2. every file under web/src is type-checked with ``strict`` against the real React type definitions, with the
   compiler options of web/tsconfig.json (read by the compiler's own parser, so ``npm run typecheck`` uses the same);
3. each file is transpiled to CommonJS and a small loader bundles them into one ES module, web/app/hmd.js; React and
   ReactDOM are loaded as their official UMD builds from web/vendor/ unless the page already has React 18. Plotly and
   KaTeX stay on their CDN and load when a chart or formula is first drawn;
4. ``--test`` runs web/tests/*.test.ts in V8: the TypeScript engine against values computed by the Python engine
   (web/data/golden.json, written by scripts/export_web.py).

Outputs (committed, so that web/ runs as static files without a build, for ``hawkes-detective serve`` and the
website; ``--verify`` checks that they match the sources):

    web/app/hmd.js  web/app/hmd.css  web/vendor/react.production.min.js  web/vendor/react-dom.production.min.js

The page contract: a ``<div id="hmd-app">`` plus app/hmd.css and ``<script type="module" src="app/hmd.js?v=...">``;
the entry's query string (the content stamp of scripts/stamp_web_version.py) is reused for the data files. A build
that writes the outputs then runs the stamp script, so web/index.html loads the new bundle. With Node installed the
same sources type-check the conventional way: ``cd web && npm install && npm run typecheck``.

    python scripts/build_web.py              type-check, build, write the outputs and restamp
    python scripts/build_web.py --check      type-check only (writes nothing)
    python scripts/build_web.py --test       also run web/tests in V8
    python scripts/build_web.py --verify     build in memory and fail if a committed output differs (writes nothing)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
SRC = WEB / "src"
CACHE = WEB / ".vendor-cache"
LOCK = WEB / "vendor.lock.json"
CONFIG = WEB / "tsconfig.json"
GOLDEN = WEB / "data" / "golden.json"
VENDOR = {
    "typescript": "5.6.3",
    "react": "18.3.1",
    "react-dom": "18.3.1",
    "@types/react": "18.3.12",
    "@types/react-dom": "18.3.1",
    "@types/prop-types": "15.7.13",
    "csstype": "3.1.3",
}
UMD = {"react": "umd/react.production.min.js", "react-dom": "umd/react-dom.production.min.js"}
BUNDLE = WEB / "app" / "hmd.js"
CSS_SRC, CSS_OUT = SRC / "hmd.css", WEB / "app" / "hmd.css"


def fetch(name: str, version: str) -> Path:
    """Unpacked npm tarball, verified against the registry's sha512 and the lock file."""
    dest = CACHE / f"{name.replace('/', '__')}@{version}"
    if dest.exists():
        return dest
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    meta = json.load(urllib.request.urlopen(f"https://registry.npmjs.org/{name.replace('/', '%2F')}/{version}",
                                            timeout=60))
    integrity = meta["dist"]["integrity"]
    key = f"{name}@{version}"
    if key in lock and lock[key] != integrity:
        raise SystemExit(f"integrity of {key} changed: lock {lock[key]} registry {integrity}")
    data = urllib.request.urlopen(meta["dist"]["tarball"], timeout=180).read()
    algo, b64 = integrity.split("-", 1)
    if algo != "sha512" or base64.b64encode(hashlib.sha512(data).digest()).decode() != b64:
        raise SystemExit(f"sha512 mismatch for {key}")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        for m in tf.getmembers():
            if not m.isfile():
                continue
            rel = m.name.split("/", 1)[1] if "/" in m.name else m.name
            if ".." in rel or rel.startswith("/"):
                continue
            out = dest / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(tf.extractfile(m).read())
    lock[key] = integrity
    LOCK.write_text(json.dumps(dict(sorted(lock.items())), indent=1) + "\n", encoding="utf-8", newline="\n")
    return dest


def collect(dirs: list[Path]) -> dict[str, str]:
    """TypeScript sources by absolute in-memory path (/web/src/...), LF line endings."""
    out = {}
    for d in dirs:
        # sort by the POSIX path string: Path ordering ignores case on Windows only, which would change the bundle
        for p in sorted(d.rglob("*"), key=lambda q: q.relative_to(ROOT).as_posix()):
            if p.suffix in (".ts", ".tsx") and p.is_file():
                out["/" + p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8").replace("\r\n", "\n")
    return out


class TS:
    """The TypeScript compiler in V8, with an in-memory file system."""

    def __init__(self):
        from py_mini_racer import MiniRacer
        ts_dir = fetch("typescript", VENDOR["typescript"])
        self.ctx = MiniRacer()
        self.done: dict[tuple[str, str], str] = {}     # transpiled modules, by (path, source)
        self.ctx.eval("var module = undefined, exports = undefined, require = undefined;")
        self.ctx.eval((ts_dir / "lib" / "typescript.js").read_text(encoding="utf-8"))
        self.ctx.eval("var __files = {}, __opts = null;")
        for p in (ts_dir / "lib").glob("lib.*.d.ts"):
            self.put("/lib/" + p.name, p.read_text(encoding="utf-8"))
        for name in ("@types/react", "@types/react-dom", "@types/prop-types", "csstype"):
            d = fetch(name, VENDOR[name])
            for f in d.rglob("*"):
                if f.suffix == ".ts" or f.name == "package.json":
                    self.put(f"/node_modules/{name}/" + f.relative_to(d).as_posix(), f.read_text(encoding="utf-8"))
        self.load_config(CONFIG)

    def close(self):
        self.ctx.close()          # without this the embedded V8 keeps Python from exiting

    def put(self, path: str, text: str):
        self.ctx.call("(function(k, v){ __files[k] = v; return 0; })", path, text)

    def load_config(self, path: Path) -> None:
        """compilerOptions of web/tsconfig.json, parsed by the compiler itself (one source for both type checks)."""
        js = r"""
(function(name, text){
  var r = ts.parseConfigFileTextToJson(name, text), errs = r.error ? [r.error] : [];
  if (!errs.length) {
    var c = ts.convertCompilerOptionsFromJson(r.config.compilerOptions || {}, '/web', name);
    errs = c.errors; __opts = c.options;
  }
  return JSON.stringify(errs.map(function(d){ return ts.flattenDiagnosticMessageText(d.messageText, '\n'); }));
})
"""
        bad = json.loads(self.ctx.call(js, path.name, path.read_text(encoding="utf-8")))
        if bad:
            raise SystemExit(f"{path.relative_to(ROOT).as_posix()}: {'; '.join(bad)}")

    def typecheck(self, roots: list[str]) -> list[str]:
        js = r"""
(function(roots){
  var opts = Object.assign({}, __opts, {noEmit: true});
  function dirs(p) { var out = {}; var pre = p.replace(/\/?$/, '/'); for (var k in __files) { if (k.indexOf(pre) === 0) { var rest = k.slice(pre.length); var i = rest.indexOf('/'); if (i > 0) out[rest.slice(0, i)] = 1; } } return Object.keys(out); }
  var host = {
    getSourceFile: function(fn, lv){ var t = __files[fn]; return t === undefined ? undefined : ts.createSourceFile(fn, t, lv, true); },
    getDefaultLibFileName: function(){ return '/lib/lib.d.ts'; }, getDefaultLibLocation: function(){ return '/lib'; },
    writeFile: function(){}, getCurrentDirectory: function(){ return '/'; }, getDirectories: dirs,
    fileExists: function(fn){ return __files[fn] !== undefined; }, readFile: function(fn){ return __files[fn]; },
    directoryExists: function(d){ var pre = d.replace(/\/?$/, '/'); for (var k in __files) if (k.indexOf(pre) === 0) return true; return false; },
    realpath: function(p){ return p; }, getCanonicalFileName: function(f){ return f; },
    useCaseSensitiveFileNames: function(){ return true; }, getNewLine: function(){ return '\n'; }
  };
  var prog = ts.createProgram(roots, opts, host);
  var diags = ts.getPreEmitDiagnostics(prog);
  return JSON.stringify(diags.map(function(d){
    var where = '';
    if (d.file) { var lc = d.file.getLineAndCharacterOfPosition(d.start || 0); where = d.file.fileName + ':' + (lc.line + 1) + ':' + (lc.character + 1) + ' '; }
    return where + ts.flattenDiagnosticMessageText(d.messageText, '\n');
  }));
})
"""
        return json.loads(self.ctx.call(js, roots))

    def transpile(self, path: str, text: str) -> str:
        if (path, text) not in self.done:
            js = """(function(src, fn){ return ts.transpileModule(src, {fileName: fn, compilerOptions: {target: ts.ScriptTarget.ES2020,
                     module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React, esModuleInterop: true}}).outputText; })"""
            self.done[(path, text)] = self.ctx.call(js, text, path)
        return self.done[(path, text)]


LOADER = r"""(function(){
var M = %(modules)s;
var X = {"react": function(){ return window.React; }, "react-dom": function(){ return window.ReactDOM; },
         "react-dom/client": function(){ return window.ReactDOM; }};
var C = {};
function res(from, req) {
  if (X[req]) return req;
  var base = from.split('/'); base.pop();
  req.split('/').forEach(function(s){ if (s === '..') base.pop(); else if (s !== '.') base.push(s); });
  var id = base.join('/');
  if (M[id]) return id;
  if (M[id + '/index']) return id + '/index';
  throw new Error('module not found: ' + req + ' from ' + from);
}
function load(id) {
  if (X[id]) return X[id]();
  if (C[id]) return C[id].exports;
  var m = {exports: {}}; C[id] = m;
  M[id](function(r){ return load(res(id, r)); }, m, m.exports);
  return m.exports;
}
%(entry)s
})();
"""

# React and ReactDOM come from ../vendor/ next to app/ unless the host page already has React 18.
BOOT = r"""
function need(present, file) {
  if (present) return Promise.resolve();
  return new Promise(function(ok, fail) {
    var s = document.createElement("script");
    s.src = new URL("../vendor/" + file + "?v=__REACT__", __HMD_URL).href;
    s.onload = function(){ ok(); };
    s.onerror = function(){ fail(new Error("could not load " + file)); };
    document.head.appendChild(s);
  });
}
var has18 = function(o){ return !!(o && /^18\./.test(String(o.version || ""))); };
need(has18(window.React), "react.production.min.js")
  .then(function(){ return need(has18(window.ReactDOM), "react-dom.production.min.js"); })
  .then(function(){ load("src/main"); }, function(e){
    var host = document.getElementById("hmd-app");
    if (host) { host.textContent = "Could not load the terminal (" + e.message + ")."; }
  });
"""

HEADER = ("// Hawkes Market Detective, research terminal: built from web/src (React + TypeScript) by\n"
          "// scripts/build_web.py. Do not edit; edit the sources and rebuild.\n")


def bundle(ts: TS, sources: dict[str, str], entry: str) -> str:
    mods = []
    for path, text in sources.items():
        if path.endswith(".d.ts"):
            continue
        mid = re.sub(r"\.(tsx?)$", "", path.lstrip("/"))
        mid = mid[len("web/"):] if mid.startswith("web/") else mid
        code = ts.transpile(path, text).rstrip("\n")
        mods.append(f"{json.dumps(mid)}: function(require, module, exports){{\n{code}\n}}")
    return LOADER % {"modules": "{\n" + ",\n".join(mods) + "\n}", "entry": entry}


def outputs(ts: TS, srcs: dict[str, str]) -> dict[Path, bytes]:
    """Everything the build writes, path -> bytes (LF line endings)."""
    app = HEADER + "const __HMD_URL = import.meta.url;\n" + bundle(ts, srcs, BOOT).replace("__REACT__", VENDOR["react"])
    files = {BUNDLE: app, CSS_OUT: CSS_SRC.read_text(encoding="utf-8")}
    out = {p: t.replace("\r\n", "\n").encode("utf-8") for p, t in files.items()}
    for name, rel in UMD.items():
        out[WEB / "vendor" / Path(rel).name] = (fetch(name, VENDOR[name]) / rel).read_bytes()
    return out


def check(ts: TS, srcs: dict[str, str]) -> None:
    t0 = time.time()
    bad = ts.typecheck(list(srcs))
    if bad:
        print("\n".join(bad[:80]))
        raise SystemExit(f"type check failed: {len(bad)} problem(s)")
    print(f"type check passed ({len(srcs)} files, {time.time() - t0:.1f}s)")


def run_tests(ts: TS, srcs: dict[str, str]) -> None:
    """web/tests/*.test.ts in a fresh V8 (no DOM), with __GOLDEN = web/data/golden.json."""
    from py_mini_racer import MiniRacer
    tests = collect([WEB / "tests"])
    for k, v in tests.items():
        ts.put(k, v)
    bad = ts.typecheck(list(srcs) + list(tests))
    if bad:
        print("\n".join(bad[:40]))
        raise SystemExit("test type check failed")
    golden = GOLDEN.read_text(encoding="utf-8")
    ids = [re.sub(r"\.(tsx?)$", "", k.lstrip("/"))[len("web/"):] for k in tests if k.endswith(".test.ts")]
    # modules run only when required, so the bundle may hold the DOM code too: the tests load the engine alone
    code = bundle(ts, {**srcs, **tests}, "\n".join(f"load({json.dumps(i)});" for i in ids))
    ctx = MiniRacer()
    try:
        ctx.eval("var window = {}; var __RESULTS = []; var __GOLDEN = " + golden + ";")
        ctx.eval(code)
        res = json.loads(ctx.eval("JSON.stringify(__RESULTS)"))
    finally:
        ctx.close()
    failed = [r for r in res if not r["ok"]]
    for r in res:
        print(("PASS " if r["ok"] else "FAIL ") + r["name"] + ("" if r["ok"] else "  " + r.get("detail", "")))
    print(f"{len(res) - len(failed)}/{len(res)} checks passed")
    if failed or not res:
        raise SystemExit(1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="type-check only, write nothing")
    ap.add_argument("--test", action="store_true", help="also run web/tests in V8")
    ap.add_argument("--verify", action="store_true", help="fail if a committed output differs from a fresh build")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):   # check names may contain non-ASCII; Windows consoles default to cp1252
        sys.stdout.reconfigure(errors="replace")
    t0 = time.time()
    ts = TS()
    try:
        srcs = collect([SRC])
        for k, v in srcs.items():
            ts.put(k, v)
        check(ts, srcs)
        if a.test:
            run_tests(ts, srcs)
        if a.check:
            return 0
        files = outputs(ts, srcs)
    finally:
        ts.close()
    if a.verify:
        stale = [p for p, b in files.items() if not p.exists() or p.read_bytes() != b]
        for p in stale:
            print(f"differs from a fresh build: {p.relative_to(ROOT).as_posix()}")
        if stale:
            raise SystemExit("rebuild with: python scripts/build_web.py")
        print(f"committed outputs match the sources ({len(files)} files)")
        return 0
    for p, b in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists() or p.read_bytes() != b:
            p.write_bytes(b)
    print(f"built web/app and web/vendor in {time.time() - t0:.1f}s (hmd.js {len(files[BUNDLE]) / 1024:.0f} KB)")
    sys.path.insert(0, str(ROOT / "scripts"))
    from stamp_web_version import main as stamp
    stamp()
    return 0


if __name__ == "__main__":
    sys.exit(main())
