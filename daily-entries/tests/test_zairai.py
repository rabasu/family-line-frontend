"""オフラインのテスト（netkeiba にはアクセスしない）。

  cd daily-entries && python -m unittest discover -s tests
"""

from __future__ import annotations

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zairai.classify import Classifier, MaternalLineCache, is_english_name  # noqa: E402
from zairai.family_index import FamilyIndex, normalize_name  # noqa: E402
from zairai.netkeiba import (  # noqa: E402
    Ancestor,
    Race,
    decode,
    parse_maternal_line,
    parse_race_list,
    parse_shutuba,
)
from zairai.output import Entry, RaceResult, circled, full_text, hashtag, post_text  # noqa: E402

INDEX = FamilyIndex.load()


def blood_table(maternal: list[tuple[str | None, str]]) -> str:
    """5代血統表（32行）を作る。maternal は母・祖母・… の (id, name)。他の祖先は外国馬名で埋める。"""
    rows = [[] for _ in range(32)]
    for gen in range(1, 6):
        span = 32 // (2**gen)
        for pos in range(2**gen):
            r = pos * span
            if pos == 2**gen - 1 and gen <= len(maternal):
                hid, name = maternal[gen - 1]
            else:
                hid, name = f"x{gen:02d}{pos:07d}", f"Foreign {gen}-{pos}"
            link = f'<a href="/horse/{hid}/">{name}</a><br>' if hid else f"{name}<br>"
            attr = f' rowspan="{span}"' if span > 1 else ""
            rows[r].append(f'<td{attr} class="b_fml">{link}<span>1990 鹿毛</span></td>')
    body = "".join(f"<tr>{''.join(c)}</tr>" for c in rows)
    return f'<html><body><table class="blood_table detail">{body}</table></body></html>'


class ParserTest(unittest.TestCase):
    def test_race_list(self):
        html = """
        <dl class="RaceList_DataList"><dt><p class="RaceList_DataTitle">5回 <small>東京</small> 2日目</p></dt>
        <dd><ul>
          <li class="RaceList_DataItem"><a href="../race/shutuba.html?race_id=202605050201&rf=race_list">
            <div class="Race_Num"><span>1R</span></div>
            <div class="RaceList_ItemTitle"><span class="ItemTitle">2歳未勝利</span></div></a>
            <a href="../race/movie.html?race_id=202605050201">映像</a></li>
          <li class="RaceList_DataItem"><a href="../race/shutuba.html?race_id=202607050211&rf=race_list">
            <div class="Race_Num"><span>11R</span></div>
            <div class="RaceList_ItemTitle"><span class="ItemTitle">チャンピオンズC</span>
            <span class="Icon_GradeType Icon_GradeType1"></span></div></a></li>
        </ul></dd></dl>"""
        races = parse_race_list(html)
        self.assertEqual([(r.course, r.number, r.title, r.grade) for r in races], [
            ("東京", 1, "2歳未勝利", None),
            ("中京", 11, "チャンピオンズC", "GI"),
        ])
        self.assertTrue(races[1].is_graded)

    def test_shutuba(self):
        html = """<html><head><meta charset="EUC-JP"></head><body>
        <h1 class="RaceName">チャンピオンズC<span class="Icon_GradeType Icon_GradeType1"></span></h1>
        <table class="Shutuba_Table"><tr class="HorseList" id="tr_1">
          <td class="Waku1 Txt_C"><span>1</span></td><td class="Umaban1 Txt_C">1</td><td></td>
          <td class="HorseInfo"><span class="HorseName"><a href="https://db.netkeiba.com/horse/2020101234" title="テストホース">テストホース</a></span></td></tr>
        <tr class="HorseList Cancel"><td class="Umaban2 Txt_C">2</td>
          <td class="HorseInfo"><span class="HorseName"><a href="https://db.netkeiba.com/horse/2020101235">トリケシ</a></span></td></tr>
        <tr class="HorseList"><td class="Umaban3 Txt_C"></td>
          <td class="HorseInfo"><span class="HorseName"><a href="https://db.netkeiba.com/horse/2020101236">ワクマダ</a></span></td></tr>
        </table></body></html>"""
        sh = parse_shutuba(decode(html.encode("euc-jp")))
        self.assertEqual(sh.race_name, "チャンピオンズC")
        self.assertEqual(sh.grade, "GI")
        self.assertEqual([(r.umaban, r.name, r.horse_id) for r in sh.runners], [
            (1, "テストホース", "2020101234"),
            (None, "ワクマダ", "2020101236"),
        ])

    def test_maternal_line(self):
        line = parse_maternal_line(blood_table([
            ("1982102716", "トウカイナチュラル"),
            ("1977100733", "トウカイミドリ"),
            ("1955101690", "トウカイクイン"),
            ("000a0033e0", "トツプリユウ"),
            (None, "不詳"),
        ]))
        self.assertEqual([a.name for a in line], ["トウカイナチュラル", "トウカイミドリ", "トウカイクイン", "トツプリユウ", "不詳"])
        self.assertEqual(line[0].horse_id, "1982102716")
        self.assertIsNone(line[4].horse_id)


class FakeNetkeiba:
    def __init__(self, lines: dict[str, list[tuple[str | None, str]]]):
        self.lines = lines
        self.calls: list[str] = []

    def __call__(self, horse_id: str) -> list[Ancestor]:
        self.calls.append(horse_id)
        return [Ancestor(i, n) for i, n in self.lines[horse_id]]


class ClassifyTest(unittest.TestCase):
    def test_index(self):
        self.assertGreater(INDEX.family_count, 100)
        self.assertEqual(INDEX.lookup("1982102716", None).family.label, "星友")
        # 名前だけでも引ける
        self.assertEqual(INDEX.lookup(None, "トウカイナチュラル").family.label, "星友")
        # 同名でも netkeibaId が違えば別馬
        self.assertIsNone(INDEX.lookup("2099999999", "トウカイナチュラル"))
        self.assertEqual(normalize_name("トウカイナチュラル(JPN)"), "トウカイナチュラル")

    def test_english(self):
        self.assertTrue(is_english_name("Colna"))
        self.assertFalse(is_english_name("星友"))
        self.assertFalse(is_english_name("トウカイナチュラル"))

    def test_zairai_via_dam(self):
        fake = FakeNetkeiba({"1988101025": [("1982102716", "トウカイナチュラル"), ("1977100733", "トウカイミドリ")]})
        v = Classifier(INDEX, fake).classify("1988101025")
        self.assertEqual(v.status, "zairai")
        self.assertEqual(v.match.family.label, "星友")
        self.assertEqual(v.generations, 1)

    def test_walks_beyond_five_generations(self):
        # 5代目までデータ未登録の和名馬 → 5代目の血統表を取りに行き、そこで登録馬に当たる
        unknown = [(f"20{i:08d}", f"ミトウロク{i}") for i in range(5)]
        fake = FakeNetkeiba({
            "runner": unknown,
            unknown[-1][0]: [("1982102716", "トウカイナチュラル")],
        })
        v = Classifier(INDEX, fake).classify("runner")
        self.assertEqual(v.status, "zairai")
        self.assertEqual(v.generations, 6)
        self.assertEqual(fake.calls, ["runner", unknown[-1][0]])

    def test_foreign_before_registered(self):
        fake = FakeNetkeiba({"r": [("a", "ニホンメイ"), ("b", "Some Mare"), ("1982102716", "トウカイナチュラル")]})
        v = Classifier(INDEX, fake).classify("r")
        self.assertEqual(v.status, "foreign")
        self.assertEqual(v.decided_by.name, "Some Mare")

    def test_unknown(self):
        fake = FakeNetkeiba({"r": [("a", "ニホンメイ"), (None, "不詳")]})
        self.assertEqual(Classifier(INDEX, fake).classify("r").status, "unknown")

    def test_cache_reuses_dam_lines(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "c.json"
            line = [(f"20{i:08d}", f"ミトウロク{i}") for i in range(4)] + [("1982102716", "トウカイナチュラル")]
            fake = FakeNetkeiba({"r1": line})
            cache = MaternalLineCache(path)
            Classifier(INDEX, fake, cache).classify("r1")
            cache.save()
            # 兄弟馬の母（r1 の母）の母系はキャッシュ済み
            cache2 = MaternalLineCache(path)
            fake2 = FakeNetkeiba({"r2": [line[0]]})
            v = Classifier(INDEX, fake2, cache2).classify("r2")
            self.assertEqual(v.status, "zairai")
            self.assertEqual(fake2.calls, ["r2"])


class BlockTest(unittest.TestCase):
    def test_stops_after_repeated_403(self):
        from unittest import mock

        from zairai.netkeiba import BlockedError, NetkeibaClient

        client = NetkeibaClient(interval=0)
        res = mock.Mock(status_code=403)
        with mock.patch.object(client.session, "get", return_value=res) as get:
            for _ in range(3):
                with self.assertRaises(RuntimeError):
                    client.get("https://db.netkeiba.com/horse/ped/1/")
            with self.assertRaises(BlockedError):
                client.get("https://db.netkeiba.com/horse/ped/2/")
            self.assertEqual(get.call_count, 3)


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.date = dt.date(2026, 12, 6)
        g1 = Race("202607050211", "中京", 11, "チャンピオンズC", "GI", race_name="チャンピオンズC")
        maiden = Race("202605050201", "東京", 1, "2歳未勝利")
        empty = Race("202605050202", "東京", 2, "2歳新馬")
        self.results = [
            RaceResult(g1, [Entry(5, "テストホース", "星友")]),
            RaceResult(maiden, [Entry(2, "トウカイテイオー", "星友")]),
            RaceResult(empty, []),
        ]

    def test_circled(self):
        self.assertEqual(circled(2), "②")
        self.assertEqual(circled(18), "⑱")

    def test_full_text(self):
        text = full_text(self.date, self.results)
        self.assertIn("■東京\n東京1R 2歳未勝利\n②トウカイテイオー(星友)", text)
        self.assertNotIn("2歳新馬", text)
        self.assertLess(text.index("■東京"), text.index("■中京"))

    def test_post_text(self):
        post = post_text(self.date, self.results)
        self.assertEqual(post, "【12/6 在来牝系の重賞出走馬】\n中京11R #チャンピオンズC\n⑤テストホース(星友)\n")
        self.assertEqual(post_text(self.date, self.results[1:]), "")
        self.assertEqual(hashtag("京王杯2歳S"), "#京王杯2歳S")
        self.assertEqual(hashtag("カペラS・ステークス"), "#カペラSステークス")

    def test_render(self):
        from zairai.render import render_course

        with tempfile.TemporaryDirectory() as d:
            p = render_course(self.date, "東京", [self.results[1]], Path(d) / "t.png")
            self.assertTrue(p.exists())


if __name__ == "__main__":
    unittest.main()
