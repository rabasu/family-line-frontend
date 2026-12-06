"""競馬場ごとの出走馬一覧を PNG 画像にする（X 投稿用）。"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .output import RaceResult, date_label, format_entry

FONT_CANDIDATES = {
    "regular": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
        "C:/Windows/Fonts/meiryo.ttc",
        "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
    ],
    "bold": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
        "C:/Windows/Fonts/meiryob.ttc",
        "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
    ],
}

# 配色
BG = (250, 247, 240)
HEADER_BG = (38, 70, 56)
HEADER_FG = (255, 255, 255)
HEADER_SUB = (200, 222, 208)
RACE_FG = (38, 70, 56)
RULE = (214, 205, 186)
TEXT = (34, 34, 34)
FAMILY = (120, 96, 60)
GRADE_BG = {"GI": (31, 95, 170), "GII": (196, 40, 50), "GIII": (40, 140, 70)}
GRADE_DEFAULT_BG = (120, 120, 120)
FOOTER_FG = (140, 132, 116)

WIDTH = 1200
PAD = 56
COL_GAP = 48
MAX_SINGLE_COLUMN_HEIGHT = 1500  # これを超えたら2段組


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    override = os.environ.get(f"ZAIRAI_FONT_{kind.upper()}")
    for path in ([override] if override else []) + FONT_CANDIDATES[kind]:
        if path and Path(path).exists():
            return ImageFont.truetype(path, size)
    raise FileNotFoundError("日本語フォントが見つかりません（fonts-noto-cjk をインストールしてください）")


_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _sized(kind: str, base: int, scale: float) -> ImageFont.FreeTypeFont:
    key = (kind, int(base * scale))
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = _font(*key)
    return _FONT_CACHE[key]


@dataclass
class _Fonts:
    title: ImageFont.FreeTypeFont
    sub: ImageFont.FreeTypeFont
    race: ImageFont.FreeTypeFont
    badge: ImageFont.FreeTypeFont
    horse: ImageFont.FreeTypeFont
    family: ImageFont.FreeTypeFont
    footer: ImageFont.FreeTypeFont


def _fonts(scale: float = 1.0) -> _Fonts:
    s = lambda n: int(n * scale)  # noqa: E731
    return _Fonts(
        title=_font("bold", s(52)),
        sub=_font("regular", s(28)),
        race=_font("bold", s(32)),
        badge=_font("bold", s(22)),
        horse=_font("bold", s(34)),
        family=_font("regular", s(28)),
        footer=_font("regular", s(22)),
    )


RACE_H = 52
HORSE_H = 50
BLOCK_GAP = 30


def _block_height(r: RaceResult) -> int:
    return RACE_H + 10 + HORSE_H * len(r.entries) + BLOCK_GAP


def _split_columns(races: list[RaceResult]) -> list[list[RaceResult]]:
    total = sum(_block_height(r) for r in races)
    if total <= MAX_SINGLE_COLUMN_HEIGHT or len(races) < 2:
        return [races]
    # 2段組: 高さがなるべく均等になる位置で分ける
    best, acc = 1, 0
    best_diff = total
    for i, r in enumerate(races[:-1], start=1):
        acc += _block_height(r)
        diff = abs(total - 2 * acc)
        if diff < best_diff:
            best, best_diff = i, diff
    return [races[:best], races[best:]]


def _draw_race(draw: ImageDraw.ImageDraw, f: _Fonts, x: int, y: int, w: int, r: RaceResult) -> int:
    label = f"{r.race.number}R  {r.race.title}"
    draw.text((x, y), label, font=f.race, fill=RACE_FG)
    if r.race.is_graded and r.race.grade:
        tw = draw.textlength(label, font=f.race)
        bx = x + int(tw) + 16
        bw = int(draw.textlength(r.race.grade, font=f.badge)) + 20
        draw.rounded_rectangle(
            (bx, y + 6, bx + bw, y + 42),
            radius=8,
            fill=GRADE_BG.get(r.race.grade, GRADE_DEFAULT_BG),
        )
        draw.text((bx + 10, y + 9), r.race.grade, font=f.badge, fill=(255, 255, 255))
    y += RACE_H
    draw.line((x, y, x + w, y), fill=RULE, width=2)
    y += 10
    for e in r.entries:
        text = format_entry(e)
        head, fam = text[: -len(e.family) - 2], f"({e.family})"
        # 段幅に収まるまで文字を小さくする
        scale = 1.0
        while True:
            hf, ff = _sized("bold", 34, scale), _sized("regular", 28, scale)
            hw = draw.textlength(head, font=hf)
            if scale <= 0.6 or 8 + hw + 4 + draw.textlength(fam, font=ff) <= w:
                break
            scale -= 0.05
        dy = int((1 - scale) * 34 * 0.6)
        draw.text((x + 8, y + dy), head, font=hf, fill=TEXT)
        draw.text((x + 8 + hw + 4, y + dy + int(5 * scale)), fam, font=ff, fill=FAMILY)
        y += HORSE_H
    return y + BLOCK_GAP


def render_course(date: dt.date, course: str, races: list[RaceResult], path: Path) -> Path:
    f = _fonts()
    columns = _split_columns(races)
    col_w = (WIDTH - PAD * 2 - COL_GAP * (len(columns) - 1)) // len(columns)
    header_h = 170
    body_h = max(sum(_block_height(r) for r in col) for col in columns)
    footer_h = 70
    height = header_h + 40 + body_h + footer_h
    # 横長すぎる画像はタイムラインで潰れるので最低限の高さを確保
    height = max(height, 675)

    img = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, WIDTH, header_h), fill=HEADER_BG)
    n_horses = sum(len(r.entries) for r in races)
    draw.text((PAD, 34), f"{course}  在来牝系出走馬", font=f.title, fill=HEADER_FG)
    draw.text(
        (PAD, 108),
        f"{date.year}年{date_label(date)}　{len(races)}レース・{n_horses}頭",
        font=f.sub,
        fill=HEADER_SUB,
    )

    for i, col in enumerate(columns):
        x = PAD + i * (col_w + COL_GAP)
        y = header_h + 40
        for r in col:
            y = _draw_race(draw, f, x, y, col_w, r)

    footer = "（ ）内は牝祖　日本在来牝系大鑑"
    fw = draw.textlength(footer, font=f.footer)
    draw.text((WIDTH - PAD - fw, height - 50), footer, font=f.footer, fill=FOOTER_FG)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)
    return path
