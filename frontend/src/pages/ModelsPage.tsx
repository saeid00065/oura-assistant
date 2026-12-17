import { Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis } from 'recharts'
import type { Models } from '../api'
import { COLORS, longDate, num, shortDate } from '../format'
import { Badge, Card, CardTitle, PageHeader, Unavailable, tooltipStyle } from '../components/ui'

const CLUSTER_COLOR: Record<string, string> = { Peak: '#34d399', Balanced: '#2dd4bf', 'Below par': '#fbbf24', 'Run-down': '#f87171' }

export default function ModelsPage({ models }: { models: Models }) {
  const { forecast: fc, sleep_drivers: sd, anomalies: an, day_types: dt } = models
  return (
    <>
      <PageHeader title="AI Models" subtitle="Machine-learning models trained only on your data, retrained automatically when new data arrives" />

      <Card>
        <CardTitle title="Readiness forecast" subtitle="Predicts tomorrow's readiness from today's sleep, recovery and activity"
          right={fc.available ? <Badge color={COLORS.readiness}>{fc.model}</Badge> : undefined} />
        {fc.available ? (
          <div className="grid gap-6 xl:grid-cols-[1fr_2fr]">
            <div className="space-y-4">
              <div>
                <div className="text-xs text-muted">Forecast for {longDate(fc.target_date)}</div>
                <div className="text-5xl font-semibold text-readiness">{Math.round(fc.prediction)}</div>
                <div className="text-xs text-muted">80% range {Math.round(fc.interval[0])}–{Math.round(fc.interval[1])}</div>
              </div>
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs text-muted"><th className="pb-2 font-normal">Model</th><th className="pb-2 font-normal">MAE</th><th className="pb-2 font-normal">R²</th></tr></thead>
                <tbody>
                  {fc.comparison.map((c) => (
                    <tr key={c.model} className={`border-t border-line ${c.model === fc.model ? 'text-readiness' : ''}`}>
                      <td className="py-1.5">{c.model}</td><td>{num(c.mae, 2)}</td><td>{num(c.r2, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-xs text-muted">
                Time-series cross-validation on {fc.train_days} days. MAE is the average error in score points. The baseline
                assumes tomorrow equals today. The chosen model is {num(fc.improvement_pct)}% more accurate.
              </p>
            </div>
            <div className="h-72">
              <ResponsiveContainer>
                <ComposedChart data={fc.history}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                  <YAxis width={30} domain={[40, 100]} />
                  <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => num(v)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line name="Actual" dataKey="actual" stroke={COLORS.readiness} dot={false} strokeWidth={2} />
                  <Line name="Predicted (out-of-sample)" dataKey="predicted" stroke={COLORS.sleep} dot={false} strokeDasharray="5 3" strokeWidth={2} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        ) : <Unavailable reason={fc.reason} />}
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardTitle title="What drives your readiness" subtitle="Permutation importance: how much the forecast error grows when a signal is shuffled" />
          {fc.available ? (
            <div className="h-72">
              <ResponsiveContainer>
                <BarChart data={fc.importance} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" />
                  <YAxis type="category" dataKey="label" width={170} tick={{ fontSize: 11 }} />
                  <Tooltip {...tooltipStyle} formatter={(v: number) => v.toFixed(3)} />
                  <Bar dataKey="importance" fill={COLORS.readiness} radius={[0, 3, 3, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <Unavailable reason={fc.reason} />}
        </Card>

        <Card>
          <CardTitle title="What drives your sleep score" subtitle="Teal helps your sleep, red hurts it (direction from Spearman correlation)"
            right={sd.available ? <Badge>R² {num(sd.r2, 2)}</Badge> : undefined} />
          {sd.available ? (
            <div className="h-72">
              <ResponsiveContainer>
                <BarChart data={sd.drivers} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" />
                  <YAxis type="category" dataKey="label" width={170} tick={{ fontSize: 11 }} />
                  <Tooltip {...tooltipStyle} formatter={(v: number) => v.toFixed(3)} />
                  <Bar dataKey="importance" radius={[0, 3, 3, 0]}>
                    {sd.drivers.map((d) => <Cell key={d.feature} fill={d.direction === 'positive' ? COLORS.readiness : COLORS.heart} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <Unavailable reason={sd.reason} />}
        </Card>
      </div>

      <Card className="mt-4">
        <CardTitle title="Anomaly detection" subtitle="An Isolation Forest compares each night with your rolling 30-day personal baseline for HRV, resting HR, temperature, breathing and readiness" />
        {an.available ? (
          <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
            <div className="h-64">
              <ResponsiveContainer>
                <ComposedChart data={an.series}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                  <YAxis width={35} domain={['dataMin', 'dataMax']} tickFormatter={(v) => v.toFixed(2)} />
                  <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => v.toFixed(3)} />
                  <ReferenceLine y={an.threshold} stroke={COLORS.heart} strokeDasharray="4 4" label={{ value: 'alert', fill: COLORS.heart, fontSize: 10, position: 'right' }} />
                  <Area name="Anomaly score" dataKey="score" stroke={COLORS.temp} fill={COLORS.temp} fillOpacity={0.15} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
              {an.events.map((e) => (
                <div key={e.date} className="rounded-xl border border-line bg-panel-2/50 p-3">
                  <div className="text-sm font-medium">{longDate(e.date)}</div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {e.signals.map((s) => (
                      <Badge key={s.metric} color={s.z > 0 ? COLORS.temp : COLORS.sleep}>
                        {s.label} {s.z > 0 ? '+' : ''}{s.z.toFixed(1)}σ
                      </Badge>
                    ))}
                  </div>
                </div>
              ))}
              {an.events.length === 0 && <p className="text-sm text-muted">No unusual nights detected.</p>}
            </div>
          </div>
        ) : <Unavailable reason={an.reason} />}
      </Card>

      <Card className="mt-4">
        <CardTitle title="Day types" subtitle="K-means clustering groups your days into four recurring patterns" />
        {dt.available ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {dt.clusters.map((c) => (
              <div key={c.name} className="rounded-xl border p-4" style={{ borderColor: `${CLUSTER_COLOR[c.name]}55`, background: `${CLUSTER_COLOR[c.name]}0d` }}>
                <div className="flex items-baseline justify-between">
                  <span className="font-semibold" style={{ color: CLUSTER_COLOR[c.name] }}>{c.name}</span>
                  <span className="text-xs text-muted">{c.days} days · {num(c.share_pct)}%</span>
                </div>
                <dl className="mt-3 grid grid-cols-2 gap-y-1 text-xs">
                  <dt className="text-muted">Readiness</dt><dd className="text-right">{num(c.profile.readiness_score)}</dd>
                  <dt className="text-muted">Sleep</dt><dd className="text-right">{num(c.profile.sleep_score)}</dd>
                  <dt className="text-muted">Activity</dt><dd className="text-right">{num(c.profile.activity_score)}</dd>
                  <dt className="text-muted">Total sleep</dt><dd className="text-right">{num(c.profile.total_sleep_h, 1)} h</dd>
                  <dt className="text-muted">HRV</dt><dd className="text-right">{num(c.profile.avg_hrv)} ms</dd>
                  <dt className="text-muted">Steps</dt><dd className="text-right">{num(c.profile.steps)}</dd>
                </dl>
              </div>
            ))}
          </div>
        ) : <Unavailable reason={dt.reason} />}
      </Card>
    </>
  )
}
