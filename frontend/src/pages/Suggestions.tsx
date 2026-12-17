import { useState } from 'react'
import { ChevronDown, FlaskConical } from 'lucide-react'
import type { Suggestion } from '../api'
import { Badge, Card, Citation, PageHeader } from '../components/ui'

export const PRIORITY_COLOR: Record<string, string> = { high: '#f87171', medium: '#fbbf24', low: '#2dd4bf' }

function SuggestionCard({ tip }: { tip: Suggestion }) {
  const [open, setOpen] = useState(tip.priority === 'high')
  return (
    <Card className="p-0">
      <button onClick={() => setOpen(!open)} className="flex w-full items-start gap-4 p-5 text-left">
        <div className="mt-1 h-10 w-1 shrink-0 rounded-full" style={{ background: PRIORITY_COLOR[tip.priority] }} />
        <div className="flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <Badge color={PRIORITY_COLOR[tip.priority]}>{tip.priority} priority</Badge>
            <Badge>{tip.category}</Badge>
            <span className="text-[11px] text-muted">{tip.references.length} {tip.references.length === 1 ? 'study' : 'studies'}</span>
          </div>
          <h3 className="text-base font-semibold">{tip.title}</h3>
          <p className="mt-1 text-sm leading-relaxed text-slate-300">{tip.detail}</p>
        </div>
        <ChevronDown className={`mt-1 h-4 w-4 shrink-0 text-muted transition ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="space-y-3 border-t border-line px-5 py-4">
          <div className="flex items-start gap-2 rounded-xl bg-panel-2 p-3 text-sm">
            <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-readiness" />
            <div><span className="text-muted">Your data: </span>{tip.evidence}</div>
          </div>
          <div className="text-xs font-medium uppercase tracking-wider text-muted">Scientific evidence</div>
          <div className="grid gap-2 lg:grid-cols-2">
            {tip.references.map((p) => <Citation key={p.slug} paper={p} />)}
          </div>
        </div>
      )}
    </Card>
  )
}

export default function Suggestions({ tips }: { tips: Suggestion[] }) {
  const categories = ['All', ...new Set(tips.map((t) => t.category))]
  const [cat, setCat] = useState('All')
  const shown = cat === 'All' ? tips : tips.filter((t) => t.category === cat)
  return (
    <>
      <PageHeader title="Suggestions"
        subtitle="Personal recommendations that combine your Oura data with peer-reviewed research. General wellness guidance, not medical advice." />
      <div className="mb-4 flex flex-wrap gap-2">
        {categories.map((c) => (
          <button key={c} onClick={() => setCat(c)}
            className={`rounded-full border px-3 py-1 text-xs transition ${cat === c ? 'border-sleep bg-sleep/15 text-sleep' : 'border-line text-muted hover:text-slate-200'}`}>
            {c}
          </button>
        ))}
      </div>
      <div className="space-y-3">
        {shown.map((t) => <SuggestionCard key={t.title} tip={t} />)}
        {shown.length === 0 && <Card><p className="text-sm text-muted">No suggestions right now. Your metrics are on track.</p></Card>}
      </div>
    </>
  )
}
