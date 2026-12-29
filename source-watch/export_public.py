"""Refresh the public reader snapshot; deploy separately with lab-publish."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import re
import shutil
import tempfile

import newsroom as n
import cms

PUBLIC = n.ROOT.parent / "newsroom-public"
# Keep the explicitly labeled practice feature already on the public site.
EXISTING_PRACTICE = "3e190ac360ff40c2912be15c7da4d65a01178589a15f17a091503c3c5e280da2"
PWA_FILES = ("install.html", "manifest.json", "assets/install-qr.png",
             "assets/icon-180.png", "assets/icon-192.png", "assets/icon-512.png")
PWA_HEAD = ('<link rel="manifest" href="/manifest.json">'
            '<link rel="apple-touch-icon" sizes="180x180" href="/assets/icon-180.png">'
            '<meta name="theme-color" content="#151515">')
INSTALL = '<a href="/install.html">앱 설치 안내 ↗</a>'


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = set()

    def handle_starttag(self, tag, attrs):
        self.targets.update(value for key, value in attrs
                            if key in {"href", "src"} and value)


def export():
    allowed = lambda key, item: not item.get("practice") or key == EXISTING_PRACTICE
    articles = [(k, a) for k, a in n.reader_articles() if allowed(k, a)]
    features = [(k, a) for k, a in n.reader_features() if allowed(k, a)]
    pages = {
        "/": ("index.html", n.home(articles, n.reader_briefings())),
        "/features": ("features.html", n.features_page(features)),
        **{f"/section/{s}": (f"section/{s}.html", n.reader_category(s, articles)) for s in n.CATEGORIES},
        **{f"/article/{k}": (f"articles/{k}{'-news' if k == EXISTING_PRACTICE else ''}.html", n.draft_page(k, reader=True)) for k, _ in articles},
        **{f"/plan/{k}": (f"{'articles' if k == EXISTING_PRACTICE else 'features'}/{k}.html", n.plan_page(k)) for k, _ in features},
    }
    assets = {"/assets/" + name: n.ROOT / "assets" / name
              for name in ("reader.css", "Hankc.woff2", "yeouido.jpg")}
    charts = {f"/plan-image/{k}": f"assets/{k}.svg" for k, item in features if item.get("image")}
    photos = {}
    for key, item in articles:
        if item.get("photo") and (photo := cms.photo(key)):
            mime, data = photo
            ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[mime]
            photos[key] = (f"assets/cms-{key}.{ext}", data)
    routes = {path: "/" + value[0] for path, value in pages.items()} | {
        route: "/" + filename for route, filename in charts.items()
    }
    routes.update({f"/article-photo/{key}": "/" + filename for key, (filename, _) in photos.items()})
    with tempfile.TemporaryDirectory(prefix="nyangsroom-export-") as tmp:
        stage = Path(tmp)

        def copy(source, name):
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)

        for name in PWA_FILES:
            copy(PUBLIC / name, name)
        for route, source in assets.items():
            copy(source, route.lstrip("/"))
        for filename, data in photos.values():
            (stage / filename).write_bytes(data)
        for route, filename in charts.items():
            copy(n.PLANS / route.rsplit("/", 1)[1] / "chart.svg", filename)
        for route, (name, html) in pages.items():
            html = re.sub(r'<a href="/coverage">.*?</a>', '', html)
            html = re.sub(r'<h2>더 확인할 취재 질문</h2><ol>.*?</ol>', '', html, flags=re.S)
            if route == "/":
                html = html.replace(INSTALL, "").replace("</footer>", INSTALL + "</footer>")
            html = re.sub(r'(href|src)="(/[^"]*)"',
                          lambda m: f'{m[1]}="{routes.get(m[2], m[2])}"', html)
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(html.replace("</head>", PWA_HEAD + "</head>", 1))
        for path in stage.rglob("*.html"):
            parser = Links()
            parser.feed(path.read_text())
            for target in parser.targets:
                u = urlsplit(target)
                if not u.scheme and not u.netloc and u.path:
                    dest = stage / u.path.lstrip("/") if u.path.startswith("/") else path.parent / u.path
                    assert (dest / "index.html" if dest.is_dir() else dest).is_file(), (path.name, target)
        shutil.copytree(stage, PUBLIC, dirs_exist_ok=True)
    print(f"공개용 HTML 갱신: 기사 {len(articles)}건, 기획기사 {len(features)}건")


if __name__ == "__main__":
    export()
