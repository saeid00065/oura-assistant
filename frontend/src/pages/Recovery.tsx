import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Dashboard } from '../api'
import { COLORS, longDate, rolling, shortDate } from '../format'
import { Card, CardTitle, KpiCard, PageHeader, tooltipStyle } from '../components/ui'

export default function Recovery({ dash }: { dash: Dashboard }) {
  const hrv7 = rolling(dash.timeseries.map((d) => d.avg_hrv), 7)
  const rhr7 = rolling(dash.timeseries.map((d) => d.lowest_hr), 7)
  const data = dash.timeseries.map((d, i) => ({ ...d, hrv7: hrv7[i], rhr7: rhr7[i] }))
  const kpi = Object.fromEntries(dash.kpis.map((k) => [k.key, k]))

  return (
    <>
      <PageHeader title="Recovery" subtitle="Heart rate variability, resting heart rate, temperature and breathing" />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {kpi.readiness_score && <KpiCard kpi={kpi.readiness_score} color={COLORS.readiness} />}
        {kpi.avg_hrv && <KpiCard kpi={kpi.avg_hrv} color={COLORS.hrv} />}
        {kpi.lowest_hr && <KpiCard kpi={kpi.lowest_hr} color={COLORS.heart} />}
        {kpi.temp_deviation && <KpiCard kpi={kpi.temp_deviation} color={COLORS.temp} />}
      </div>

      {(kpi.resilience_level || kpi.vascular_age || kpi.vo2_max) && (
        <>
          <h2 className="mb-3 mt-6 text-sm font-semibold text-muted">Long-term health</h2>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
            {kpi.resilience_level && <KpiCard kpi={kpi.resilience_level} color={COLORS.readiness} />}
            {kpi.vascular_age && <KpiCard kpi={kpi.vascular_age} color={COLORS.heart} />}
            {kpi.vo2_max && <KpiCard kpi={kpi.vo2_max} color={COLORS.activity} />}
          </div>
        </>
      )}

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardTitle title="Heart rate variability" subtitle="Nightly average with 7-day trend. Compare with your own baseline, not other people's." />
          <div className="h-64">
            <ResponsiveContainer>
              <ComposedChart data={data}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis width={30} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => `${Math.round(v)} ms`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area name="Nightly HRV" dataKey="avg_hrv" stroke="none" fill={COLORS.hrv} fillOpacity={0.15} connectNulls />
                <Line name="7-day average" dataKey="hrv7" stroke={COLORS.hrv} dot={false} strokeWidth={2.5} connectNulls />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardTitle title="Lowest resting heart rate" subtitle="A rise above your trend can signal strain, alcohol or illness" />
          <div className="h-64">
            <ResponsiveContainer>
              <ComposedChart data={data}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis width={30} domain={['dataMin - 2', 'dataMax + 2']} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => `${Math.round(v)} bpm`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line name="Lowest HR" dataKey="lowest_hr" stroke={COLORS.heart} strokeOpacity={0.45} dot={false} connectNulls />
                <Line name="7-day average" dataKey="rhr7" stroke={COLORS.heart} dot={false} strokeWidth={2.5} connectNulls />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardTitle title="Body temperature deviation" subtitle="From your baseline. Sustained values above +0.5 °C deserve attention." />
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={data}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis width={35} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} formatter={(v: number) => `${v > 0 ? '+' : ''}${v.toFixed(2)} °C`} />
                <ReferenceLine y={0.5} stroke={COLORS.heart} strokeDasharray="4 4" />
                <ReferenceLine y={0} stroke={COLORS.muted} />
                <Bar name="Deviation" dataKey="temp_deviation" fill={COLORS.temp} radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardTitle title="Respiratory rate and SpO2" subtitle="Breaths per minute during sleep, and blood oxygen" />
          <div className="h-56">
            <ResponsiveContainer>
              <LineChart data={data}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={30} />
                <YAxis yAxisId="br" width={30} domain={['dataMin - 1', 'dataMax + 1']} />
                <YAxis yAxisId="o2" orientation="right" width={30} domain={[90, 100]} />
                <Tooltip {...tooltipStyle} labelFormatter={(d) => longDate(String(d))} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line yAxisId="br" name="Respiratory rate" dataKey="avg_breath" stroke={COLORS.readiness} dot={false} connectNulls />
                <Line yAxisId="o2" name="SpO2 %" dataKey="spo2_avg" stroke={COLORS.sleep} dot={false} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </>
  )
}
