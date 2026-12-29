"""Local news desk storage. The lab preview controls access to this app."""
import base64
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from reader_site import CATEGORIES, chrome, footer

DB = Path(__file__).with_name("cms.sqlite3")
MAX_PHOTO = 5 * 1024 * 1024


@contextmanager
def connection():
    with closing(sqlite3.connect(DB)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS articles (
            id TEXT PRIMARY KEY, article TEXT NOT NULL, mime TEXT, photo BLOB
        )""")
        with db:
            yield db


def register(payload):
    def field(name, limit, required=False):
        value = payload.get(name, "")
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            raise ValueError(f"{name} 항목을 확인해 주세요.")
        return value.strip()

    if not isinstance(payload, dict):
        raise ValueError("입력 내용을 확인해 주세요.")
    title = field("title", 160, True)
    body = field("body", 30000, True)
    tags = list(dict.fromkeys(t.strip().lstrip("#").strip() for t in field("tags", 500).split(",") if t.strip().lstrip("#").strip()))
    if len(tags) > 15 or any(len(t) > 30 for t in tags):
        raise ValueError("태그는 30자 이내로 최대 15개까지 넣을 수 있습니다.")
    categories = payload.get("categories")
    if (not isinstance(categories, list) or not categories or
            any(not isinstance(c, str) or c not in CATEGORIES for c in categories)):
        raise ValueError("기사 분류를 하나 이상 선택해 주세요.")
    url = field("url", 2048)
    if url:
        address = urlsplit(url)
        if address.scheme not in ("https", "http") or not address.hostname or address.username is not None:
            raise ValueError("원문 주소는 http 또는 https 주소를 넣어 주세요.")
    encoded = field("photo", 7_000_000)
    alt = field("alt", 200, bool(encoded))
    photo = None
    mime = None
    if encoded:
        photo = base64.b64decode(encoded, validate=True)
        if len(photo) > MAX_PHOTO:
            raise ValueError("사진은 5MB까지 올릴 수 있습니다.")
        if photo.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        elif photo.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        elif photo[:4] == b"RIFF" and photo[8:12] == b"WEBP":
            mime = "image/webp"
        else:
            raise ValueError("JPG, PNG 또는 WebP 사진만 사용할 수 있습니다.")
    key = uuid4().hex + uuid4().hex
    now = datetime.now(timezone.utc)
    article = dict(title=title, paragraphs=body.splitlines(), publisher="Nyangsroom",
                   published=(now + timedelta(hours=9)).date().isoformat(),
                   created_at=now.isoformat(), categories=list(dict.fromkeys(categories)), tags=tags,
                   url=url, photo_alt=alt, photo=bool(photo))
    article["paragraphs"] = [line.strip() for line in article["paragraphs"] if line.strip()]
    with connection() as db:
        db.execute("INSERT INTO articles VALUES (?, ?, ?, ?)", (key, json.dumps(article, ensure_ascii=False), mime, photo))
        db.commit()
    return key


def articles():
    if not DB.exists():
        return []
    with connection() as db:
        return [(key, json.loads(value)) for key, value in db.execute("SELECT id, article FROM articles")]


def article(key):
    if not DB.exists():
        return None
    with connection() as db:
        row = db.execute("SELECT article FROM articles WHERE id = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def photo(key):
    if not DB.exists():
        return None
    with connection() as db:
        row = db.execute("SELECT mime, photo FROM articles WHERE id = ?", (key,)).fetchone()
    return row if row and row[1] else None


def admin(token):
    choices = " ".join(f'<label><input type="checkbox" name="category" value="{key}"> {label}</label>'
                       for key, label in CATEGORIES.items())
    recent = "".join(f'<li><a href="/article/{key}">{escape(item["title"])}</a></li>'
                     for key, item in sorted(articles(), key=lambda r: r[1]["created_at"], reverse=True)[:20])
    return (chrome("기사 관리자", "/admin") + f'''
    <main id="main" class="article-reader">
    <h1>기사 관리자</h1>
    <p><a href="/admin/cards">카드뉴스 스튜디오 열기</a></p>
    <form method="post" action="/admin/logout"><button>로그아웃</button></form>
    <p>등록하면 실습실 미리보기의 홈과 선택한 기사 분류에 표시됩니다.</p>
    <form id="cms" data-token="{token}">
    <p><label>제목 <input name="title" maxlength="160" required></label></p>
    <p><label>본문 <textarea name="body" rows="12" maxlength="30000" required></textarea></label></p>
    <fieldset><legend>기사 분류</legend>{choices}</fieldset>
    <p><label>태그 <input name="tags" maxlength="500" placeholder="예: 주택, 분양, 서울"></label></p>
    <p><label>원문 주소 (선택) <input name="url" type="url" maxlength="2048"></label></p>
    <p><label>기사 사진 (선택, 최대 5MB) <input name="photo" type="file" accept="image/jpeg,image/png,image/webp"></label></p>
    <p><label>사진 설명 <input name="alt" maxlength="200" placeholder="사진을 등록할 때 입력해 주세요"></label></p>
    <button type="submit">기사 등록</button>
    <p id="cms-status" role="status"></p>
    </form>
    <h2>최근 등록한 기사</h2><ul>{recent or "<li>아직 등록한 기사가 없습니다.</li>"}</ul>
    </main><script src="/assets/cms.js" defer></script>''' + footer() + '</body></html>')
