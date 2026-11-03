import { tv } from 'tailwind-variants'
import { Horse } from '@/types/Horse'
import { formatBreedMark } from '@/lib/breed-mark'
import { filterHighlightRaces } from '@/lib/race-summary'
import HorseLink from './HorseLink'
import HorseNameWithPedigree from './HorseNameWithPedigree'
import { RecordsSummary } from './RecordsSummary'
import { formatSireDisplayName } from '@/lib/origin-country-index'
import { sexBgClass } from '@/lib/ui-theme'

const summary = tv({
  base: 'px-5 py-1',
  variants: {
    sex: sexBgClass,
  },
})

const BaseInfo = ({ horse, linkName }: { horse: Horse; linkName: boolean }): JSX.Element => {
  const breedMark = formatBreedMark(horse.breed)
  const displayName = displayHorseName(horse)
  return (
    <div className="flex flex-wrap items-baseline gap-x-1">
      <span className="inline-flex min-w-0 max-w-full items-baseline gap-x-1">
        {linkName ? (
          <HorseNameWithPedigree horseId={horse.id} displayName={displayName} className="min-w-0 text-base md:text-lg" />
        ) : (
          <span className="text-heading min-w-0 text-base font-bold md:text-lg">{displayName}</span>
        )}
        {breedMark && <span className="text-muted shrink-0 text-xs font-medium">{breedMark}</span>}
      </span>
      <span className="text-sm">
        （{horse.foaled.year}） by <HorseLink name={horse.sire} horseId={horse.sireId} displayName={formatSireDisplayName(horse.sire, horse.sireId)} />
      </span>
    </div>
  )
}

function HorseCard(horse: Horse, linkName = true) {
  return (
    <div className="horse-card relative w-[40rem] text-sm md:text-base">
      <div className="horse-card-panel">
        <HorseDetails horse={horse} linkName={linkName} />
      </div>
    </div>
  )
}

export default HorseCard

const HorseDetails = ({ horse, linkName }: { horse: Horse; linkName: boolean }) => {
  const summarized = filterHighlightRaces(horse.raceResults || [], 3)
  return (
    <div className={`${summary({ sex: horse.sex })}`}>
      <BaseInfo horse={horse} linkName={linkName} />
      {summarized && <RecordsSummary records={summarized} />}
    </div>
  )
}

// 馬名を整形する
// 競走名 / 血統名 (旧名 or 地方名)
export function displayHorseName(horse: Horse): string {
  const base = horse.name && horse.pedigreeName ? `${horse.name} / ${horse.pedigreeName}` : `${horse.name ?? horse.pedigreeName}`
  const display_name = horse.formerName ? `${base} ［${horse.formerName}］` : horse.localName ? `${base} ［${horse.localName}］` : base
  return display_name
}

export { RecordsSummary }
