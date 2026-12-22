"""Rebuild ../index.html from template.html, miss.js and data.json."""
from pathlib import Path
d = Path(__file__).parent
t = (d / 'template.html').read_text()
data = (d / 'data.json').read_text().replace('</', '<\\/')
out = t.replace('/*MISS*/', (d / 'miss.js').read_text()).replace('/*DATA*/', data)
(d.parent / 'index.html').write_text(out)
