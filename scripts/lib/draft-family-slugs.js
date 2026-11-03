/**
 * 在来牝系 JSON の metadata.draft === true を収集する。
 * 返す slug は rootHorseId。牝系ごとページ生成・検索・リンクマップから外す。
 * 馬記事（data/horse）の draft は本文だけの非公開で、ここには含めない。
 */

const fs = require('fs')
const path = require('path')

const TRADITIONAL_DIR = path.join(__dirname, '../../app/pedigree-traditional')

/**
 * @returns {Set<string>} draft の rootHorseId
 */
function getDraftFamilySlugs() {
  const drafts = new Set()
  if (!fs.existsSync(TRADITIONAL_DIR)) return drafts

  for (const entry of fs.readdirSync(TRADITIONAL_DIR, { withFileTypes: true })) {
    if (!entry.isFile() || !entry.name.endsWith('.json') || entry.name.includes('.backup')) continue
    const filePath = path.join(TRADITIONAL_DIR, entry.name)
    try {
      const data = JSON.parse(fs.readFileSync(filePath, 'utf8'))
      if (data?.metadata?.isTraditionalFamily !== true) continue
      if (data.metadata.draft !== true) continue
      const rootHorseId = String(data.metadata.rootHorseId || '').trim()
      if (rootHorseId) drafts.add(rootHorseId)
    } catch (error) {
      console.warn(`⚠ Warning: failed to parse ${filePath}: ${error.message}`)
    }
  }

  return drafts
}

module.exports = { getDraftFamilySlugs, TRADITIONAL_DIR }
