"""공개 보도자료 첫 페이지를 확인하고 원문 주소로 새 글을 구분한다."""
from email.utils import parsedate_to_datetime
from html import unescape
from http.cookiejar import CookieJar
import json
import re
from urllib.parse import urljoin
from urllib.request import build_opener, HTTPCookieProcessor
from zoneinfo import ZoneInfo
from xml.etree import ElementTree

MOLIT = "https://www.molit.go.kr/USR/NEWS/m_71/lst.jsp"
SEOUL = "https://www.seoul.go.kr/news/news_report.do"
SOURCES = {"국토교통부": MOLIT, "서울시": SEOUL +
           "?bbsNo=158&cntPerPage=10&curPage=1&srchText=%EB%B6%80%EB%8F%99%EC%82%B0"}
REB = "https://www.reb.or.kr/r-one/portal/bbs/"
KB = "https://data.kbland.kr/"
TREND = "https://r114.com/trends/rss.xml"
CLEANUP = "https://cleanup.seoul.go.kr/cleanup/bbs/lscr.do?bbsClCode=100&ctgryClCode=100"
EUM = "https://www.eum.go.kr/web/gs/gv/gvGosiList.jsp"
SOURCES.update({
    "한국부동산원 보도자료": REB + "pres/searchBulletinPage.do",
    "한국부동산원 공표보고서": REB + "rpt/searchBulletinPage.do",
    "KB부동산": KB,
    "트렌드부동산114": TREND,
    "정비사업정보몽땅": CLEANUP,
    "토지이음": EUM,
})
DATE = r"\d{4}-\d{2}-\d{2}"
KST = ZoneInfo("Asia/Seoul")


def plain(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", markup)).split())


def resources(url, fetch):
    if url.startswith(REB):
        section = url.split("/")[-2]
        group = {"pres": "B1005", "rpt": "B1004"}[section]
        base = REB + section + "/"
        code = section.upper()
        payload = json.loads(fetch(base + f"searchBulletin.do?page=1&rows=20&bbsCd={code}&grpCd={group}"))
        for item in payload.get("data") or []:
            yield (item.get("bbsTit"), item.get("userDttm"),
                   base + f"selectBulletinPage.do?bbsCd={code}&seq={int(item['seq'])}",
                   item.get("bbsCont") or item.get("listSubNm"))
    elif url == TREND:
        for item in ElementTree.fromstring(fetch(url)).findall("./channel/item"):
            published = parsedate_to_datetime(item.findtext("pubDate"))
            # This feed assigns midnight GMT to its date-only publications.
            stamp = (published.date().isoformat() if published.strftime("%H:%M:%S %z") == "00:00:00 +0000"
                     else published.astimezone(KST).strftime("%Y-%m-%d %H:%M"))
            yield item.findtext("title"), stamp, item.findtext("link"), item.findtext("description")
    elif url == CLEANUP:
        pattern = r'<a href="([^"]*vscr\.do[^"]*)">\s*<h3 class="b-tit">(.*?)</h3>.*?등록일\s*:\s*(' + DATE + ')'
        for href, title, date in re.findall(pattern, fetch(url), re.S):
            sn = re.search(r"bbs\.bbsSn=(\d+)", href)
            if sn:
                yield title, date, urljoin(url, "vscr.do?bbsClCode=100&ctgryClCode=100&bbs.bbsSn=" + sn[1]), None
    elif url == EUM:
        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", fetch(url), re.S):
            item = re.search(r"""<a href=['"]gvGosiDet\.jsp\?seq=(\d+)[^>]*>(.*?)</a>""", row, re.S)
            stamp = re.search(DATE, row)
            if item and stamp:
                yield item[2], stamp[0], urljoin(url, "gvGosiDet.jsp?seq=" + item[1]), None
    elif url == KB:
        fetch(url)
        raise ValueError("홈에서 제목·날짜·원문 주소를 갖춘 자료 목록을 확인할 수 없습니다")


def collect(name, url, old):
    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def fetch(address):
        with opener.open(address, timeout=12) as response:
            encoding = "cp949" if address.startswith(EUM) else (response.headers.get_content_charset() or "utf-8")
            return response.read().decode(encoding)

    if url not in (MOLIT, SOURCES["서울시"]):
        found = {}
        for title, stamp, address, summary in resources(url, fetch):
            label = plain(title or "")
            if not label and summary:
                label = "[요약] " + plain(summary)[:160]
            if not label or not stamp or not re.fullmatch(DATE + r"(?: \d{2}:\d{2})?", stamp) or not address or not address.startswith("https://"):
                raise ValueError("자료 제목·게시일·원문 주소를 읽을 수 없습니다")
            found[address] = {"title": label, "published": stamp, "url": address}
        if not found:
            raise ValueError("목록에서 자료를 찾지 못했습니다")
        return dict(sorted(found.items(), key=lambda item: item[1]["published"], reverse=True))

    ministry = url == MOLIT
    link_pattern = (r'<a\b[^>]*href="[^"]*dtl\.jsp\?[^"]*?\bid=(\d+)[^"]*"[^>]*>(.*?)</a>'
                    if ministry else
                    r'<a\b[^>]*href="javascript:fnTbbsView\(\'(\d+)\'\);?"[^>]*>(.*?)</a>')
    found = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", fetch(url), re.S | re.I):
        link = re.search(link_pattern, row, re.S)
        if not link:
            continue
        day = re.search(r"<td\b[^>]*>\s*(" + DATE + r")\s*</td>", row)
        if not day:
            raise ValueError("목록에서 게시 날짜를 읽을 수 없습니다")
        ident, label = link.groups()
        address = urljoin(url, "dtl.jsp?id=" + ident) if ministry else SEOUL + "?bbsNo=158&nttNo=" + ident
        title = plain(label)
        published = day[1]
        if address in old:
            published = old[address]["published"]
            title = title or old[address]["title"]
        if ministry and len(published) == 10 or not title:
            detail = fetch(address)
            stamp = re.search(r"등록일</strong>\s*<span>\s*(" + DATE + r" \d{2}:\d{2})", detail)
            if stamp:
                published = stamp[1]
            if not title:
                summary = re.search(r'<meta\b[^>]*(?:name="description"|property="og:description")[^>]*content="([^"]+)"', detail)
                if not summary or not plain(summary[1]):
                    raise ValueError("제목과 원문 요약을 읽을 수 없습니다")
                title = "[요약] " + plain(summary[1])[:160]
        found[address] = {"title": title, "published": published, "url": address}
    if not found:
        raise ValueError("목록에서 게시물을 찾지 못했습니다")
    return found

