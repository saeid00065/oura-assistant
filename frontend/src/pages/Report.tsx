import { useState } from 'react'
import { ArrowRight, BrainCircuit, CheckCircle2, ChevronDown, FlaskConical, Target, TrendingDown, TrendingUp } from 'lucide-react'
import type { Finding, PlanItem, Report as ReportData } from '../api'
import { clock, hoursMin, longDate, num } from '../format'
import { Badge, Card, Citation } from '../components/ui'
import { ConceptCard, TopPapers } from '../components/Evidence'

const STATUS = {
  good: { color: '#34d399', label: 'On target' },
  watch: { color: '#fbbf24', label: 'Close' },
  bad: { color: '#f87171', label: 'Off target' },
}
const CONFIDENCE_COLOR = { high: '#34d399', medium: '#fbbf24', low: '#94a3b8' }

function pText(p: number | null): string {
  if (p == null) return ''
  return p < 0.001 ? 'p < 0.001' : `p = ${p.toFixed(3)}`
}

function cmpValue(v: number | null, unit: string): string {
  if (v == null) return '–'
  if (unit === 'clock') return clock(v)
  if (unit === 'hours') return hoursMin(v)
  return `${num(v)} ${unit}`
}

function SectionTitle({ n, title, subtitle }: { n: number; title: string; subtitle?: string }) {
  return (
    <div className="mb-4 mt-10 flex items-baseline gap-3">
      <span className="font-mono text-xs text-muted">{String(n).padStart(2, '0')}</span>
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        {subtitle && <p className="text-sm text-muted">{subtitle}</p>}
      </div>
    </div>
  )
}

function PlanCard({ item }: { item: PlanItem }) {
  const [open, setOpen] = useState(item.rank === 1)
  return (
    <Card className={`p-0 ${item.rank === 1 ? 'border-readiness/50' : ''}`}>
      <button onClick={() => setOpen(!open)} className="flex w-full items-start gap-4 p-5 text-left">
        <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${item.rank === 1 ? 'bg-readiness text-slate-900' : 'bg-panel-2 text-slate-300'}`}>
          {item.rank}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-base font-semibold">{item.title}</h3>
          <div className="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
            <div><span className="text-muted">Now: </span>{item.current}</div>
            <div><span className="text-muted">Target: </span>{item.target}</div>
            <div className="text-readiness">{item.expected}</div>
          </div>
        </div>
        <ChevronDown className={`mt-1 h-4 w-4 shrink-0 text-muted transition ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="space-y-4 border-t border-line px-5 py-4 pl-[4.25rem]">
          <div>
            <div className="mb-1 text-xs font-medium uppercase tracking-wider text-muted">Why: your data</div>
            <p className="text-sm leading-relaxed text-slate-300">{item.why}</p>
          </div>
          <div>
            <div className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">How to do it</div>
            <ul className="space-y-1.5">
              {item.steps.map((s) => (
                <li key={s} className="flex gap-2 text-sm"><ArrowRight className="mt-0.5 h-4 w-4 shrink-0 text-readiness" />{s}</li>
              ))}
            </ul>
          </div>
          <div className="text-sm"><span className="text-muted">Track it: </span>{item.measure}</div>
          {(item.literature?.length || item.top_papers?.length) ? (
            <div className="space-y-3 rounded-xl border border-line p-3">
              <div className="text-xs font-medium uppercase tracking-wider text-muted">What the research says (evidence engine)</div>
              {item.literature?.map((s) => <ConceptCard key={s.concept} s={s} />)}
              {item.top_papers && item.top_papers.length > 0 && (
                <div>
                  <div className="mb-1.5 text-xs text-muted">Strongest studies behind this advice, with what each one found (quality = design × sample size × citation impact × recency)</div>
                  <TopPapers papers={item.top_papers} />
                </div>
              )}
            </div>
          ) : null}
          {item.references.length > 0 && (
            <div className="grid gap-2 lg:grid-cols-2">
              {item.references.map((p) => <Citation key={p.slug} paper={p} compact />)}
            </div>
          )}
        </div>
      )}
    </Card>
  )
}

function FindingCard({ f }: { f: Finding }) {
  const c = f.comparison
  return (
    <Card>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Badge>{f.category}</Badge>
        <Badge color={CONFIDENCE_COLOR[f.confidence]}>{f.confidence} confidence</Badge>
        <span className="text-[11px] text-muted">{pText(f.p_value)}{f.effect_size != null && ` · effect size d = ${Math.abs(f.effect_size).toFixed(2)}`}</span>
      </div>
      <h3 className="font-semibold">{f.title}</h3>
      <p className="mt-1 text-sm leading-relaxed text-slate-300">{f.summary}</p>
      {c && (
        <div className="mt-4 grid grid-cols-2 gap-3">
          {[[c.label_a, c.value_a, c.n_a], [c.label_b, c.value_b, c.n_b]].map(([label, value, n], i) => (
            <div key={i} className="rounded-xl bg-panel-2 p-3">
              <div className="text-xs text-muted">{label as string}</div>
              <div className="mt-1 text-xl font-semibold">{cmpValue(value as number, c.unit)}</div>
              <div className="text-[11px] text-muted">{n as number} days</div>
            </div>
          ))}
        </div>
      )}
      {f.profile && (
        <table className="mt-4 w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th className="pb-2 font-normal"></th><th className="pb-2 font-normal">Best days</th><th className="pb-2 font-normal">Worst days</th></tr></thead>
          <tbody>
            {f.profile.map((r) => {
              const fmt = (v: number | null) => r.format === 'clock' ? clock(v) : r.format === 'hours' ? hoursMin(v) : num(v)
              return (
                <tr key={r.label} className="border-t border-line">
                  <td className="py-1.5 text-muted">{r.label}</td>
                  <td className="text-emerald-300">{fmt(r.best)}</td>
                  <td className="text-rose-300">{fmt(r.worst)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
      {f.by_night && <WeekBars nights={f.by_night} />}
      {f.references.length > 0 && (
        <div className="mt-4 border-t border-line pt-3">
          <div className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">What the research says</div>
          <div className="space-y-2">
            {f.references.map((p) => <Citation key={p.slug} paper={p} compact />)}
          </div>
        </div>
      )}
    </Card>
  )
}

function WeekBars({ nights }: { nights: { night: string; hours: number | null }[] }) {
  const max = Math.max(9, ...nights.map((n) => n.hours ?? 0))
  return (
    <div className="mt-4 space-y-1">
      {nights.map((n) => (
        <div key={n.night} className="flex items-center gap-2 text-xs">
          <span className="w-20 shrink-0 text-muted">{n.night} night</span>
          <div className="h-3 flex-1 rounded bg-panel-2">
            <div className="h-3 rounded" style={{ width: `${((n.hours ?? 0) / max) * 100}%`,
              background: (n.hours ?? 0) >= 7 ? '#34d399' : (n.hours ?? 0) >= 6 ? '#fbbf24' : '#f87171' }} />
          </div>
          <span className="w-14 shrink-0 text-right">{hoursMin(n.hours)}</span>
        </div>
      ))}
    </div>
  )
}

export default function Report({ report }: { report: ReportData }) {
  const exp = report.experiment
  return (
    <div className="mx-auto max-w-5xl">
      <div className="text-xs uppercase tracking-wider text-muted">
        Personal analysis · {report.period.days} days of data · {report.period.first_day} → {report.period.last_day}
      </div>
      <h1 className="mt-2 text-3xl font-semibold leading-tight tracking-tight">{report.headline}</h1>

      <SectionTitle n={1} title="Where you stand" subtitle="Last 14 days compared with research-based targets and your own baseline" />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {report.scorecard.map((s) => (
          <div key={s.label} className="rounded-2xl border border-line bg-panel p-4">
            <div className="flex items-center justify-between">
              <span className="text-sm text-muted">{s.label}</span>
              <span className="flex items-center gap-1.5 text-xs" style={{ color: STATUS[s.status].color }}>
                <span className="h-2 w-2 rounded-full" style={{ background: STATUS[s.status].color }} />{STATUS[s.status].label}
              </span>
            </div>
            <div className="mt-1 text-2xl font-semibold">{s.value}</div>
            <div className="text-xs text-muted">Target {s.target}</div>
          </div>
        ))}
      </div>

      {report.trends.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {report.trends.map((t) => (
            <span key={t.metric} className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs ${t.improving ? 'border-emerald-500/30 text-emerald-300' : 'border-rose-500/30 text-rose-300'}`}>
              {t.improving ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}
              {t.label} {t.change} vs previous 30 days
            </span>
          ))}
        </div>
      )}

      <SectionTitle n={2} title="Your action plan" subtitle="Ranked by the improvement your own data predicts. Start with #1." />
      <div className="space-y-3">
        {report.plan.map((p) => <PlanCard key={p.id} item={p} />)}
        {report.plan.length === 0 && <Card><p className="text-sm text-muted">Your key habits are on target.</p></Card>}
      </div>

      {exp && (
        <>
          <SectionTitle n={3} title="Your 14-day experiment" subtitle="Test the top change properly before adding the next one" />
          <Card className="border-sleep/40">
            <div className="flex items-start gap-3">
              <FlaskConical className="mt-0.5 h-5 w-5 shrink-0 text-sleep" />
              <div className="flex-1 space-y-3 text-sm">
                <h3 className="text-base font-semibold">{exp.title}</h3>
                <p><span className="text-muted">Rule: </span>{exp.rule}</p>
                <div>
                  <div className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">Your baseline (last 14 days)</div>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                    {[['Sleep score', num(exp.baseline.sleep_score)], ['Readiness', num(exp.baseline.readiness_score)],
                      ['Total sleep', hoursMin(exp.baseline.total_sleep_h)], ['Bedtime', clock(exp.baseline.bedtime_hour)],
                      ['HRV', `${num(exp.baseline.avg_hrv)} ms`]].map(([l, v]) => (
                      <div key={l} className="rounded-lg bg-panel-2 p-2"><div className="text-[11px] text-muted">{l}</div><div className="font-semibold">{v}</div></div>
                    ))}
                  </div>
                </div>
                <p className="flex gap-2"><CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />{exp.success}</p>
                <p className="text-muted">{exp.note}</p>
              </div>
            </div>
          </Card>
        </>
      )}

      {report.forecast.available && report.forecast.prediction != null && (
        <div className="mt-4 flex items-center gap-3 rounded-2xl border border-line bg-panel p-4 text-sm">
          <BrainCircuit className="h-5 w-5 shrink-0 text-readiness" />
          <span>
            ML forecast for {longDate(report.forecast.target_date!)}: readiness <b className="text-readiness">{Math.round(report.forecast.prediction)}</b>
            {report.forecast.interval && <span className="text-muted"> (likely {Math.round(report.forecast.interval[0])}–{Math.round(report.forecast.interval[1])})</span>}.
            {report.forecast.prediction < 70 ? ' Plan a lighter day.' : report.forecast.prediction >= 82 ? ' A good day for hard training.' : ''}
          </span>
        </div>
      )}

      <SectionTitle n={4} title="What your data shows" subtitle="Statistical comparisons of your own days, strongest evidence first" />
      <div className="grid gap-4 lg:grid-cols-2">
        {report.findings.map((f) => <FindingCard key={f.id} f={f} />)}
      </div>

      <div className="mt-8 flex gap-3 rounded-2xl border border-line p-4 text-xs leading-relaxed text-muted">
        <Target className="h-4 w-4 shrink-0" />
        <p>{report.method} General wellness information, not medical advice.</p>
      </div>
    </div>
  )
}
