import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Dashboard } from '../api'
import { COLORS, longDate, num, shortDate } from '../format'
import { Card, CardTitle, KpiCard, PageHeader, tooltipStyle } from '../components/ui'

export default function Activity({ dash, age }: { dash: Dashboard; age: number | null }) {
  const kpi = Object.fromEntries(dash.kpis.map((k) => [k.key, k]))
  const target = age && age >= 60 ? 7000 : 8000
  return (
    <>
      <PageHeader title="Activity" subtitle="Movement, training load and daytime stress" />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        {kpi.activity_score && <KpiCard kpi={kpi.activity_score} color={COLORS.activity} />}
        {kpi.steps && <KpiCard kpi={kpi.steps} color={COLORS.activity} />}
        {kpi.readiness_score && <KpiCard kpi={kpi.readiness_score} color={COLORS.readiness} />}
      </div>

      <Card className="mt-4">
        <CardTitle title="Daily steps"
          subtitle={`Dashed line: ${num(target)} steps, where research shows most of the longevity benefit for your age group`} />
        <div className="h-72">
          <ResponsiveContainer>
            <BarChart data={dash.timeseries}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
              <YAxis width={45} />
              <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => num(v)} />
              <ReferenceLine y={target} stroke={COLORS.readiness} strokeDasharray="5 5" />
              <Bar name="Steps" dataKey="steps" fill={COLORS.activity} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardTitle title="Activity minutes" subtitle="Medium and high intensity" />
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={dash.timeseries}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis width={35} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => `${Math.round(v)} min`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar name="Medium" dataKey="medium_activity_min" stackId="a" fill="#fcd34d" />
                <Bar name="High" dataKey="high_activity_min" stackId="a" fill="#f97316" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardTitle title="Stress vs restoration" subtitle="Minutes of high daytime stress and restored time" />
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={dash.timeseries}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis width={35} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => `${Math.round(v)} min`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar name="High stress" dataKey="stress_high_min" fill={COLORS.heart} radius={[3, 3, 0, 0]} />
                <Bar name="Restored" dataKey="recovery_high_min" fill={COLORS.hrv} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </>
  )
}
