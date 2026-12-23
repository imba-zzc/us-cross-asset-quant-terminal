import json
from pathlib import Path

VALUES = {"theme": ("dark", "light"), "language": ("en", "zh")}


def validate(values):
    if not isinstance(values, dict) or any(v not in VALUES.get(k, ()) for k, v in values.items()):
        raise ValueError("Invalid desktop preferences")
    return values


class Preferences:
    def __init__(self, root: Path):
        self.file = root / "config" / "desktop.local.json"
        self.values = validate(json.loads(self.file.read_text(encoding="utf-8"))) if self.file.exists() else {}

    def update(self, change):
        from app.local_files import replace_json

        values = self.values | validate(change)
        if self.values != values:
            replace_json(self.file, values)
            self.values = values

    def script(self, origin):
        # Installed before page scripts. Only explicit preferences or valid existing browser values migrate.
        return """
        (() => {
          if (location.origin !== %s) return;
          const prefs = %s;
          // WKWebView may suppress window.open before the navigation delegate sees it.
          const open = window.open.bind(window);
          window.open = (url, ...other) => {
            const target = new URL(url, location.href);
            if (target.origin === location.origin && target.pathname === '/api/reports/tearsheet') {
              location.assign(target.href);
              return null;
            }
            return open(url, ...other);
          };
          const send = values => window.webkit.messageHandlers.uqt.postMessage(JSON.stringify(values));
          window.addEventListener('uqt-preference', e => send(e.detail));
          document.addEventListener('DOMContentLoaded', () => {
            document.documentElement.dataset.uqt = 'macos';
          }, {once:true});
          window.addEventListener('error', () => window.uqtError = true);
          for (const [key, valid] of Object.entries({theme:['dark','light'], language:['zh','en']})) {
            const name = 'options-dashboard-' + key;
            if (prefs[key]) localStorage.setItem(name, prefs[key]);
            else if (valid.includes(localStorage.getItem(name))) send({[key]:localStorage.getItem(name)});
          }
        })()
        """ % (json.dumps(origin), json.dumps(self.values))
