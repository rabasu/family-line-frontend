"""判定結果のテキスト化（全レース一覧・ポスト本文）。"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .netkeiba import Race

WEEKDAYS = "月火水木金土日"
COURSE_ORDER = ["札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉"]


@dataclass
class Entry:
    umaban: int | None
    name: str
    family: str
    horse_id: str | None = None


@dataclass
class RaceResult:
    race: Race
    entries: list[Entry] = field(default_factory=list)

    @property
    def label(self) -> str:
        """例: 東京1R 3歳未勝利"""
        return f"{self.race.course}{self.race.number}R {self.race.title}"


def circled(n: int | None) -> str:
    if n is None:
        return "□"
    if 1 <= n <= 20:
        return chr(0x2460 + n - 1)
    if 21 <= n <= 35:
        return chr(0x3251 + n - 21)
    return f"({n})"


def format_entry(e: Entry) -> str:
    """例: ②トウカイテイオー(星友)"""
    return f"{circled(e.umaban)}{e.name}({e.family})"


def date_label(date: dt.date) -> str:
    return f"{date.month}/{date.day}({WEEKDAYS[date.weekday()]})"


def hashtag(name: str) -> str:
    # X のハッシュタグに使えない記号・空白を除く
    return "#" + re.sub(r"[^\w]", "", name)


def by_course(results: list[RaceResult]) -> dict[str, list[RaceResult]]:
    grouped: dict[str, list[RaceResult]] = {}
    for r in sorted(
        results,
        key=lambda r: (
            COURSE_ORDER.index(r.race.course) if r.race.course in COURSE_ORDER else 99,
            r.race.number,
        ),
    ):
        if r.entries:
            grouped.setdefault(r.race.course, []).append(r)
    return grouped


def full_text(date: dt.date, results: list[RaceResult]) -> str:
    lines = [f"{date.year}年{date.month}月{date.day}日({WEEKDAYS[date.weekday()]}) 在来牝系出走馬", ""]
    grouped = by_course(results)
    if not grouped:
        lines.append("在来牝系の出走馬はいません")
    for course, races in grouped.items():
        lines.append(f"■{course}")
        for r in races:
            lines.append(r.label)
            lines.extend(format_entry(e) for e in r.entries)
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def post_text(date: dt.date, results: list[RaceResult]) -> str:
    """重賞だけを取り上げたポスト本文。重賞の在来牝系出走がなければ空文字。

    【11/23 在来牝系の重賞出走馬】
    東京11R #東スポ杯2歳S
    ⑨ニースケンス(ビユーチフルドリーマー)
    """
    graded = [r for rs in by_course(results).values() for r in rs if r.race.is_graded]
    if not graded:
        return ""
    lines = [f"【{date.month}/{date.day} 在来牝系の重賞出走馬】"]
    for i, r in enumerate(graded):
        if i:
            lines.append("")
        name = r.race.race_name or r.race.title
        lines.append(f"{r.race.course}{r.race.number}R {hashtag(name)}")
        lines.extend(format_entry(e) for e in r.entries)
    return "\n".join(lines) + "\n"


def x_weighted_length(text: str) -> int:
    """X の文字数カウント（全角は2、半角は1）の近似。"""
    return sum(1 if ord(c) < 0x1100 else 2 for c in text)
