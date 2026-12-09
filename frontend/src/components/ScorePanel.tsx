import type { JobScore, Verdict } from '../api/scoreTypes'
import { VERDICT_LABELS } from '../api/scoreTypes'
import { cn } from '../lib/cn'

const VERDICT_COLORS: Record<Verdict, string> = {
  strong: 'text-success border-success/40',
  good: 'text-accent border-accent/40',
  weak: 'text-warning border-warning/40',
  no: 'text-danger border-danger/40',
}

function verdictFor(score: number): Verdict {
  return score >= 85 ? 'strong' : score >= 65 ? 'good' : score >= 40 ? 'weak' : 'no'
}

export function ScoreBadge({ score, finalScore }: { score: JobScore; finalScore: number }) {
  const verdict = score.ai?.verdict ?? verdictFor(finalScore)
  return (
    <div
      className={cn(
        'flex w-28 flex-shrink-0 flex-col items-center rounded-[14px] border px-2 py-3 text-center',
        VERDICT_COLORS[verdict],
      )}
    >
      <span className="font-mono text-[26px] font-medium leading-none tabular-nums tracking-[-0.02em]">
        {finalScore}
      </span>
      <span className="mt-1.5 font-mono text-[10px] uppercase tracking-[0.1em]">{VERDICT_LABELS[verdict]}</span>
      <span className="mt-1 font-mono text-[10px] uppercase tracking-[0.1em] text-muted">
        {score.ai ? 'IA' : 'estimativa'}
      </span>
    </div>
  )
}

export function ScoreDetails({ score }: { score: JobScore }) {
  const ai = score.ai
  if (!ai) {
    return score.quickReasons.length ? (
      <p className="mt-3 text-sm text-muted">{score.quickReasons.join(' · ')}</p>
    ) : null
  }
  return (
    <div className="mt-4 rounded-xl border border-line-soft bg-bg/40 p-4">
      <p className="text-sm text-ink">{ai.summary}</p>
      {score.descriptionMissing && (
        <p className="mt-1 text-xs text-warning">
          Sem a descrição completa: a nota se baseia só no título. Use "Reavaliar" pra tentar buscar de novo.
        </p>
      )}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {ai.matches.length > 0 && (
          <ul className="flex flex-col gap-1 text-sm text-ink-soft">
            {ai.matches.map((item) => (
              <li key={item} className="grid grid-cols-[16px_1fr] gap-1">
                <span className="font-mono text-success">+</span>
                {item}
              </li>
            ))}
          </ul>
        )}
        {ai.gaps.length > 0 && (
          <ul className="flex flex-col gap-1 text-sm text-ink-soft">
            {ai.gaps.map((item) => (
              <li key={item} className="grid grid-cols-[16px_1fr] gap-1">
                <span className="font-mono text-danger">−</span>
                {item}
              </li>
            ))}
          </ul>
        )}
      </div>
      {ai.dealBreakersFound.length > 0 && (
        <p className="mt-3 text-sm text-danger">Contém o que você não aceita: {ai.dealBreakersFound.join(', ')}</p>
      )}
    </div>
  )
}
