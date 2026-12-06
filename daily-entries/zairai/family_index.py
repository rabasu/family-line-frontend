"""在来牝系データ（app/pedigree-traditional/*.json）から馬 → 牝祖 の索引を作る。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRADITIONAL_DIR = REPO_ROOT / "app" / "pedigree-traditional"

# 名前照合に使うフィールド（netkeiba 側では競走名・血統名のどちらで載っているか分からないため）
NAME_FIELDS = ("name", "pedigreeName", "formerName", "formerPedigreeName", "localName")

_PAREN_SUFFIX = re.compile(r"[（(][^（）()]*[）)]\s*$")


def normalize_name(name: str | None) -> str:
    """照合用に馬名を正規化する（空白除去・末尾の国名/生年カッコ除去）。"""
    if not name:
        return ""
    s = str(name).strip()
    s = _PAREN_SUFFIX.sub("", s).strip()
    return re.sub(r"\s+", "", s)


@dataclass(frozen=True)
class Family:
    slug: str
    label: str  # 牝祖の表示名（血統名があれば血統名）


@dataclass(frozen=True)
class Match:
    family: Family
    horse_name: str  # データセット上で一致した馬
    by: str  # "netkeibaId" or "name"


class FamilyIndex:
    def __init__(self) -> None:
        self.by_netkeiba_id: dict[str, tuple[Family, str]] = {}
        # name -> list of (family, horse name, netkeibaId or "")
        self.by_name: dict[str, list[tuple[Family, str, str]]] = {}
        self.family_count = 0

    @classmethod
    def load(cls, directory: Path = TRADITIONAL_DIR) -> "FamilyIndex":
        index = cls()
        for path in sorted(directory.glob("*.json")):
            if ".backup" in path.name:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            meta = data.get("metadata") or {}
            horses = data.get("horses") or []
            root_id = meta.get("rootHorseId") or path.stem
            root = next((h for h in horses if h.get("id") == root_id), None)
            label = (
                (root or {}).get("pedigreeName")
                or meta.get("pedigreeName")
                or (root or {}).get("name")
                or path.stem
            )
            family = Family(slug=root_id, label=str(label).strip())
            index.family_count += 1
            for horse in horses:
                index._add(family, horse)
        return index

    def _add(self, family: Family, horse: dict) -> None:
        nk = str(horse.get("netkeibaId") or "").strip()
        display = horse.get("name") or horse.get("pedigreeName") or horse.get("id")
        if nk:
            self.by_netkeiba_id[nk] = (family, display)
        names = {normalize_name(horse.get(f)) for f in NAME_FIELDS}
        names.discard("")
        for n in names:
            self.by_name.setdefault(n, []).append((family, display, nk))

    def lookup(self, netkeiba_id: str | None, name: str | None) -> Match | None:
        """netkeibaId を優先し、なければ馬名で照合する。

        馬名一致でも、データ側に別の netkeibaId が登録されている馬は同名異馬として扱わない。
        """
        if netkeiba_id and netkeiba_id in self.by_netkeiba_id:
            family, display = self.by_netkeiba_id[netkeiba_id]
            return Match(family, display, "netkeibaId")

        key = normalize_name(name)
        if not key:
            return None
        candidates = [
            (fam, disp)
            for fam, disp, nk in self.by_name.get(key, [])
            if not nk or not netkeiba_id or nk == netkeiba_id
        ]
        families = {fam for fam, _ in candidates}
        if len(families) == 1:
            fam, disp = candidates[0]
            return Match(fam, disp, "name")
        return None
