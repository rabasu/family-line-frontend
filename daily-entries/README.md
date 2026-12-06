# 在来牝系 出走馬まとめ

当日の JRA 出馬表（netkeiba）から在来牝系の出走馬を抽出し、X 投稿用のテキストと画像を出力します。
GitHub Actions（`.github/workflows/zairai-entries.yml`）で毎朝 06:37 JST に実行されます。

## 判定方法

出走馬の血統表（db.netkeiba.com/horse/ped/）から母 → 祖母 → … と遡り、

1. `app/pedigree-traditional/*.json` に登録済みの馬（netkeibaId 優先、なければ馬名で照合）が現れたら **在来牝系**。牝祖はその馬の牝系の牝祖
2. それより先に馬名が英語の馬が現れたら **在来牝系以外**
3. 「不詳」などで辿れなくなったら判定不能（在来牝系以外として扱い、`details.json` に `unknown` と記録）

5代血統表で決まらなければ5代母の血統表を取得して続けます。取得した母系は `.cache/` にキャッシュします。

## 出力（`out/YYYYMMDD/`）

| ファイル | 内容 |
| --- | --- |
| `N_競馬場.png` | 競馬場ごとの画像 |
| `entries.txt` | 全レース（例: `東京1R 3歳未勝利` / `②トウカイテイオー(星友)`） |
| `post.txt` | ポスト本文。重賞のみ、レース名をハッシュタグ化 |
| `details.json` | 全出走馬の判定結果（デバッグ用） |

Actions の実行結果ページの Summary に本文が、Artifacts に画像が出ます。

## ローカル実行

```bash
cd daily-entries
pip install -r requirements.txt
python -m zairai --date 2026-12-06
python -m unittest discover -s tests
```

画像には日本語フォント（Noto Sans CJK など）が必要です。`ZAIRAI_FONT_REGULAR` / `ZAIRAI_FONT_BOLD` でパスを指定できます。
