"""Build an isolated app preview. Never overwrite index.html or the production JSON."""
import json
from pathlib import Path


def build(root=Path(__file__).resolve().parent):
    html = (root/'index.html').read_text()
    report = json.loads((root/'ml_preview.json').read_text())
    anchor = '<section class="card" id="forecast-panel"'
    if html.count(anchor)!=1 or html.count('  drawForecast(model);')!=1:
        raise ValueError('App layout changed')
    code = (root/'ml_panel.js').read_text()
    code += '\nconst shadowReport = '+json.dumps(report,ensure_ascii=True).replace('<','\\u003c')+';\n'
    html = html.replace(anchor,'<section class="card" id="ml-panel" aria-live="polite"></section>\n'+anchor)
    html = html.replace('function drawForecast(model) {',code+'function drawForecast(model) {')
    html = html.replace('  drawForecast(model);',"""  drawForecast(model);
  document.getElementById('ml-panel').innerHTML=shadowHTML(model,shadowReport,todayJST());""")
    (root/'ml_app.html').write_text(html)


if __name__=='__main__':
    build()
