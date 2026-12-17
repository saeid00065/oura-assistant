import type { ReactNode } from 'react'
import { Line, LineChart, ResponsiveContainer, YAxis } from 'recharts'
import { ArrowDownRight, ArrowUpRight, BookOpen, ExternalLink, Loader2 } from 'lucide-react'
import type { Kpi, Num, Paper } from '../api'
import { COLORS, metric, num, scoreColor, scoreLabel } from '../format'

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-2xl border border-line bg-panel p-5 ${className}`}>{children}</div>
}

export function CardTitle({ title, subtitle, right }: { title: string; subtitle?: string; right?: ReactNode }) {
  return (
    <div className="mb-4 flex items-start justify-between gap-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
        {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
      </div>
      {right}
    </div>
  )
}

export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mb-6">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
    </div>
  )
}

export function Badge({ children, color = COLORS.muted }: { children: ReactNode; color?: string }) {
  return (
    <span className="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium"
      style={{ color, background: `${color}1f`, border: `1px solid ${color}40` }}>
      {children}
    </span>
  )
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted">
      <Loader2 className="h-4 w-4 animate-spin" /> {label}
    </div>
  )
}

export function ErrorBox({ error }: { error: Error }) {
  return <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">{error.message}</div>
}

export function Unavailable({ reason }: { reason: string }) {
  return <p className="py-8 text-center text-sm text-muted">{reason}</p>
}

export function ScoreRing({ value, label, color, size = 120 }: { value: Num; label: string; color?: string; size?: number }) {
  const stroke = 10
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  const pct = value == null ? 0 : Math.max(0, Math.min(100, value)) / 100
  const col = color ?? scoreColor(value)
  return (
    <div className="flex flex-col items-center gap-2">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90">
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={COLORS.line} strokeWidth={stroke} />
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={col} strokeWidth={stroke}
            strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - pct)}
            style={{ transition: 'stroke-dashoffset 0.8s ease' }} />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-semibold">{value == null ? '–' : Math.round(value)}</span>
          <span className="text-[10px] uppercase tracking-wider" style={{ color: col }}>{scoreLabel(value)}</span>
        </div>
      </div>
      <span className="text-sm text-muted">{label}</span>
    </div>
  )
}

const LOWER_IS_BETTER = new Set(['lowest_hr', 'vascular_age'])
// Units whose change is shown as a plain number rather than formatted like the value.
const PLAIN_DELTA = new Set(['level', 'years', 'ml/kg/min'])

export function KpiCard({ kpi, color }: { kpi: Kpi; color: string }) {
  const delta = kpi.delta7
  const better = delta == null ? null : LOWER_IS_BETTER.has(kpi.key) ? delta < 0 : delta > 0
  const neutral = kpi.key === 'temp_deviation'
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-muted">{kpi.label}</span>
        {delta != null && Math.abs(delta) > 0.001 && (
          <span className={`flex items-center gap-0.5 text-xs ${neutral ? 'text-muted' : better ? 'text-emerald-400' : 'text-rose-400'}`}>
            {delta > 0 ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
            {PLAIN_DELTA.has(kpi.unit) ? num(Math.abs(delta), 1) : metric(Math.abs(delta), kpi.unit).replace('+', '')}
          </span>
        )}
      </div>
      <div className="text-2xl font-semibold">{metric(kpi.latest, kpi.unit)}</div>
      <div className="h-10">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={kpi.sparkline.map((v, i) => ({ i, v }))}>
            <YAxis hide domain={['dataMin', 'dataMax']} />
            <Line type="monotone" dataKey="v" stroke={color} strokeWidth={2} dot={false} connectNulls />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="text-[11px] text-muted">7-day avg {metric(kpi.avg7, kpi.unit)} · 30-day {metric(kpi.avg30, kpi.unit)}</div>
    </Card>
  )
}

export const tooltipStyle = {
  contentStyle: { background: '#0f1522', border: `1px solid ${COLORS.line}`, borderRadius: 10, fontSize: 12 },
  labelStyle: { color: '#cbd5e1', marginBottom: 4 },
  itemStyle: { padding: 0 },
}

const LEVEL_COLOR: Record<string, string> = { high: '#34d399', moderate: '#fbbf24', low: '#94a3b8' }

export function EvidenceBadge({ level }: { level: string }) {
  return <Badge color={LEVEL_COLOR[level]}>{level} evidence</Badge>
}

export function Citation({ paper, compact = false }: { paper: Paper; compact?: boolean }) {
  return (
    <div className="flex gap-3 rounded-xl border border-line bg-panel-2/60 p-3">
      <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-sleep" />
      <div className="min-w-0 flex-1 space-y-1">
        <a href={paper.url ?? '#'} target="_blank" rel="noreferrer"
          className="group inline-flex items-start gap-1 text-sm font-medium text-slate-100 hover:text-sleep">
          {paper.title}
          <ExternalLink className="mt-0.5 h-3 w-3 shrink-0 opacity-50 group-hover:opacity-100" />
        </a>
        <p className="text-xs text-muted">
          {paper.authors} ({paper.year}). <i>{paper.journal}</i>, {paper.citation}
        </p>
        {!compact && paper.finding && <p className="text-xs leading-relaxed text-slate-300">{paper.finding}</p>}
        <div className="flex flex-wrap gap-1.5 pt-1">
          {paper.source_type === 'expert_protocol' ? (
            <Badge color="#c084fc">Expert protocol · not peer-reviewed</Badge>
          ) : (
            <>
              <Badge>{paper.study_type}</Badge>
              <EvidenceBadge level={paper.evidence_level} />
              {paper.sample_size && <Badge>n: {paper.sample_size}</Badge>}
              {paper.curated && <Badge color="#2dd4bf">verified · used in your plan</Badge>}
              {paper.pmid && <Badge>PMID {paper.pmid}</Badge>}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
