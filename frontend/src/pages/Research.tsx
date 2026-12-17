import { useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { api } from '../api'
import { useAsync } from '../hooks'
import { Card, Citation, ErrorBox, PageHeader, Spinner } from '../components/ui'

const pretty = (t: string) => t.replace(/-/g, ' ').replace(/\bhrv\b/, 'HRV')

export default function Research() {
  const [q, setQ] = useState('')
  const [debounced, setDebounced] = useState('')
  const [topic, setTopic] = useState('')
  const [studyType, setStudyType] = useState('')
  const [source, setSource] = useState('')
  const [limit, setLimit] = useState(50)

  useEffect(() => {
    const t = setTimeout(() => setDebounced(q), 250)
    return () => clearTimeout(t)
  }, [q])

  const facets = useAsync(() => api.facets(), [])
  const papers = useAsync(() => api.research({ q: debounced, topic, study_type: studyType, source_type: source, limit }), [debounced, topic, studyType, source, limit])

  return (
    <>
      <PageHeader title="Research Library"
        subtitle={`${facets.data?.total.toLocaleString() ?? '…'} sources: ${facets.data?.peer_reviewed.toLocaleString() ?? '…'} peer-reviewed studies (PubMed meta-analyses, systematic reviews, RCTs and guidelines) and ${facets.data?.expert_protocols ?? '…'} Huberman Lab expert protocols, labelled separately. ${facets.data?.curated ?? '…'} hand-verified sources are cited by your plan.`} />

      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        <Card className="h-fit space-y-5">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, author, finding…"
              className="w-full rounded-lg border border-line bg-panel-2 py-2 pl-9 pr-3 text-sm outline-none focus:border-sleep" />
          </div>
          <div>
            <div className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">Source</div>
            <div className="flex flex-wrap gap-1.5">
              {[['', 'All'], ['peer_reviewed', 'Peer-reviewed'], ['expert_protocol', 'Expert protocols']].map(([v, l]) => (
                <button key={v} onClick={() => setSource(v)}
                  className={`rounded-full px-2.5 py-1 text-xs ${source === v ? 'bg-sleep/20 text-sleep' : 'text-muted hover:text-slate-200'}`}>{l}</button>
              ))}
            </div>
          </div>
          <div>
            <div className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">Topic</div>
            <div className="flex flex-wrap gap-1.5">
              <button onClick={() => setTopic('')} className={`rounded-full px-2.5 py-1 text-xs ${!topic ? 'bg-sleep/20 text-sleep' : 'text-muted hover:text-slate-200'}`}>All</button>
              {facets.data?.topics.map(([t, n]) => (
                <button key={t} onClick={() => setTopic(t === topic ? '' : t)}
                  className={`rounded-full px-2.5 py-1 text-xs capitalize ${topic === t ? 'bg-sleep/20 text-sleep' : 'text-muted hover:text-slate-200'}`}>
                  {pretty(t)} <span className="opacity-60">{n}</span>
                </button>
              ))}
            </div>
          </div>
          <div>
            <div className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">Study type</div>
            <select value={studyType} onChange={(e) => setStudyType(e.target.value)}
              className="w-full rounded-lg border border-line bg-panel-2 px-3 py-2 text-sm outline-none">
              <option value="">All study types</option>
              {facets.data?.study_types.map((s) => <option key={s}>{s}</option>)}
            </select>
          </div>
        </Card>

        <div className="space-y-2">
          {papers.error && <ErrorBox error={papers.error} />}
          {papers.loading && !papers.data ? <Spinner /> : papers.data?.map((p) => <Citation key={p.slug} paper={p} />)}
          {papers.data?.length === 0 && <Card><p className="text-sm text-muted">No studies match these filters.</p></Card>}
          {papers.data && papers.data.length >= limit && (
            <button onClick={() => setLimit((l) => l + 50)} className="w-full rounded-xl border border-line py-2 text-sm text-muted hover:text-slate-200">
              {papers.loading ? 'Loading…' : 'Load more'}
            </button>
          )}
        </div>
      </div>
    </>
  )
}
