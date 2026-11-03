/**
 * 馬の解説記事（data/horse）。本文は HorseMarkdown（[[馬名]] → 馬リンク）。
 */
import fs from 'fs'
import path from 'path'
import matter from 'gray-matter'

const HORSE_DIR = path.join(process.cwd(), 'data', 'horse')

/** 旧ブログ JSX の残骸を Markdown に落とす */
export function normalizeFamilyMarkdown(source: string): string {
  return source
    .replace(/<ProfileTable\b[^>]*\/?>/g, '')
    .replace(/<FamilyTree\b[^>]*\/?>/g, '')
    .replace(/<HL\s+name=['"]([^'"]+)['"]\s*\/>/g, '[[$1]]')
    .replace(/<(?:GlossaryLink|GL)\b[^>]*\/?>/g, '')
    .replace(/^\s*## 概要\s*\n+/, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

export type HorseArticle = {
  slug: string
  summary?: string
  draft: boolean
  markdown: string
}

export function loadHorseArticle(slug: string): HorseArticle | null {
  const candidates = [path.join(HORSE_DIR, `${slug}.mdx`), path.join(HORSE_DIR, `${slug}.md`)]
  const filePath = candidates.find((candidate) => fs.existsSync(candidate))
  if (!filePath) return null

  const raw = fs.readFileSync(filePath, 'utf8')
  const { data, content } = matter(raw)
  if (data.draft === true && process.env.NODE_ENV === 'production') return null

  return {
    slug,
    summary: typeof data.summary === 'string' && data.summary.trim() ? data.summary : undefined,
    draft: data.draft === true,
    markdown: normalizeFamilyMarkdown(content),
  }
}
