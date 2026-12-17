import { useState } from 'react'
import { BookOpen, BrainCircuit, KeyRound, Loader2, LineChart, ShieldCheck, Sparkles } from 'lucide-react'
import { api } from '../api'
import { useAsync } from '../hooks'

const FEATURES = [
  { icon: LineChart, title: 'Professional dashboard', text: 'Sleep, recovery, activity and stress in one clear view.' },
  { icon: BrainCircuit, title: 'Personal ML models', text: 'Readiness forecasts, sleep drivers, anomaly alerts and day types.' },
  { icon: BookOpen, title: 'Research-backed advice', text: 'Every suggestion cites peer-reviewed studies.' },
  { icon: ShieldCheck, title: 'Private by design', text: 'Tokens are encrypted, and you can delete your data at any time.' },
]

export default function Login({ onLogin, error }: { onLogin: () => void; error?: string | null }) {
  const config = useAsync(() => api.authConfig(), [])
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(error ?? null)

  const run = async (key: string, fn: () => Promise<unknown>) => {
    setBusy(key); setErr(null)
    try { await fn(); onLogin() } catch (e) { setErr((e as Error).message) } finally { setBusy(null) }
  }

  return (
    <div className="flex min-h-full items-center justify-center p-6">
      <div className="grid w-full max-w-5xl gap-10 lg:grid-cols-2">
        <div className="flex flex-col justify-center">
          <div className="mb-6 flex items-center gap-3">
            <img src="/favicon.svg" className="h-10 w-10" alt="" />
            <span className="text-xl font-semibold">Oura Assistant</span>
          </div>
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">
            Understand your ring data.<br /><span className="text-readiness">Act on the science.</span>
          </h1>
          <p className="mt-4 text-muted">
            Connect your Oura Ring to get analytics, machine-learning forecasts and personal suggestions grounded in sleep research.
          </p>
          <div className="mt-8 grid gap-4 sm:grid-cols-2">
            {FEATURES.map((f) => (
              <div key={f.title} className="flex gap-3">
                <f.icon className="mt-0.5 h-5 w-5 shrink-0 text-sleep" />
                <div><div className="text-sm font-medium">{f.title}</div><div className="text-xs text-muted">{f.text}</div></div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center">
          <div className="w-full rounded-3xl border border-line bg-panel p-8">
            <h2 className="text-lg font-semibold">Get started</h2>
            <p className="mt-1 text-sm text-muted">Sign in with your Oura account. We never see your password.</p>
            <div className="mt-6 space-y-3">
              <a href={config.data?.oauth ? '/api/auth/login' : undefined}
                aria-disabled={!config.data?.oauth}
                className={`flex w-full items-center justify-center gap-2 rounded-xl px-4 py-3 text-sm font-semibold transition ${config.data?.oauth ? 'bg-white text-slate-900 hover:bg-slate-200' : 'cursor-not-allowed bg-white/10 text-muted'}`}>
                Sign in with Oura
              </a>
              {config.data && !config.data.oauth && (
                <p className="text-xs text-muted">The server admin needs to set OURA_CLIENT_ID and OURA_CLIENT_SECRET to enable Oura sign-in.</p>
              )}
              {config.data?.personal_token && (
                <button onClick={() => run('token', api.tokenLogin)} disabled={!!busy}
                  className="flex w-full items-center justify-center gap-2 rounded-xl border border-line px-4 py-3 text-sm font-medium hover:border-readiness">
                  {busy === 'token' ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
                  Continue with server personal token
                </button>
              )}
              <div className="flex items-center gap-3 py-2 text-xs text-muted"><div className="h-px flex-1 bg-line" />or<div className="h-px flex-1 bg-line" /></div>
              <button onClick={() => run('demo', api.demoLogin)} disabled={!!busy}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-line px-4 py-3 text-sm font-medium hover:border-sleep">
                {busy === 'demo' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4 text-activity" />}
                Explore with demo data
              </button>
            </div>
            {err && <p className="mt-4 rounded-lg bg-red-500/10 p-3 text-sm text-red-300">{err}</p>}
            <p className="mt-6 text-[11px] leading-relaxed text-muted">
              Not affiliated with Oura Health Oy. Suggestions are general wellness information, not medical advice.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
