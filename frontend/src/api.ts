export type Num = number | null

export interface Me {
  id: number
  email: string | null
  is_demo: boolean
  connected: boolean
  last_sync: string | null
  last_sync_status: string | null
  last_sync_error: string | null
  days: number
  first_day: string | null
  last_day: string | null
  age: number | null
  metrics: Record<string, { label: string; unit: string }>
}

export interface AuthConfig { oauth: boolean; personal_token: boolean }

export interface Kpi {
  key: string
  label: string
  unit: string
  latest: Num
  latest_date: string
  avg7: Num
  prev7: Num
  avg30: Num
  delta7: Num
  sparkline: Num[]
}

export type Day = { date: string } & Record<string, Num>

export interface SleepStats {
  avg_total_h?: Num
  avg_bedtime?: Num
  avg_wake?: Num
  bedtime_std_min?: Num
  nights_under_7h_pct?: Num
  avg_efficiency?: Num
  avg_latency_min?: Num
  stage_pct?: { deep: Num; rem: Num; light: Num }
}

export interface Insight {
  behaviour: string
  outcome: string
  lag: number
  r: number
  n: number
  behaviour_label: string
  outcome_label: string
  text: string
}

export interface Dashboard {
  kpis: Kpi[]
  timeseries: Day[]
  sleep: SleepStats
  weekday: ({ weekday: string } & Record<string, Num>)[]
  correlations: {
    insights: Insight[]
    matrix: { labels: string[]; keys: string[]; values: Num[][] }
  }
}

interface Unavailable { available: false; reason: string }

export interface Importance { feature: string; label: string; importance: number }

export type Forecast = Unavailable | {
  available: true
  model: string
  target_date: string
  prediction: number
  interval: [number, number]
  mae: number
  baseline_mae: number
  improvement_pct: number
  comparison: { model: string; mae: number; r2: number }[]
  importance: Importance[]
  history: { date: string; actual: number; predicted: number }[]
  train_days: number
}

export type SleepDrivers = Unavailable | {
  available: true
  model: string
  r2: number
  drivers: (Importance & { direction: 'positive' | 'negative'; spearman: number })[]
  train_days: number
}

export interface AnomalyEvent {
  date: string
  score: number
  signals: { metric: string; label: string; z: number; value: Num }[]
}

export type Anomalies = Unavailable | {
  available: true
  events: AnomalyEvent[]
  series: { date: string; score: number }[]
  threshold: number
}

export type DayTypes = Unavailable | {
  available: true
  clusters: { name: string; days: number; share_pct: number; profile: Record<string, number> }[]
  latest: { date: string; type: string }
  recent: { date: string; type: string }[]
}

export interface Models {
  forecast: Forecast
  sleep_drivers: SleepDrivers
  anomalies: Anomalies
  day_types: DayTypes
}

export interface Paper {
  slug: string
  title: string
  authors: string
  year: number
  journal: string
  citation: string
  doi: string | null
  url: string | null
  study_type: string
  sample_size: string | null
  evidence_level: 'high' | 'moderate' | 'low'
  topics: string[]
  finding: string
}

export interface Facets { total: number; topics: [string, number][]; study_types: string[] }

export interface Suggestion {
  priority: 'high' | 'medium' | 'low'
  category: string
  title: string
  detail: string
  evidence: string
  references: Paper[]
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { credentials: 'include', ...init })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new HttpError(res.status, body.detail ?? `${res.status} ${res.statusText}`)
  }
  return res.json()
}

export class HttpError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export const api = {
  me: () => request<Me>('/api/me'),
  authConfig: () => request<AuthConfig>('/api/auth/config'),
  demoLogin: () => request<{ ok: boolean }>('/api/auth/demo', { method: 'POST' }),
  tokenLogin: () => request<{ ok: boolean }>('/api/auth/personal-token', { method: 'POST' }),
  logout: () => request<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),
  deleteAccount: () => request<{ ok: boolean }>('/api/me', { method: 'DELETE' }),
  dashboard: (days: number) => request<Dashboard>(`/api/dashboard?days=${days}`),
  models: () => request<Models>('/api/models'),
  suggestions: () => request<Suggestion[]>('/api/suggestions'),
  research: (params: { q?: string; topic?: string; study_type?: string }) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][])
    return request<Paper[]>(`/api/research?${qs}`)
  },
  facets: () => request<Facets>('/api/research/facets'),
  sync: () => request<{ status: string; counts: Record<string, number>; error: string | null }>('/api/sync', { method: 'POST' }),
}
