"""실습실 뉴스룸: 공개 자료 수집, 정시 확인, 읽기 전용 미리보기."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import cms
import studio
import os
import re
import secrets
import tempfile
from urllib.parse import parse_qs
from pathlib import Path
from threading import Lock, Thread

from article_worker import watch as watch_articles
from planning_worker import PLANS, enqueue, status as plan_status, watch as watch_plans
from reader_site import CATEGORIES, categories_for, category_page, chrome, features_page, footer, home, nav
from collectors import KST, REB, SOURCES, collect

ROOT = Path(__file__).resolve().parent
RECORD_LOCK = Lock()
FORM_TOKEN = secrets.token_urlsafe(32)
GROUPS = {
    "보도자료·공시": ("국토교통부", "서울시", "한국부동산원 보도자료"),
    "통계·취재자료": ("한국부동산원 공표보고서", "KB부동산", "트렌드부동산114",
                  "정비사업정보몽땅", "토지이음"),
}


def read(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def next_check(now):
    following = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if following.hour < 9:
        return following.replace(hour=9)
    if following.hour > 21:
        return (following + timedelta(days=1)).replace(hour=9)
    return following


def history(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def record(root, results, now):
    path = root / "state.json"
    log = root / "new-items.jsonl"
    state = read(path, {"sources": {}})
    previous = state["sources"]
    known = {(row["url"], row.get("published") if row["source"].startswith("한국부동산원") else None)
             for row in history(log)}
    added = []
    groups = {name: group for group, names in GROUPS.items() for name in names}
    for name, result in results.items():
        entry = previous.setdefault(name, {})
        if isinstance(result, Exception):
            entry["error"] = str(result) or type(result).__name__
            continue
        old = entry.get("seen", {})
        if "items" in entry:
            for url, item in result.items():
                versioned = SOURCES[name].startswith(REB)
                key = (url, item["published"] if versioned else None)
                if key not in known and (url not in old or (versioned and item["published"] > old[url])):
                    added.append({"source": name, "group": groups[name], **item,
                                  "collected_at": now.isoformat()})
                    known.add(key)
        entry.update(items=list(result.values()), seen={
            **old, **{url: max(old.get(url, ""), item["published"]) for url, item in result.items()}
        }, error=None, last_success=now.isoformat())
    with log.open("a", encoding="utf-8") as stream:
        for item in added:
            stream.write(json.dumps(item, ensure_ascii=False) + "\n")
        stream.flush()
        if added:
            os.fsync(stream.fileno())
    state["last_check"] = now.isoformat()
    save(path, state)
    return len(added)


def check():
    previous = read(ROOT / "state.json", {"sources": {}})["sources"]
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        jobs = {
            name: pool.submit(collect, name, url,
                              {item["url"]: item for item in previous.get(name, {}).get("items", [])})
            for name, url in SOURCES.items()
        }
        results = {}
        for name, job in jobs.items():
            try:
                results[name] = job.result()
            except Exception as exc:
                results[name] = exc
                print(f"{name}: 확인 실패 ({exc})", flush=True)
    now = datetime.now(KST)
    with RECORD_LOCK:
        count = record(ROOT, results, now)
    print(f"{now:%Y-%m-%d %H:%M:%S} KST 확인: 새 자료 {count}건", flush=True)


def schedule():
    import time

    target = next_check(datetime.now(KST))
    while True:
        try:
            check()
        except Exception as exc:
            print(f"수집 기록 오류: {exc}", flush=True)
        now = datetime.now(KST)
        if target <= now:
            target = next_check(now)
        while (remaining := (target - datetime.now(KST)).total_seconds()) > 0:
            time.sleep(min(remaining, 30))
        target = next_check(datetime.now(KST))


def stamp(value):
    if not value:
        return "기록 없음"
    return datetime.fromisoformat(value).astimezone(KST).strftime("%Y-%m-%d %H:%M KST")


def article(item):
    return (f'<li><a href="{escape(item["url"], quote=True)}">{escape(item["title"])}</a>'
            f'<br><small>{escape(item["published"])}'
            f'{" · 시각 미공개" if len(item["published"]) == 10 else " KST"}</small></li>')


def render():
    with RECORD_LOCK:
        state = read(ROOT / "state.json", {"sources": {}})
        rows = history(ROOT / "new-items.jsonl")
    test = read(ROOT / "test-result.json", {})
    page = ['''<!doctype html><html lang="ko"><meta charset="utf-8">
<link rel="stylesheet" href="/assets/reader.css"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="60">
<title>Nyangsroom 취재 뉴스룸</title><style>
body{margin:0;background:#f3f4ef;color:#192c26;font:16px/1.65 system-ui,sans-serif}
main{max-width:900px;margin:auto;padding:2rem 1rem}header,section{background:white;border:1px solid #d9ded5;padding:1.1rem 1.4rem;margin-bottom:1rem;border-radius:12px}
h1,h2{margin:.15em 0 .55em}h3{margin:0}.source{border-top:1px solid #e2e8e0;padding:.8rem 0}
a{color:#065e4d}form.plan{display:inline-block;margin:.2rem .45rem}button{font:inherit;padding:.22rem .55rem;color:#064d3c;background:#e8f4ed;border:1px solid #6b8c7d;border-radius:5px;cursor:pointer}small{color:#465d54}.error{color:#982b23}li{margin:.35rem 0}summary{cursor:pointer}
</style><body class="reader">''' + nav("/coverage") + '''<main id="main"><header><small>Nyangsroom · 취재 데스크</small><h1>취재 뉴스룸</h1>''',
            f'<div>다음 확인: <strong>{stamp(next_check(datetime.now(KST)).isoformat())}</strong></div>',
            f'<div>최근 확인: {stamp(state.get("last_check"))}</div>',
            '<small>서버가 켜져 있는 동안 매일 09:00~21:00 정각에 확인합니다.</small></header>']
    page.append('<section id="drafts"><h2>기사 초안</h2><ul id="draft-list">' + draft_links() + '</ul></section>')
    page.append('<section id="planning"><h2>기획기사</h2><ul id="planning-list">' + planning_links() + '</ul></section>')
    page.append('<section id="reporting"><h2>취재 기록</h2><ul id="reporting-list">' + reporting_links() + '</ul></section>')
    page.append("""<p id="plan-feedback" role="status"></p><script>
document.addEventListener('submit', async event => {
  const form = event.target;
  if (!form.matches('form.plan')) return;
  event.preventDefault();
  const button = form.querySelector('button');
  const feedback = document.getElementById('plan-feedback');
  button.disabled = true;
  feedback.textContent = '취재 요청을 보내는 중입니다.';
  try {
    const response = await fetch(form.action, {
      method: 'POST',
      mode: 'same-origin',
      headers: {'Accept': 'application/json'},
      body: new URLSearchParams(new FormData(form))
    });
    if (!response.ok) {
      const detail = (await response.text()).trim();
      throw new Error(detail === 'Origin rejected'
        ? '실습실 미리보기가 요청 출처를 거부했습니다. 미리보기에서 취재 결과를 다시 열어 주세요.'
        : '취재 요청을 접수하지 못했습니다 (' + response.status + '). 화면을 새로고침하고 다시 시도해 주세요.');
    }
    const result = await response.json();
    if (!result.queued) throw new Error('취재 요청의 접수 여부를 확인할 수 없습니다.');
    feedback.textContent = '취재 요청을 접수했습니다.';
    const status = document.createElement('strong');
    status.textContent = '취재 중';
    form.replaceWith(status);
  } catch (error) {
    feedback.textContent = error.message;
    button.disabled = false;
  }
});
setInterval(async () => {
  try {
    await Promise.all([['draft-list','/draft-list'], ['planning-list','/planning-list'],
                       ['reporting-list','/reporting-list']].map(async ([id, path]) => {
      const node = document.getElementById(id);
      if (node.contains(document.activeElement)) return;
      const r = await fetch(path, {cache: 'no-store'});
      if (r.ok) {
        const html = await r.text();
        if (node.dataset.last !== html) { node.innerHTML = html; node.dataset.last = html; }
      }
    }));
  } catch {}
}, 3000);
</script>""")
    for group, names in GROUPS.items():
        page.append(f'<section><h2>{escape(group)}</h2>')
        for name in names:
            source = state["sources"].get(name, {})
            fresh = [item for item in reversed(rows) if item["source"] == name]
            page.append(f'<div class="source"><h3>{escape(name)}</h3>')
            if source.get("error"):
                page.append(f'<p class="error">확인 실패: {escape(source["error"])}</p>')
            elif not source:
                page.append('<p>첫 확인 대기 중</p>')
            page.append(f'<small>마지막 성공: {stamp(source.get("last_success"))} · 새 자료 누적 {len(fresh)}건</small>')
            if fresh:
                page.append('<ul>' + ''.join(map(article, fresh[:10])) + '</ul>')
            if source.get("items"):
                page.append('<details><summary>마지막으로 읽은 목록</summary><ul>'
                            + ''.join(map(article, source["items"])) + '</ul></details>')
            page.append('</div>')
        page.append('</section>')
    if test:
        page.append(f'<section><h2>중복 기록 시험</h2><p>{escape(test["message"])}</p></section>')
    return ''.join(page) + '</main>' + footer() + '</body></html>'


def draft_links():
    drafts = [(p.stem, read(p, {})) for p in (ROOT / "article-drafts").glob("*.json")
              if re.fullmatch(r"[0-9a-f]{64}", p.stem)]
    drafts.sort(key=lambda row: row[1].get("created_at", ""), reverse=True)
    return "".join(
        f'<li><a href="/draft/{key}">{escape(item["title"])}</a>'
        f'{" <small>· 연습용</small>" if item.get("practice") else ""}{plan_control(key)}</li>' 
        for key, item in drafts
    ) or "<li>아직 저장된 기사 초안이 없습니다.</li>"


def plan_control(key):
    plan = plan_status(key)
    if plan.get("state") == "done":
        return f' · <a href="/plan/{key}">기획기사 읽기</a>'
    if plan.get("state") in {"running", "queued"}:
        return ' · <strong>취재 중</strong>'
    message = ' · 취재 실패' if plan.get("state") == "error" else ""
    return (f'{message}<form class="plan" method="post" action="/plan/{key}">'
            f'<input type="hidden" name="token" value="{FORM_TOKEN}">'
            '<button type="submit">이 기사 심층기획</button></form>')


def plan_records():
    return sorted(((p.name, plan_status(p.name)) for p in PLANS.glob("*")
                   if re.fullmatch(r"[0-9a-f]{64}", p.name)),
                  key=lambda row: row[1].get("updated", ""), reverse=True)


def planning_links():
    return "".join(f'<li><a href="/plan/{key}">{escape(item["title"])}</a></li>'
                   for key, item in plan_records() if item.get("state") == "done"
                   ) or "<li>아직 작성된 기획기사가 없습니다.</li>"


def reporting_links():
    labels = {"queued": "취재 중 · 대기", "running": "취재 중", "error": "취재 실패", "done": "완료"}
    return "".join(
        f'<li><a href="/draft/{key}">{escape(item.get("title", ""))}</a>'
        f' · <strong>{labels[item["state"]]}</strong>'
        + (f' · <a href="/plan/{key}">기획기사 읽기</a>' if item["state"] == "done" else "")
        + (f' · {escape(item.get("message", ""))}' if item["state"] == "error" else "")
        + '</li>' for key, item in plan_records() if item.get("state") in labels
    ) or "<li>접수된 심층취재가 없습니다.</li>"


def plan_page(key):
    data = read(PLANS / key / "article.json", None)
    if not data:
        return None
    title = escape(data["title"])
    sources = {item["url"]: item for item in data["sources"]}
    related = (f'<a href="/article/{key}">관련 기사 읽기 →</a>'
               if (ROOT / "article-drafts" / (key + ".json")).is_file() else "")
    html = [chrome(data["title"], "/features"),
            f'<main id="main" class="article-reader"><div class="article-trail"><a href="/features">← 기획기사 목록</a>'
            f'{related}</div>',
            f'<small>Nyangsroom 심층기획{" · 연습용" if data.get("practice") else ""}</small>',
            f'<h1>{title}</h1><p class="lead">{escape(data["lead"])}</p>']
    if data.get("image"):
        chart = data["chart"]
        html.append(f'<figure><img src="/plan-image/{key}" alt="{escape(chart["title"], quote=True)}">'
                    f'<figcaption>{escape(chart["caption"])} {escape(chart["basis"])} · '
                    f'<a href="{escape(chart["source_url"], quote=True)}">그래프 출처</a></figcaption></figure>')
    for section in data["sections"]:
        html.append(f'<h2>{escape(section["heading"])}</h2>')
        html.extend(f'<p>{escape(p)}</p>' for p in section["paragraphs"])
        links = " · ".join(f'<a href="{escape(u, quote=True)}">{escape(sources[u]["publisher"])} 자료</a>'
                          for u in section["source_urls"] if u in sources)
        if links:
            html.append(f'<small>근거: {links}</small>')
    html.append(f'<h2>원문과 취재 근거</h2><p><a href="{escape(data["original_url"], quote=True)}">기사의 원문 열기</a></p><ul>')
    for item in sources.values():
        html.append(f'<li><a href="{escape(item["url"], quote=True)}">{escape(item["publisher"])} · '
                    f'{escape(item["title"])}</a><br><small>{escape(item["evidence"])}</small></li>')
    html.append('</ul><h2>더 확인할 취재 질문</h2><ol>')
    html.extend(f'<li>{escape(q)}</li>' for q in data["questions"])
    html.append('</ol>')
    if data.get("visual_note"):
        html.append(f'<p><small>{escape(data["visual_note"])}</small></p>')
    return "".join(html) + '</main>' + footer() + '</body></html>'


def draft_page(key, reader=False):
    item = (cms.article(key) if reader else None) or read(ROOT / "article-drafts" / (key + ".json"), None)
    if not item:
        return None
    article_text = "".join(f"<p>{escape(p)}</p>" for p in item["paragraphs"])
    questions = "".join(f"<li>{escape(q)}</li>" for q in item.get("questions", []))
    title = escape(item["title"])
    category = next((slug for slug in ("redevelopment", "real-estate", "industry", "molit", "seoul", "construction")
                     if slug in categories_for(item)), None)
    back = (f"/section/{category}" if category else "/#stories") if reader else "/coverage#drafts"
    label = (CATEGORIES[category] if category else "홈") if reader else "기사 초안 목록"
    related = (f'<a href="/plan/{key}">관련 기획기사 읽기 →</a>'
               if plan_status(key).get("state") == "done" and (PLANS / key / "article.json").is_file() else "")
    photo = (f'<figure><img src="/article-photo/{key}" alt="{escape(item["photo_alt"], quote=True)}">'
             f'<figcaption>{escape(item["photo_alt"])}</figcaption></figure>' if item.get("photo") else "")
    tags = "".join(f"<li>#{escape(t)}</li>" for t in item.get("tags", []))
    tags = f'<ul class="article-tags" aria-label="태그">{tags}</ul>' if tags else ""
    source = f'<p><a href="{escape(item["url"], quote=True)}">원문 보기</a></p>' if item.get("url") else ""
    followup = "" if reader else f'<h2>더 확인할 취재 질문</h2><ol>{questions}</ol>'
    return (chrome(item["title"], back if reader else "/coverage") +
            f'<main id="main" class="article-reader"><div class="article-trail"><a href="{back}">← {label}</a>{related}</div><h1>{title}</h1>'
            f'<p>{"연습용 · " if item.get("practice") else ""}{escape(item["publisher"])} · '
            f'{escape(item["published"])}</p>{photo}{article_text}{tags}{source}'
            f'{followup}</main>' + footer() + '</body></html>')


def reader_articles():
    rows = [(p.stem, item) for p in (ROOT / "article-drafts").glob("*.json")
            if re.fullmatch(r"[0-9a-f]{64}", p.stem)
            and (item := read(p, {})).get("paragraphs")]
    rows.extend(cms.articles())
    rows.sort(key=lambda row: row[1].get("created_at", ""), reverse=True)
    rows.sort(key=lambda row: bool(row[1].get("practice")))
    return rows


def reader_features():
    return [(key, item) for key, job in plan_records() if job.get("state") == "done"
            and (item := read(PLANS / key / "article.json", None))]


def reader_briefings():
    with RECORD_LOCK:
        state = read(ROOT / "state.json", {"sources": {}})
    rows = []
    for name in GROUPS["보도자료·공시"]:
        items = state["sources"].get(name, {}).get("items", [])
        if items:
            rows.append((name, items[0]))
    return rows


def reader_category(slug, articles=None):
    articles = [(key, item) for key, item in (reader_articles() if articles is None else articles)
                if slug in categories_for(item)]
    with RECORD_LOCK:
        state = read(ROOT / "state.json", {"sources": {}})
        fresh = history(ROOT / "new-items.jsonl")
    rows = {}
    for name, entry in state["sources"].items():
        for item in entry.get("items", []):
            if slug in categories_for(item, name):
                rows[item["url"]] = (name, item)
    for item in fresh:
        name = item["source"]
        if slug in categories_for(item, name):
            rows[item["url"]] = (name, item)
    reports = sorted(rows.values(), key=lambda row: row[1]["published"], reverse=True)
    return category_page(slug, articles, reports)


INSTALL_ASSETS = {"/manifest.json": ("manifest.json", "application/manifest+json"),
                  **{f"/assets/{name}.png": (f"assets/{name}.png", "image/png")
                     for name in ("install-qr", "icon-180", "icon-192", "icon-512")}}

ASSETS = {"/assets/yeouido.jpg": ("yeouido.jpg", "image/jpeg"),
          "/assets/Hankc.woff2": ("Hankc.woff2", "font/woff2"),
          "/assets/reader.css": ("reader.css", "text/css; charset=utf-8")}


CARDNEWS = ROOT / "cardnews"
CARD_ASSETS = {
    "/cardnews/dimensions.svg": ("dimensions.svg", "image/svg+xml"),
    "/cardnews/editor.css": ("editor.css", "text/css; charset=utf-8"),
    "/cardnews/editor.js": ("editor.js", "text/javascript; charset=utf-8"),
    "/cardnews/defaults.json": ("defaults.json", "application/json; charset=utf-8"),
}


def save_cards(payload):
    defaults = json.loads((CARDNEWS / "defaults.json").read_text())
    cards = payload.get("cards") if isinstance(payload, dict) else None
    if not isinstance(cards, list) or len(cards) != len(defaults):
        raise ValueError("cards")
    out = []
    for card, original in zip(cards, defaults):
        boxes = card.get("boxes") if isinstance(card, dict) else None
        if not isinstance(boxes, list) or len(boxes) != len(original["boxes"]):
            raise ValueError("boxes")
        clean = []
        for b, default in zip(boxes, original["boxes"]):
            if (not isinstance(b, dict) or not isinstance(b.get("text"), str)
                    or len(b["text"]) > 1800 or not re.fullmatch(r"#[a-fA-F0-9]{6}", str(b.get("color")))
                    or b.get("align") not in ("left", "center", "right")
                    or b.get("weight") not in (400, 700)):
                raise ValueError("style")
            for k, lo, hi in (("x", 0, 940), ("y", 0, 1920), ("w", 140, 1080), ("size", 18, 220)):
                if type(b.get(k)) is not int or not lo <= b[k] <= hi:
                    raise ValueError("position")
            if b["x"] + b["w"] > 1080:
                raise ValueError("width")
            clean.append({k: b[k] for k in default if k != "id"} | {"id": default["id"]})
        out.append({"background": original["background"], "boxes": clean})
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CARDNEWS, delete=False) as f:
        temp = Path(f.name)
        json.dump({"cards": out}, f, ensure_ascii=False, indent=2)
    try:
        temp.replace(CARDNEWS / "state.json")
    finally:
        temp.unlink(missing_ok=True)


class Handler(BaseHTTPRequestHandler):
    def do_PUT(self):
        if not studio.dispatch(self):
            self.send_error(404)

    do_DELETE = do_PUT

    def do_POST(self):
        if studio.dispatch(self):
            return
        if self.path == "/admin":
            if not studio.auth(self):
                self.send_error(401)
                return
            if not secrets.compare_digest(self.headers.get("X-Admin-Token", "").encode(), FORM_TOKEN.encode()):
                self.send_error(403)
                return
            length = self.headers.get("Content-Length", "")
            if not length.isascii() or not length.isdecimal() or len(length) > 7 or not 0 < int(length) <= 7_400_000:
                self.send_error(400)
                return
            try:
                result, code = {"id": cms.register(json.loads(self.rfile.read(int(length))))}, 201
            except (ValueError, UnicodeError):
                result, code = {"error": "입력 내용, 원문 주소, 사진 형식과 크기를 확인해 주세요."}, 400
            body = json.dumps(result, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/cardnews/state.json":
            if not secrets.compare_digest(self.headers.get("X-Card-Token", ""), FORM_TOKEN):
                self.send_error(403)
                return
            length = self.headers.get("Content-Length", "")
            if not length.isascii() or not length.isdecimal() or len(length) > 5 or not 0 < int(length) <= 65536:
                self.send_error(400)
                return
            try:
                save_cards(json.loads(self.rfile.read(int(length))))
            except (ValueError, UnicodeError):
                self.send_error(400)
                return
            self.send_response(204)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        action = re.fullmatch(r"/plan/([0-9a-f]{64})", self.path)
        length = self.headers.get("Content-Length", "")
        if not action or not length.isdecimal() or not 0 < int(length) <= 512:
            self.send_error(400)
            return
        payload = parse_qs(self.rfile.read(int(length)).decode("ascii", "replace"))
        if payload.get("token") != [FORM_TOKEN]:
            self.send_error(403)
            return
        if not enqueue(action[1]):
            self.send_error(404)
            return
        if self.headers.get("Accept") == "application/json":
            body = b'{"queued":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(303)
        self.send_header("Location", "/coverage#reporting")
        self.end_headers()

    def do_GET(self):
        if studio.dispatch(self):
            return
        media = "text/html; charset=utf-8"
        if self.path == "/":
            content = home(reader_articles(), reader_briefings()).replace(
                '<div class="reader-footer-links">',
                '<div class="reader-footer-links"><a href="/cardnews/">카드뉴스 편집 ↗</a>', 1)
        elif self.path == "/admin":
            content = cms.admin(FORM_TOKEN)
        elif self.path == "/assets/cms.js":
            content = (ROOT / "assets" / "cms.js").read_bytes()
            media = "text/javascript; charset=utf-8"
        elif match := re.fullmatch(r"/article-photo/([0-9a-f]{64})", self.path):
            photo = cms.photo(match[1])
            content = None
            if photo:
                media, content = photo
        elif match := re.fullmatch(r"/article/([0-9a-f]{64})", self.path):
            content = draft_page(match[1], reader=True)
        elif self.path.startswith("/section/") and self.path[9:] in CATEGORIES:
            content = reader_category(self.path[9:])
        elif self.path == "/features":
            content = features_page(reader_features())
        elif self.path in ("/cardnews", "/cardnews/"):
            content = (CARDNEWS / "index.html").read_text().replace("__CARD_TOKEN__", FORM_TOKEN)
        elif self.path == "/cardnews/state.json":
            state = CARDNEWS / "state.json"
            data = json.loads(state.read_text()) if state.exists() else {
                "cards": json.loads((CARDNEWS / "defaults.json").read_text())}
            content = json.dumps(data, ensure_ascii=False)
            media = "application/json; charset=utf-8"
        elif self.path in CARD_ASSETS:
            filename, media = CARD_ASSETS[self.path]
            content = (CARDNEWS / filename).read_bytes()
        elif self.path == "/coverage":
            content = render()
        elif self.path == "/install.html":
            content = (ROOT.parent / "newsroom-public" / "install.html").read_bytes()
        elif self.path in INSTALL_ASSETS:
            filename, media = INSTALL_ASSETS[self.path]
            content = (ROOT.parent / "newsroom-public" / filename).read_bytes()
        elif self.path in ASSETS:
            filename, media = ASSETS[self.path]
            content = (ROOT / "assets" / filename).read_bytes()
        elif self.path == "/draft-list":
            content = draft_links()
        elif self.path == "/planning-list":
            content = planning_links()
        elif self.path == "/reporting-list":
            content = reporting_links()
        elif match := re.fullmatch(r"/plan/([0-9a-f]{64})", self.path):
            content = plan_page(match[1])
        elif match := re.fullmatch(r"/plan-image/([0-9a-f]{64})", self.path):
            image = PLANS / match[1] / "chart.svg"
            content = image.read_text(encoding="utf-8") if image.is_file() else None
            media = "image/svg+xml; charset=utf-8"
        elif match := re.fullmatch(r"/draft/([0-9a-f]{64})", self.path):
            content = draft_page(match[1])
        else:
            content = None
        if content is None:
            self.send_error(404)
            return
        if isinstance(content, str) and '<div class="reader-footer-links">' in content:
            content = content.replace('</a></div></footer>',
                                      '</a><a href="/admin">관리자 ↗</a></div></footer>', 1)
        body = content.encode("utf-8") if isinstance(content, str) else content
        self.send_response(200)
        self.send_header("Content-Type", media)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    studio.init()
    with ThreadingHTTPServer(("0.0.0.0", 8080), Handler) as server:
        Thread(target=schedule, daemon=True).start()
        Thread(target=watch_articles, daemon=True).start()
        Thread(target=watch_plans, daemon=True).start()
        server.serve_forever()
