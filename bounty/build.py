"""Build bounty/dist/_worker.js: the page and the shared rules inlined into worker.js.

Usage: python3 bounty/build.py
Deploy by uploading a zip of bounty/dist (just _worker.js) to the "bounty" Pages project.
"""
import json, pathlib, re

here = pathlib.Path(__file__).parent
html = (here / "index.html").read_text()
m = re.search(r"<script>\s*(/\* Bounty core:.*?)</script>", html, re.S)
assert m, "could not find the Bounty core script in index.html"
core = m.group(1)

worker = (here / "worker.js").read_text()
assert worker.count("/*__CORE__*/") == 1 and worker.count("/*__HTML__*/ ''") == 1
worker = worker.replace("/*__CORE__*/", core, 1).replace("/*__HTML__*/ ''", json.dumps(html), 1)

out = here / "dist"
out.mkdir(exist_ok=True)
(out / "_worker.js").write_text(worker)
print(f"wrote {out / '_worker.js'} ({len(worker) // 1024} KB)")
