/**
 * 馬の解説 MDX は日付付きブログ投稿ではない。
 * pubDate のない RSS を出さない（sitemap の lastModified と同じ判断）。
 */
export default function rss() {
  console.log('RSS skipped: horse articles have no post dates')
}
