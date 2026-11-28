"""Assemble www/index.html from the template and the curated core passages."""
import pathlib
root = pathlib.Path(__file__).resolve().parent.parent
t = (root / 'tools/app_template.html').read_text(encoding='utf-8')
core = (root / 'tools/core.js').read_text(encoding='utf-8').strip()
assert t.count('/*CORE*/') == 1
t = t.replace('/*CORE*/', core)
t = t.replace('/*BG*/', (root / 'tools/backgrounds.js').read_text(encoding='utf-8'))
t = t.replace('/*SH*/', (root / 'tools/shader.js').read_text(encoding='utf-8'))
(root / 'www/index.html').write_text(t, encoding='utf-8')
print('www/index.html written')
