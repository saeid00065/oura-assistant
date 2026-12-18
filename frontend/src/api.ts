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

export interface AuthConfig { oauth: boolean }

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
  evidence_level: 'high' | 'moderate' | 'low' | 'expert'
  source_type: 'peer_reviewed' | 'expert_protocol'
  topics: string[]
  finding: string | null
  curated: boolean
  pmid: string | null
}

export interface Facets { total: number; peer_reviewed: number; expert_protocols: number; curated: number; topics: [string, number][]; study_types: string[] }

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
  logout: () => request<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),
  deleteAccount: () => request<{ ok: boolean }>('/api/me', { method: 'DELETE' }),
  dashboard: (days: number) => request<Dashboard>(`/api/dashboard?days=${days}`),
  models: () => request<Models>('/api/models'),
  suggestions: () => request<Suggestion[]>('/api/suggestions'),
  report: () => request<Report>('/api/report'),
  today: () => request<Today>('/api/today'),
  research: (params: { q?: string; topic?: string; study_type?: string; source_type?: string; limit?: number }) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v).map(([k, v]) => [k, String(v)]))
    return request<Paper[]>(`/api/research?${qs}`)
  },
  facets: () => request<Facets>('/api/research/facets'),
  sync: () => request<{ status: string; counts: Record<string, number>; error: string | null }>('/api/sync', { method: 'POST' }),
}

export interface Finding {
  id: string
  category: string
  title: string
  summary: string
  confidence: 'high' | 'medium' | 'low'
  p_value: Num
  effect_size: Num
  comparison?: { label_a: string; value_a: Num; n_a: number; label_b: string; value_b: Num; n_b: number; diff: Num; unit: string }
  profile?: { label: string; best: Num; worst: Num; effect_size: Num; p_value: Num; format: 'clock' | 'hours' | 'number' }[]
  by_night?: { night: string; hours: Num }[]
  references: Paper[]
}

export interface PlanItem {
  id: string
  rank: number
  title: string
  target: string
  current: string
  expected: string
  expected_points: Num
  why: string
  steps: string[]
  measure: string
  references: Paper[]
  literature?: ConceptSummary[]
  top_papers?: TopPaper[]
}

export interface Report {
  generated: string
  period: { first_day: string; last_day: string; days: number }
  headline: string
  scorecard: { label: string; value: string; target: string; status: 'good' | 'watch' | 'bad'; note: string }[]
  plan: PlanItem[]
  experiment: { title: string; lever: string; duration_days: number; rule: string; success: string; note: string;
    baseline: Record<string, Num> } | null
  findings: Finding[]
  trends: { metric: string; label: string; change: string; improving: boolean; recent: Num; previous: Num; p_value: Num }[]
  forecast: { available?: boolean; prediction?: number; interval?: [number, number]; target_date?: string }
  method: string
}

export interface LitCitation {
  title: string; authors: string; year: number; journal: string; study_type: string; url: string | null
  pmid: string | null; sentence: string; outcome: string; sample_size: number | null; evidence_level: string
}

export interface ConceptSummary {
  concept: string; label: string; advice: string; claims: number; papers: number
  strong_supporting_reviews: number; support_share: Num; contrary_share: Num; null_share: Num
  grade: 'A' | 'B' | 'C' | 'Mixed' | 'Insufficient'; outcomes: string[]
  top_supporting: LitCitation[]; top_contrary: LitCitation[]
}

export interface TopPaper {
  title: string; authors: string; year: number; journal: string; url: string | null; design: string
  quality: number; rcr: Num; citation_count: Num; pmid: string | null
  sentence?: string; sample_size?: Num
}

export interface EngineInfo {
  created_at: string; papers: number; candidates: number; weak_labels: number; claims: number
  label_counts: Record<string, number>
  classifier: { model: string; cv_agreement_with_rules: number; cv_macro_precision: number; majority_baseline: number
    accepted_share: number; accept_threshold: number }
  themes: string[][]
  hand_validation: { method: string; rounds: { round: number; correct: number; reviewed: number }[]
    latest_precision: number; remaining_error_types: string[] }
}

export const evidenceApi = {
  overview: () => request<{ engine: EngineInfo | null; concepts: ConceptSummary[] }>('/api/evidence'),
}

export interface TodayAction {
  id: string; title: string; why: string
  source: { label: string; title: string; url: string | null } | null
}

export interface Today {
  day: string
  fresh: boolean
  status: { mood: 'good' | 'normal' | 'low'; advice: string; readiness: Num; usual_readiness: Num; sleep: string | null
    sleep_vs_usual_min: Num }
  actions: TodayAction[]
  week: { night: string; hit: boolean | null }[]
}
