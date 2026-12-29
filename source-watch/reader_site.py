"""독자용 Nyangsroom 페이지와 공통 탐색."""
from html import escape

PHOTO = "https://commons.wikimedia.org/wiki/File:Yeouido_sunset_seen_from_Dongjak_Bridge_20230726.jpg"
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
TABS = (("/", "홈"), ("/features", "기획기사"))


CATEGORIES = {
    "real-estate": "부동산",
    "redevelopment": "재개발/재건축",
    "molit": "국토부",
    "seoul": "서울시",
    "industry": "산업",
    "construction": "건설",
}


def nav(active):
    def links(items):
        return "".join(
            f'<a href="{href}"' + (' aria-current="page"' if href == active else '') + f'>{label}</a>'
            for href, label in items
        )

    children = ("molit", "seoul", "construction")
    category_links = links((*TABS, *((f"/section/{slug}", CATEGORIES[slug])
                                      for slug in ("real-estate", "redevelopment"))))
    def menu(view):
        child_links = links((f"/section/{slug}", CATEGORIES[slug]) for slug in children)
        selected = active in {f"/section/{slug}" for slug in children}
        return (category_links + f'<div class="industry-menu{" child-active" if selected else ""}">'
                + links((("/section/industry", "산업"),))
                + f'<details class="industry-more"><summary aria-label="산업 하위 메뉴" aria-controls="industry-{view}">▾</summary>'
                + f'<div class="industry-links" id="industry-{view}">{child_links}</div></details></div>')
    return ('<header class="site-nav"><a class="wordmark" href="/">Nyangsroom<span>·</span></a>'
            '<small>부동산 저널</small>'
            f'<nav class="category-desktop" aria-label="기사 분류">{menu("desktop")}</nav>'
            '<details class="category-details"><summary aria-label="기사 분류 메뉴">'
            '<span aria-hidden="true">☰</span> 기사 분류</summary>'
            f'<nav aria-label="기사 분류">{menu("mobile")}</nav>'
            '</details></header>')


def categories_for(item, source=""):
    tags = item.get("categories") or []
    if isinstance(tags, str):
        tags = [tags]
    selected = {slug for slug, label in CATEGORIES.items()
                if slug in tags or label in tags}
    title = item["title"]
    address = item.get("original_url") or item.get("url", "")
    if source == "국토교통부" or address.startswith("https://www.molit.go.kr/"):
        selected.add("molit")
    if source in ("서울시", "정비사업정보몽땅") or address.startswith(
            ("https://www.seoul.go.kr/", "https://cleanup.seoul.go.kr/")):
        selected.add("seoul")
    if source == "정비사업정보몽땅" or any(word in title for word in (
            "재개발", "재건축", "정비사업", "모아타운", "소규모주택정비")):
        selected.add("redevelopment")
    if source.startswith(("한국부동산원", "KB부동산", "트렌드부동산114")) or any(
            word in title for word in ("부동산", "아파트", "임대주택", "주택공급", "공시지가", "토지거래",
                                      "청약", "집값", "주거", "전세", "월세")):
        selected.add("real-estate")
    if any(word in title for word in ("건설공사", "건설계약", "산업설비", "산업단지", "반도체", "건설업", "공장")):
        selected.add("industry")
    if any(word in title for word in ("건설", "공사", "시공", "착공", "준공", "재개발", "재건축", "정비사업")):
        selected.add("construction")
    return selected


def chrome(title, active):
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(title)} | Nyangsroom</title><link rel="stylesheet" href="/assets/reader.css">'
            '</head><body class="reader"><a class="skip" href="#main">본문으로</a>' + nav(active))


def footer():
    return ('<footer class="reader-footer"><a class="wordmark" href="/">Nyangsroom<span>·</span></a>'
            '<span>건설과 부동산을 생활의 언어로.</span><div class="reader-footer-links"><a href="/install.html">앱 설치 안내 ↗</a><a href="/coverage">취재 결과 ↗</a></div></footer>')


def card(key, item, primary=False):
    url = f"/plan/{key}"
    label = "기획기사 · 연습" if item.get("practice") else "기획기사"
    out = [f'<article class="story{" headline" if primary else ""}">']
    if item.get("image"):
        chart = item["chart"]
        out.append(f'<a href="{url}" class="story-img" aria-label="{escape(item["title"], quote=True)}">'
                   f'<img src="/plan-image/{key}" alt="{escape(chart["title"], quote=True)}" loading="lazy"></a>')
    out.append(f'<div class="story-copy"><span class="eyebrow">{label}</span>'
               f'<h3><a href="{url}">{escape(item["title"])}</a></h3>'
               f'<p>{escape(item["lead"])}</p><div class="story-links"><a href="{url}">기사 읽기 <span aria-hidden="true">↗</span></a>'
               f'<a href="{escape(item["original_url"], quote=True)}">원문 보기 <span aria-hidden="true">↗</span></a>'
               '</div></div></article>')
    return "".join(out)


def home(articles, briefings):
    out = [chrome("부동산 저널", "/"), '<main id="main" class="site-main">',
           '''<section class="cover" aria-labelledby="masthead">
           <img class="cover-photo" src="/assets/yeouido.jpg" alt="한강 건너 석양이 비치는 여의도 도심과 63빌딩" fetchpriority="high">
           <div class="cover-body"><p class="cover-kicker">SEOUL METROPOLITAN JOURNAL</p>
           <h1 id="masthead">Nyangsroom</h1><p class="cover-deck">도시가 바뀌는 순간을 읽습니다.</p></div>
           <div class="cover-bottom"><span>건설 · 주거 · 도시</span><a href="#stories">기사 읽기 <span aria-hidden="true">↓</span></a></div>
           </section>''',
           f'<div class="photo-credit">동작대교에서 본 여의도 · <a href="{PHOTO}">Ox1997cow / Wikimedia Commons</a> · <a href="{LICENSE}">CC BY-SA 4.0</a></div>',
           '<section id="stories" class="reader-section"><div class="section-top"><div><div class="eyebrow">THE BIG PICTURE</div>'
           '<h2>지금 읽을 기사</h2></div></div>']
    out.append(article_cards(articles[:1]))
    out.append('</section><section class="reader-section brief"><div class="section-top"><div>'
               '<div class="eyebrow">SOURCE DESK</div><h2>자료 브리핑</h2></div>'
               '</div>'
               '<p class="section-intro">최근 확인한 공공기관 보도자료와 통계입니다.</p><div class="brief-list">')
    for name, item in briefings:
        out.append(f'<article><span class="eyebrow">{escape(name)} · {escape(item["published"][:10])}</span>'
                   f'<h3><a href="{escape(item["url"], quote=True)}">{escape(item["title"])} <span aria-hidden="true">↗</span></a></h3></article>')
    out.append('</div></section></main>' + footer() + '</body></html>')
    return "".join(out)


def features_page(features):
    return (chrome("기획기사", "/features") + '<main id="main" class="site-main reader-section">'
            '<div class="section-top"><div><p class="eyebrow">THE BIG PICTURE</p><h1>기획기사</h1></div></div>'
            '<p class="section-intro">숫자와 제도 뒤에 있는 도시의 변화를 여러 각도에서 읽습니다.</p>'
            + ("".join(card(key, item, True) for key, item in features) or '<p class="empty">공개된 기획기사가 없습니다.</p>')
            + '</main>' + footer() + '</body></html>')


def article_cards(articles):
    return "".join(
        f'<article class="story"><div class="story-copy"><span class="eyebrow">기사'
        f'{" · 연습용" if item.get("practice") else ""}</span>'
        f'<h3><a href="/article/{key}">{escape(item["title"])}</a></h3>'
        + (f'<a href="/article/{key}"><img src="/article-photo/{key}" alt="{escape(item["photo_alt"], quote=True)}" loading="lazy" style="max-width:100%;max-height:320px;object-fit:contain"></a>' if item.get("photo") else '')
        +
        f'<p>{escape(item["paragraphs"][0])}</p></div></article>'
        for key, item in articles
    ) or '<p class="empty">아직 등록된 기사가 없습니다</p>'


def category_page(slug, articles, reports):
    title = CATEGORIES[slug]
    out = [chrome(title, f"/section/{slug}"), '<main id="main" class="site-main reader-section">',
           f'<div class="section-top"><div><p class="eyebrow">NEWS DESK</p><h1>{title}</h1></div></div>']
    if not articles and not reports:
        out.append('<p class="empty">아직 등록된 기사가 없습니다</p>')
    if articles:
        out.append('<h2 class="list-heading">기사</h2>')
        out.append(article_cards(articles))
    if reports:
        out.append('<h2 class="list-heading">자료 브리핑</h2><div class="section-reports">')
        for name, item in reports:
            out.append(f'<article><span class="eyebrow">{escape(name)} · {escape(item["published"][:10])}</span>'
                       f'<h3><a href="{escape(item["url"], quote=True)}">{escape(item["title"])}'
                       ' <span aria-hidden="true">↗</span></a></h3></article>')
        out.append('</div>')
    return "".join(out) + '</main>' + footer() + '</body></html>'
