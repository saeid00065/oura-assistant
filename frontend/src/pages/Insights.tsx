import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Dashboard } from '../api'
import { COLORS, num } from '../format'
import { Card, CardTitle, PageHeader, tooltipStyle } from '../components/ui'

function corrColor(r: number | null): string {
  if (r == null) return 'transparent'
  const a = Math.min(Math.abs(r), 1)
  return r >= 0 ? `rgba(45, 212, 191, ${a * 0.85})` : `rgba(248, 113, 113, ${a * 0.85})`
}

export default function Insights({ dash }: { dash: Dashboard }) {
  const { insights, matrix } = dash.correlations
  return (
    <>
      <PageHeader title="Insights" subtitle="What in your behaviour moves your scores, measured on your own data" />

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardTitle title="Your strongest relationships" subtitle="Pearson correlation (r). Correlation is not causation, but strong links are worth testing." />
          <div className="space-y-3">
            {insights.slice(0, 10).map((i) => (
              <div key={`${i.behaviour}-${i.outcome}-${i.lag}`} className="rounded-xl border border-line bg-panel-2/50 p-3">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm">{i.text}</p>
                  <span className="shrink-0 font-mono text-sm" style={{ color: i.r >= 0 ? COLORS.readiness : COLORS.heart }}>
                    r = {i.r > 0 ? '+' : ''}{i.r.toFixed(2)}
                  </span>
                </div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-line">
                  <div className="h-full rounded-full" style={{ width: `${Math.abs(i.r) * 100}%`, background: i.r >= 0 ? COLORS.readiness : COLORS.heart }} />
                </div>
                <div className="mt-1 text-[11px] text-muted">{i.n} days</div>
              </div>
            ))}
            {insights.length === 0 && <p className="text-sm text-muted">Need at least 20 days of data for correlations.</p>}
          </div>
        </Card>

        <Card>
          <CardTitle title="Weekly rhythm" subtitle="Average by day of week" />
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart data={dash.weekday}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="weekday" />
                <YAxis width={30} domain={[50, 100]} />
                <Tooltip {...tooltipStyle} formatter={(v: number) => num(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar name="Readiness" dataKey="readiness_score" fill={COLORS.readiness} radius={[3, 3, 0, 0]} />
                <Bar name="Sleep" dataKey="sleep_score" fill={COLORS.sleep} radius={[3, 3, 0, 0]} />
                <Bar name="Activity" dataKey="activity_score" fill={COLORS.activity} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card className="mt-4">
        <CardTitle title="Correlation matrix" subtitle="Teal = move together, red = move in opposite directions" />
        <div className="overflow-x-auto">
          <table className="border-separate border-spacing-0.5 text-[11px]">
            <thead>
              <tr>
                <th />
                {matrix.labels.map((l) => (
                  <th key={l} className="h-28 w-12 align-bottom font-normal text-muted">
                    <div className="mx-auto w-4 rotate-180 whitespace-nowrap [writing-mode:vertical-rl]">{l}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matrix.values.map((row, i) => (
                <tr key={matrix.keys[i]}>
                  <td className="whitespace-nowrap pr-2 text-right text-muted">{matrix.labels[i]}</td>
                  {row.map((v, j) => (
                    <td key={j} title={`${matrix.labels[i]} × ${matrix.labels[j]}: ${v?.toFixed(2)}`}
                      className="h-10 w-12 rounded text-center font-mono" style={{ background: corrColor(v) }}>
                      {v == null || i === j ? '' : v.toFixed(2)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  )
}
