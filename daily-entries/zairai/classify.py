"""母系を遡って在来牝系かどうかを判定する。

判定規則:
  母 → 祖母 → 曾祖母 … と遡り、
  - 在来牝系データに登録済みの馬が現れたら、在来牝系（牝祖はその馬の牝系）で確定
  - その前に馬名が英語（アルファベット表記）の馬が現れたら、在来牝系以外で確定
  - 血統不詳などで辿れなくなったら判定不能（在来牝系以外として扱う）
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .family_index import FamilyIndex, Match
from .netkeiba import Ancestor

log = logging.getLogger(__name__)

ENGLISH_NAME = re.compile(r"^[A-Za-z]")
UNKNOWN_NAMES = {"", "不詳", "不明", "-", "－"}
MAX_GENERATIONS = 60


def is_english_name(name: str) -> bool:
    return bool(ENGLISH_NAME.match(name.strip()))


@dataclass
class Verdict:
    status: str  # "zairai" | "foreign" | "unknown"
    match: Match | None = None
    decided_by: Ancestor | None = None  # 判定を確定させた祖先
    generations: int = 0


class MaternalLineCache:
    """血統表から得た母系（horse_id -> [母, 祖母, …]）の永続キャッシュ。過去の血統は変わらない。"""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.data: dict[str, list[list[str | None]]] = {}
        if path and path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                log.warning("cache %s is broken; starting fresh", path)

    def get(self, horse_id: str) -> list[Ancestor] | None:
        raw = self.data.get(horse_id)
        if raw is None:
            return None
        return [Ancestor(horse_id=i, name=n or "") for i, n in raw]

    def put(self, horse_id: str, line: list[Ancestor]) -> None:
        self.data[horse_id] = [[a.horse_id, a.name] for a in line]
        # 母の母系はこの血統表の部分列でもある
        for i, a in enumerate(line[:-1]):
            if a.horse_id and a.horse_id not in self.data:
                self.data[a.horse_id] = [[b.horse_id, b.name] for b in line[i + 1 :]]

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")


class Classifier:
    def __init__(
        self,
        index: FamilyIndex,
        fetch_maternal_line: Callable[[str], list[Ancestor]],
        cache: MaternalLineCache | None = None,
    ) -> None:
        self.index = index
        self.fetch = fetch_maternal_line
        self.cache = cache or MaternalLineCache(None)

    def _line(self, horse_id: str) -> list[Ancestor]:
        line = self.cache.get(horse_id)
        # キャッシュは母の部分列から作られた短いものもあるので、空なら取り直す
        if line:
            return line
        line = self.fetch(horse_id)
        self.cache.put(horse_id, line)
        return line

    def classify(self, horse_id: str) -> Verdict:
        current = horse_id
        generations = 0
        seen = {horse_id}
        while generations < MAX_GENERATIONS:
            line = self._line(current)
            if not line:
                return Verdict("unknown", generations=generations)
            for anc in line:
                generations += 1
                if anc.name.strip() in UNKNOWN_NAMES:
                    return Verdict("unknown", decided_by=anc, generations=generations)
                match = self.index.lookup(anc.horse_id, anc.name)
                if match:
                    return Verdict("zairai", match=match, decided_by=anc, generations=generations)
                if is_english_name(anc.name):
                    return Verdict("foreign", decided_by=anc, generations=generations)
            last = line[-1]
            if not last.horse_id or last.horse_id in seen:
                return Verdict("unknown", decided_by=last, generations=generations)
            seen.add(last.horse_id)
            current = last.horse_id
        return Verdict("unknown", generations=generations)
