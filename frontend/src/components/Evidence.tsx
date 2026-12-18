import { ExternalLink } from 'lucide-react'
import type { ConceptSummary, TopPaper } from '../api'
import { Badge } from './ui'

export const GRADE_COLOR: Record<string, string> = {
  A: '#34d399', B: '#2dd4bf', C: '#fbbf24', Mixed: '#f87171', Insufficient: '#64748b',
}

export function GradeBadge({ grade }: { grade: string }) {
  const label = grade === 'A' || grade === 'B' || grade === 'C' ? `Grade ${grade}` : grade
  return <Badge color={GRADE_COLOR[grade]}>{label}</Badge>
}

export function ConsensusBar({ s }: { s: ConceptSummary }) {
  const seg = [
    { v: s.support_share ?? 0, c: '#34d399', l: 'support' },
    { v: s.null_share ?? 0, c: '#64748b', l: 'no effect' },
    { v: s.contrary_share ?? 0, c: '#f87171', l: 'contrary' },
  ]
  return (
    <div>
      <div className="flex h-2 overflow-hidden rounded-full bg-line">
        {seg.map((x) => <div key={x.l} style={{ width: `${x.v * 100}%`, background: x.c }} />)}
      </div>
      <div className="mt-1 flex gap-3 text-[11px] text-muted">
        {seg.map((x) => <span key={x.l}>{Math.round(x.v * 100)}% {x.l}</span>)}
      </div>
    </div>
  )
}

export function ConceptCard({ s, compact = false }: { s: ConceptSummary; compact?: boolean }) {
  const top = s.top_supporting[0]
  return (
    <div className="rounded-xl border border-line bg-panel-2/50 p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">{s.label}</span>
        <GradeBadge grade={s.grade} />
        <span className="text-[11px] text-muted">
          {s.claims} findings from {s.papers} papers · {s.strong_supporting_reviews} supporting meta-analyses/reviews
        </span>
      </div>
      <ConsensusBar s={s} />
      {!compact && top && (
        <p className="mt-2 text-xs leading-relaxed text-slate-300">
          “{top.sentence.length > 240 ? top.sentence.slice(0, 240) + '…' : top.sentence}”{' '}
          <a href={top.url ?? '#'} target="_blank" rel="noreferrer" className="text-sleep hover:underline">
            {top.authors.split(',')[0]} et al. {top.year}, {top.study_type}
          </a>
        </p>
      )}
    </div>
  )
}

export function TopPapers({ papers }: { papers: TopPaper[] }) {
  return (
    <ul className="space-y-1.5">
      {papers.map((p) => (
        <li key={p.pmid ?? p.title} className="flex items-start gap-2 text-sm">
          <span className="mt-0.5 shrink-0 rounded bg-panel-2 px-1.5 font-mono text-[11px] text-readiness" title="Evidence quality score">
            {p.quality.toFixed(1)}
          </span>
          <a href={p.url ?? '#'} target="_blank" rel="noreferrer" className="group min-w-0 flex-1 hover:text-sleep">
            {p.title}
            <span className="ml-1 text-xs text-muted">
              ({p.year}, {p.design}{p.rcr != null ? `, RCR ${p.rcr.toFixed(1)}` : ''})
            </span>
            <ExternalLink className="ml-1 inline h-3 w-3 opacity-40 group-hover:opacity-100" />
            {p.sentence && (
              <span className="mt-0.5 block text-xs leading-relaxed text-slate-400">
                Found: “{p.sentence.length > 260 ? p.sentence.slice(0, 260) + '…' : p.sentence}”
              </span>
            )}
          </a>
        </li>
      ))}
    </ul>
  )
}
