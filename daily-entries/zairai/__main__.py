"""当日の JRA 出走馬から在来牝系の馬を抽出し、テキストと画像を出力する。

使い方:
  python -m zairai                       # 今日（JST）
  python -m zairai --date 2026-12-06
  python -m zairai --out out --cache .cache/maternal_lines.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import sys
from pathlib import Path

from .classify import Classifier, MaternalLineCache
from .family_index import FamilyIndex
from .netkeiba import BlockedError, NetkeibaClient
from .output import Entry, RaceResult, by_course, full_text, post_text, x_weighted_length
from .render import render_course

log = logging.getLogger("zairai")
JST = dt.timezone(dt.timedelta(hours=9))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--date", help="対象日 YYYY-MM-DD または YYYYMMDD（既定: 今日 JST）")
    p.add_argument("--out", default="out", help="出力先ディレクトリ（その下に日付ディレクトリを作る）")
    p.add_argument("--cache", default=".cache/maternal_lines.json", help="母系キャッシュ JSON")
    p.add_argument("--interval", type=float, default=1.0, help="netkeiba へのリクエスト間隔（秒）")
    p.add_argument("--no-image", action="store_true", help="画像を出力しない")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


def parse_date(s: str | None) -> dt.date:
    if not s:
        return dt.datetime.now(JST).date()
    s = s.replace("-", "").replace("/", "")
    return dt.datetime.strptime(s, "%Y%m%d").date()


def run(args: argparse.Namespace) -> int:
    date = parse_date(args.date)
    out_dir = Path(args.out) / date.strftime("%Y%m%d")
    out_dir.mkdir(parents=True, exist_ok=True)

    index = FamilyIndex.load()
    log.info("在来牝系データ: %d 牝系 / netkeibaId %d 頭", index.family_count, len(index.by_netkeiba_id))

    client = NetkeibaClient(interval=args.interval)
    cache = MaternalLineCache(Path(args.cache))
    classifier = Classifier(index, client.maternal_line, cache)

    races = client.race_list(date.strftime("%Y%m%d"))
    log.info("%s: %d レース", date, len(races))

    results: list[RaceResult] = []
    details: list[dict] = []
    failures = 0
    try:
        for race in races:
            try:
                sh = client.shutuba(race.race_id)
            except BlockedError:
                raise
            except RuntimeError as e:
                log.error("%s: %s", race.race_id, e)
                failures += 1
                continue
            race.race_name = sh.race_name or race.title
            race.grade = race.grade or sh.grade
            result = RaceResult(race)
            for runner in sh.runners:
                if not runner.horse_id:
                    continue
                try:
                    v = classifier.classify(runner.horse_id)
                except BlockedError:
                    raise
                except RuntimeError as e:
                    log.error("%s %s: %s", race.race_id, runner.name, e)
                    failures += 1
                    continue
                details.append(
                    {
                        "race_id": race.race_id,
                        "umaban": runner.umaban,
                        "name": runner.name,
                        "horse_id": runner.horse_id,
                        "status": v.status,
                        "family": v.match.family.label if v.match else None,
                        "decided_by": v.decided_by.name if v.decided_by else None,
                        "generations": v.generations,
                    }
                )
                if v.status == "zairai" and v.match:
                    result.entries.append(
                        Entry(runner.umaban, runner.name, v.match.family.label, runner.horse_id)
                    )
            result.entries.sort(key=lambda e: (e.umaban is None, e.umaban or 0))
            results.append(result)
            log.info("%s %d頭中 在来%d頭", result.label, len(sh.runners), len(result.entries))
    finally:
        cache.save()

    text = full_text(date, results)
    post = post_text(date, results)
    (out_dir / "entries.txt").write_text(text, encoding="utf-8")
    (out_dir / "post.txt").write_text(post, encoding="utf-8")
    (out_dir / "details.json").write_text(
        json.dumps({"date": date.isoformat(), "runners": details}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    images: list[Path] = []
    if not args.no_image:
        for i, (course, course_races) in enumerate(by_course(results).items(), start=1):
            images.append(render_course(date, course, course_races, out_dir / f"{i}_{course}.png"))

    print(text)
    print("----- ポスト本文 -----")
    print(post or "（重賞の在来牝系出走なし）")
    length = x_weighted_length(post)
    if length > 280:
        log.warning("ポスト本文が X の上限を超えています（%d/280）", length)

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"## {date} 在来牝系出走馬\n\n")
            fh.write(
                f"### ポスト本文（{length}/280）\n\n```\n{post}```\n\n"
                if post
                else "### ポスト本文\n\n重賞の在来牝系出走なし\n\n"
            )
            fh.write(f"### 全レース\n\n```\n{text}```\n\n")
            fh.write(f"画像: {', '.join(p.name for p in images) or 'なし'}（Artifacts からダウンロード）\n")

    if races and failures:
        log.warning("取得失敗 %d 件", failures)
    # レース一覧は取れたのに出馬表がひとつも取れなかったら失敗扱い
    if races and not results:
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )
    try:
        return run(args)
    except BlockedError as e:
        log.error("%s。この実行環境の IP が netkeiba に拒否されている可能性があります", e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
