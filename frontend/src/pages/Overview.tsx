import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AlertTriangle, BrainCircuit, ChevronRight, Sparkles } from 'lucide-react'
import type { Dashboard, Models, Suggestion } from '../api'
import { COLORS, longDate, shortDate } from '../format'
import { Badge, Card, CardTitle, KpiCard, PageHeader, ScoreRing, tooltipStyle } from '../components/ui'
import { PRIORITY_COLOR } from './Suggestions'

const KPI_COLORS: Record<string, string> = {
  readiness_score: COLORS.readiness, sleep_score: COLORS.sleep, activity_score: COLORS.activity,
  avg_hrv: COLORS.hrv, lowest_hr: COLORS.heart, total_sleep_h: COLORS.sleep, steps: COLORS.activity,
  temp_deviation: COLORS.temp,
}

const DAY_TYPE_COLOR: Record<string, string> = {
  Peak: '#34d399', Balanced: '#2dd4bf', 'Below par': '#fbbf24', 'Run-down': '#f87171',
}

export default function Overview({ dash, models, tips, go }: {
  dash: Dashboard; models: Models | null; tips: Suggestion[] | null; go: (page: string) => void
}) {
  const kpi = Object.fromEntries(dash.kpis.map((k) => [k.key, k]))
  const fc = models?.forecast
  const dt = models?.day_types
  const latestAnomaly = models?.anomalies.available ? models.anomalies.events[0] : null
  const recentAnomaly = latestAnomaly &&
    (Date.now() - new Date(latestAnomaly.date).getTime()) / 864e5 <= 3 ? latestAnomaly : null
  const lastDate = kpi.readiness_score?.latest_date

  return (
    <>
      <PageHeader title="Today" subtitle={lastDate ? longDate(lastDate) : undefined} />

      {recentAnomaly && (
        <div className="mb-6 flex items-start gap-3 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
          <div className="text-sm">
            <p className="font-medium text-rose-200">Unusual night on {longDate(recentAnomaly.date)}</p>
            <p className="text-rose-200/80">
              {recentAnomaly.signals.map((s) => `${s.label} ${s.z > 0 ? 'above' : 'below'} your normal range (${s.z > 0 ? '+' : ''}${s.z.toFixed(1)}σ)`).join(' · ')}
            </p>
          </div>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[2fr_1fr_1fr]">
        <Card className="flex flex-wrap items-center justify-around gap-6 py-8">
          <ScoreRing value={kpi.readiness_score?.latest ?? null} label="Readiness" color={COLORS.readiness} />
          <ScoreRing value={kpi.sleep_score?.latest ?? null} label="Sleep" color={COLORS.sleep} />
          <ScoreRing value={kpi.activity_score?.latest ?? null} label="Activity" color={COLORS.activity} />
        </Card>

        <Card className="flex flex-col justify-between">
          <CardTitle title="Tomorrow's readiness" subtitle="ML forecast" right={<BrainCircuit className="h-4 w-4 text-readiness" />} />
          {fc?.available ? (
            <>
              <div>
                <div className="text-5xl font-semibold text-readiness">{Math.round(fc.prediction)}</div>
                <div className="mt-1 text-xs text-muted">80% range {Math.round(fc.interval[0])}–{Math.round(fc.interval[1])}</div>
              </div>
              <div className="mt-4 text-xs text-muted">
                {fc.model} · {fc.improvement_pct > 0 ? `${fc.improvement_pct.toFixed(0)}% more accurate than baseline` : 'trained on your history'}
              </div>
            </>
          ) : <p className="text-sm text-muted">{fc && !fc.available ? fc.reason : 'Training…'}</p>}
        </Card>

        <Card className="flex flex-col justify-between">
          <CardTitle title="Day type" subtitle="Pattern clustering" />
          {dt?.available ? (
            <>
              <div className="text-3xl font-semibold" style={{ color: DAY_TYPE_COLOR[dt.latest.type] }}>{dt.latest.type}</div>
              <div className="mt-4 flex h-6 gap-0.5">
                {dt.recent.slice(-30).map((d) => (
                  <div key={d.date} title={`${shortDate(d.date)}: ${d.type}`} className="flex-1 rounded-sm"
                    style={{ background: DAY_TYPE_COLOR[d.type] }} />
                ))}
              </div>
              <div className="mt-1 text-[11px] text-muted">Last 30 days</div>
            </>
          ) : <p className="text-sm text-muted">{dt && !dt.available ? dt.reason : 'Training…'}</p>}
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 md:grid-cols-4">
        {['avg_hrv', 'lowest_hr', 'total_sleep_h', 'steps'].filter((k) => kpi[k]).map((k) => (
          <KpiCard key={k} kpi={kpi[k]} color={KPI_COLORS[k]} />
        ))}
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[2fr_1fr]">
        <Card>
          <CardTitle title="Scores" subtitle="Readiness, sleep and activity over the selected period" />
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={dash.timeseries}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis domain={[40, 100]} width={30} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line name="Readiness" dataKey="readiness_score" stroke={COLORS.readiness} dot={false} strokeWidth={2} connectNulls />
                <Line name="Sleep" dataKey="sleep_score" stroke={COLORS.sleep} dot={false} strokeWidth={2} connectNulls />
                <Line name="Activity" dataKey="activity_score" stroke={COLORS.activity} dot={false} strokeWidth={1.5} strokeOpacity={0.8} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardTitle title="Top suggestions" subtitle="Backed by research and your data"
            right={<Sparkles className="h-4 w-4 text-activity" />} />
          <div className="space-y-3">
            {(tips ?? []).slice(0, 4).map((t) => (
              <button key={t.title} onClick={() => go('suggestions')}
                className="w-full rounded-xl border border-line bg-panel-2/50 p-3 text-left transition hover:border-sleep/50">
                <div className="mb-1 flex items-center gap-2">
                  <Badge color={PRIORITY_COLOR[t.priority]}>{t.priority}</Badge>
                  <span className="text-[11px] text-muted">{t.category} · {t.references.length} {t.references.length === 1 ? 'study' : 'studies'}</span>
                </div>
                <p className="text-sm font-medium">{t.title}</p>
              </button>
            ))}
            {tips && tips.length === 0 && <p className="text-sm text-muted">Everything looks on track.</p>}
            <button onClick={() => go('suggestions')} className="flex items-center gap-1 text-xs text-sleep hover:underline">
              All suggestions <ChevronRight className="h-3 w-3" />
            </button>
          </div>
        </Card>
      </div>
    </>
  )
}
