import { CheckCircle2, Cpu } from 'lucide-react'
import { evidenceApi } from '../api'
import { useAsync } from '../hooks'
import { Card, CardTitle, ErrorBox, PageHeader, Spinner } from '../components/ui'
import { ConceptCard } from '../components/Evidence'

function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl bg-panel-2 p-3">
      <div className="text-[11px] text-muted">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
      {hint && <div className="text-[11px] text-muted">{hint}</div>}
    </div>
  )
}

export default function EvidenceEngine() {
  const { data, error, loading } = useAsync(() => evidenceApi.overview(), [])
  if (error) return <ErrorBox error={error} />
  if (loading || !data) return <Spinner />
  const e = data.engine
  const pct = (v: number) => `${Math.round(v * 100)}%`
  return (
    <>
      <PageHeader title="Evidence Engine"
        subtitle="Reads the research library, extracts what each study found, and grades the evidence behind every recommendation. Precision first: uncertain claims are discarded, not guessed." />
      {!e ? (
        <Card><p className="text-sm text-muted">The engine has not been built yet. Run <code>uv run python -m app.evidence_engine</code>.</p></Card>
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-[1.2fr_1fr]">
            <Card>
              <CardTitle title="How it works" right={<Cpu className="h-4 w-4 text-sleep" />} />
              <ol className="list-inside list-decimal space-y-1.5 text-sm text-slate-300">
                <li>Reads only the results and conclusions of {e.papers.toLocaleString()} peer-reviewed papers. Retracted papers are excluded.</li>
                <li>Keeps sentences that name a behaviour <i>and</i> a health outcome ({e.candidates.toLocaleString()} candidates).</li>
                <li>Transparent rules label the effect (improves, worsens, no effect) when the wording is unambiguous ({e.weak_labels} labelled).</li>
                <li>A {e.classifier.model} classifier learns from those labels. A claim is kept only if the rules and the model agree with ≥{pct(e.classifier.accept_threshold)} confidence ({e.claims} claims).</li>
                <li>Each claim is weighted by study design, sample size, citation impact (NIH iCite) and recency, then graded per recommendation.</li>
              </ol>
            </Card>
            <Card>
              <CardTitle title="Measured accuracy" right={<CheckCircle2 className="h-4 w-4 text-emerald-400" />} />
              <div className="grid grid-cols-2 gap-2">
                <Metric label="Hand-checked precision" value={pct(e.hand_validation.latest_precision)}
                  hint={`latest audit: ${e.hand_validation.rounds[e.hand_validation.rounds.length - 1]?.correct}/${e.hand_validation.rounds[e.hand_validation.rounds.length - 1]?.reviewed} claims`} />
                <Metric label="Classifier vs rules (5-fold CV)" value={pct(e.classifier.cv_agreement_with_rules)}
                  hint={`majority baseline ${pct(e.classifier.majority_baseline)}`} />
                <Metric label="Claims accepted" value={pct(e.classifier.accepted_share)} hint="the rest were discarded as uncertain" />
                <Metric label="Audit rounds" value={String(e.hand_validation.rounds.length)} hint="40 random claims each" />
              </div>
              <p className="mt-3 text-[11px] leading-relaxed text-muted">{e.hand_validation.method} Remaining error types: {e.hand_validation.remaining_error_types.join('; ')}.</p>
            </Card>
          </div>

          <h2 className="mb-3 mt-8 text-lg font-semibold">Evidence grades</h2>
          <p className="mb-3 text-sm text-muted">
            A = consistent support across 10+ findings including 3+ meta-analyses/reviews · B = mostly supportive · C = supportive but limited ·
            Mixed = studies disagree · Insufficient = too few extracted findings to judge (not evidence of no effect).
          </p>
          <div className="grid gap-3 lg:grid-cols-2">
            {data.concepts.map((s) => <ConceptCard key={s.concept} s={s} />)}
          </div>

          <h2 className="mb-3 mt-8 text-lg font-semibold">Themes the model found in the library</h2>
          <div className="flex flex-wrap gap-2">
            {e.themes.map((t, i) => (
              <span key={i} className="rounded-lg border border-line px-2.5 py-1 text-xs text-slate-300">{t.slice(0, 4).join(' · ')}</span>
            ))}
          </div>
        </>
      )}
    </>
  )
}
