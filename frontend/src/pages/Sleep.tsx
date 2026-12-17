import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Scatter,
  ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'
import type { Dashboard } from '../api'
import { COLORS, clock, hoursMin, longDate, num, shortDate } from '../format'
import { Card, CardTitle, PageHeader, tooltipStyle } from '../components/ui'

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card className="p-4">
      <div className="text-xs text-muted">{label}</div>
      <div className="mt-1 text-xl font-semibold">{value}</div>
      {hint && <div className="mt-0.5 text-[11px] text-muted">{hint}</div>}
    </Card>
  )
}

export default function Sleep({ dash }: { dash: Dashboard }) {
  const s = dash.sleep
  const nights = dash.timeseries.filter((d) => d.total_sleep_h != null)
  const stages = s.stage_pct ? [
    { name: 'Deep', value: s.stage_pct.deep ?? 0, color: COLORS.deep },
    { name: 'REM', value: s.stage_pct.rem ?? 0, color: COLORS.rem },
    { name: 'Light', value: s.stage_pct.light ?? 0, color: COLORS.light },
  ] : []

  return (
    <>
      <PageHeader title="Sleep" subtitle="Duration, stages, timing and consistency" />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Average sleep" value={hoursMin(s.avg_total_h ?? null)} hint="Target 7–9 h" />
        <Stat label="Average bedtime" value={clock(s.avg_bedtime ?? null)} hint={`Wake ${clock(s.avg_wake ?? null)}`} />
        <Stat label="Bedtime consistency" value={`±${num(s.bedtime_std_min ?? null)} min`} hint="Under 30 min is ideal" />
        <Stat label="Efficiency" value={`${num(s.avg_efficiency ?? null)}%`} hint="85% or more is good" />
        <Stat label="Time to fall asleep" value={`${num(s.avg_latency_min ?? null)} min`} hint="15 min or less is ideal" />
        <Stat label="Nights under 7 h" value={`${num(s.nights_under_7h_pct ?? null)}%`} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[2fr_1fr]">
        <Card>
          <CardTitle title="Sleep stages per night" subtitle="Hours of deep, REM and light sleep" />
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart data={nights}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis width={30} unit="h" />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))}
                  formatter={(v: number) => hoursMin(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar name="Deep" dataKey="deep_sleep_h" stackId="s" fill={COLORS.deep} />
                <Bar name="REM" dataKey="rem_sleep_h" stackId="s" fill={COLORS.rem} />
                <Bar name="Light" dataKey="light_sleep_h" stackId="s" fill={COLORS.light} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardTitle title="Stage distribution" subtitle="Share of total sleep" />
          <div className="h-56">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={stages} dataKey="value" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={2} stroke="none">
                  {stages.map((st) => <Cell key={st.name} fill={st.color} />)}
                </Pie>
                <Tooltip {...tooltipStyle} formatter={(v: number) => `${v.toFixed(0)}%`} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex justify-center gap-4 text-xs">
            {stages.map((st) => (
              <span key={st.name} className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full" style={{ background: st.color }} />
                {st.name} {st.value.toFixed(0)}%
              </span>
            ))}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardTitle title="Bedtime and wake time" subtitle="A steady pattern supports your body clock" />
          <div className="h-64">
            <ResponsiveContainer>
              <LineChart data={nights}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis yAxisId="bed" width={45} tickFormatter={clock} domain={['dataMin - 0.5', 'dataMax + 0.5']} />
                <YAxis yAxisId="wake" orientation="right" width={45} tickFormatter={clock} domain={['dataMin - 0.5', 'dataMax + 0.5']} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => clock(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line yAxisId="bed" name="Bedtime" dataKey="bedtime_hour" stroke={COLORS.sleep} dot={{ r: 2 }} strokeWidth={1.5} connectNulls />
                <Line yAxisId="wake" name="Wake time" dataKey="wake_hour" stroke={COLORS.activity} dot={{ r: 2 }} strokeWidth={1.5} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardTitle title="Bedtime vs sleep score" subtitle="Each dot is one night" />
          <div className="h-64">
            <ResponsiveContainer>
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" dataKey="bedtime_hour" name="Bedtime" tickFormatter={clock} domain={['dataMin', 'dataMax']} />
                <YAxis type="number" dataKey="sleep_score" name="Sleep score" width={30} domain={[40, 100]} />
                <ZAxis range={[30, 30]} />
                <Tooltip {...tooltipStyle} formatter={(v: number, n: string) => (n === 'Bedtime' ? clock(v) : v)} />
                <Scatter data={nights} fill={COLORS.sleep} fillOpacity={0.7} />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </>
  )
}
