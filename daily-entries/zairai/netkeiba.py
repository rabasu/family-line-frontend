"""netkeiba の取得とパース。

- レース一覧: https://race.netkeiba.com/top/race_list_sub.html?kaisai_date=YYYYMMDD
- 出馬表:     https://race.netkeiba.com/race/shutuba.html?race_id=...
- 血統表:     https://db.netkeiba.com/horse/ped/{horse_id}/
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

import requests
from bs4 import BeautifulSoup, Tag

log = logging.getLogger(__name__)

RACE_LIST_URL = "https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={date}"
SHUTUBA_URL = "https://race.netkeiba.com/race/shutuba.html?race_id={race_id}"
PED_URL = "https://db.netkeiba.com/horse/ped/{horse_id}/"

# race_id = YYYY + 場コード(2) + 回(2) + 日(2) + R(2)
JRA_COURSES = {
    "01": "札幌",
    "02": "函館",
    "03": "福島",
    "04": "新潟",
    "05": "東京",
    "06": "中山",
    "07": "中京",
    "08": "京都",
    "09": "阪神",
    "10": "小倉",
}

# netkeiba の Icon_GradeType{n} クラス
GRADE_TYPES = {
    "1": "GI",
    "2": "GII",
    "3": "GIII",
    "4": "重賞",
    "5": "OP",
    "10": "JGI",
    "11": "JGII",
    "12": "JGIII",
    "15": "L",
}
GRADED = {"GI", "GII", "GIII", "重賞", "JGI", "JGII", "JGIII"}

HORSE_HREF = re.compile(r"/horse/(?:ped/)?([0-9a-zA-Z]{10})/?")
RACE_ID_RE = re.compile(r"race_id=(\d{12})")
GRADE_RE = re.compile(r"Icon_GradeType(\d+)")


@dataclass
class Race:
    race_id: str
    course: str
    number: int
    title: str  # 一覧の表記（例: 2歳未勝利, チャンピオンズC）
    grade: str | None = None
    race_name: str | None = None  # 出馬表の正式表記（RaceName）

    @property
    def is_graded(self) -> bool:
        return self.grade in GRADED


@dataclass
class Runner:
    umaban: int | None
    name: str
    horse_id: str | None


@dataclass
class Ancestor:
    horse_id: str | None
    name: str


@dataclass
class Shutuba:
    race_name: str | None
    grade: str | None
    runners: list[Runner] = field(default_factory=list)


def course_from_race_id(race_id: str) -> str:
    return JRA_COURSES.get(race_id[4:6], race_id[4:6])


def _grade_from(node: Tag | None) -> str | None:
    if node is None:
        return None
    for el in node.select("[class*=Icon_GradeType]"):
        for cls in el.get("class", []):
            m = GRADE_RE.fullmatch(cls)
            if m:
                return GRADE_TYPES.get(m.group(1))
    return None


def decode(content: bytes, header_charset: str | None = None) -> str:
    """netkeiba は EUC-JP と UTF-8 のページが混在するので、宣言を見て復号する。"""
    head = content[:2048].lower()
    m = re.search(rb'charset=["\']?([a-z0-9_\-]+)', head)
    candidates = [c for c in (m.group(1).decode() if m else None, header_charset) if c]
    candidates += ["utf-8", "euc-jp", "cp932"]
    for enc in candidates:
        try:
            return content.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return content.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- parsers


def parse_race_list(html: str) -> list[Race]:
    soup = BeautifulSoup(html, "html.parser")
    races: dict[str, Race] = {}
    for a in soup.select("a[href*='race_id=']"):
        m = RACE_ID_RE.search(a.get("href", ""))
        if not m:
            continue
        race_id = m.group(1)
        if race_id in races:
            continue
        item = a.find_parent("li") or a
        title_el = item.select_one(".ItemTitle") or item.select_one(".RaceList_ItemTitle")
        title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            continue  # 「映像」等のレース以外のリンク
        races[race_id] = Race(
            race_id=race_id,
            course=course_from_race_id(race_id),
            number=int(race_id[10:12]),
            title=title,
            grade=_grade_from(item),
        )
    return sorted(races.values(), key=lambda r: (r.race_id[4:6], r.number))


def parse_shutuba(html: str) -> Shutuba:
    soup = BeautifulSoup(html, "html.parser")
    name_el = soup.select_one(".RaceName")
    race_name = None
    if name_el:
        race_name = "".join(
            s for s in name_el.find_all(string=True, recursive=False)
        ).strip() or name_el.get_text(strip=True)
    result = Shutuba(race_name=race_name, grade=_grade_from(name_el))

    for tr in soup.select("tr.HorseList"):
        classes = tr.get("class", [])
        if "Cancel" in classes:
            continue  # 取消・除外
        a = tr.select_one(".HorseName a") or tr.select_one("a[href*='/horse/']")
        if a is None:
            continue
        m = HORSE_HREF.search(a.get("href", ""))
        umaban_el = tr.select_one("td[class^=Umaban]") or tr.select_one("td[class*=Umaban]")
        umaban_text = umaban_el.get_text(strip=True) if umaban_el else ""
        result.runners.append(
            Runner(
                umaban=int(umaban_text) if umaban_text.isdigit() else None,
                name=(a.get("title") or a.get_text()).strip(),
                horse_id=m.group(1) if m else None,
            )
        )
    return result


def parse_maternal_line(html: str) -> list[Ancestor]:
    """血統表（blood_table）から母・祖母・曾祖母…を世代順に返す。"""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.blood_table")
    if table is None:
        return []
    cells: dict[int, list[tuple[int, Tag]]] = {}  # gen -> [(row, td)]
    rows = table.find_all("tr")
    total = len(rows)
    for r, tr in enumerate(rows):
        for td in tr.find_all("td", recursive=False):
            span = int(td.get("rowspan", 1))
            gen = (total // span).bit_length() - 1  # 32行の表なら 16→1, 8→2, ... 1→5
            cells.setdefault(gen, []).append((r, td))

    line: list[Ancestor] = []
    for gen in sorted(cells):
        if gen < 1:
            continue
        row, td = max(cells[gen], key=lambda x: x[0])  # 各世代で一番下が母系
        line.append(_ancestor_from_cell(td))
    return line


def _ancestor_from_cell(td: Tag) -> Ancestor:
    for a in td.find_all("a"):
        m = HORSE_HREF.search(a.get("href", ""))
        text = a.get_text(strip=True)
        if m and text:
            return Ancestor(horse_id=m.group(1), name=text)
    text = td.get_text("\n", strip=True).split("\n")[0] if td.get_text(strip=True) else ""
    return Ancestor(horse_id=None, name=text)


# ---------------------------------------------------------------- client


class BlockedError(RuntimeError):
    """netkeiba にアクセスを拒否されている（403 が続いた）。"""


BLOCK_THRESHOLD = 3


class NetkeibaClient:
    def __init__(self, interval: float = 1.0, user_agent: str | None = None) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent or "Mozilla/5.0 (compatible; zairai-entries-bot/1.0)",
                "Accept-Language": "ja,en;q=0.8",
            }
        )
        self.interval = interval
        self._last = 0.0
        self._forbidden: dict[str, int] = {}  # host -> 連続 403 回数

    def get(self, url: str, retries: int = 3) -> str:
        host = url.split("/")[2]
        if self._forbidden.get(host, 0) >= BLOCK_THRESHOLD:
            raise BlockedError(f"{host} へのアクセスが拒否されています（403）")
        for attempt in range(retries):
            wait = self.interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                res = self.session.get(url, timeout=30)
                if res.status_code == 200:
                    self._forbidden[host] = 0
                    return decode(res.content, res.encoding)
                log.warning("GET %s -> %s", url, res.status_code)
                if res.status_code == 403:
                    self._forbidden[host] = self._forbidden.get(host, 0) + 1
                if res.status_code in (400, 403, 404):
                    break
            except requests.RequestException as e:
                log.warning("GET %s failed: %s", url, e)
            time.sleep(2 ** (attempt + 1))
        raise RuntimeError(f"failed to fetch {url}")

    def race_list(self, date: str) -> list[Race]:
        return parse_race_list(self.get(RACE_LIST_URL.format(date=date)))

    def shutuba(self, race_id: str) -> Shutuba:
        return parse_shutuba(self.get(SHUTUBA_URL.format(race_id=race_id)))

    def maternal_line(self, horse_id: str) -> list[Ancestor]:
        return parse_maternal_line(self.get(PED_URL.format(horse_id=horse_id)))
