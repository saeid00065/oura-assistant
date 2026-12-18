import { useEffect, useState } from 'react'
import { Activity as ActivityIcon, BookOpen, BrainCircuit, ClipboardList, HeartPulse, LayoutDashboard, Lightbulb, Loader2,
  ChevronDown, Menu, Moon, RefreshCw, Settings as SettingsIcon, Sparkles, Sun, X } from 'lucide-react'
import { api, HttpError, type Me } from './api'
import { useAsync } from './hooks'
import { ErrorBox, Spinner } from './components/ui'
import Login from './pages/Login'
import Overview from './pages/Overview'
import Today from './pages/Today'
import Report from './pages/Report'
import Sleep from './pages/Sleep'
import Recovery from './pages/Recovery'
import Activity from './pages/Activity'
import Insights from './pages/Insights'
import ModelsPage from './pages/ModelsPage'
import Suggestions from './pages/Suggestions'
import Research from './pages/Research'
import EvidenceEngine from './pages/EvidenceEngine'
import Settings from './pages/Settings'

const NAV = [
  { id: 'today', label: 'Today', icon: Sun },
  { id: 'settings', label: 'Account', icon: SettingsIcon },
]

// Detail pages, kept out of the way under "More".
const MORE = [
  { id: 'report', label: 'Full analysis', icon: ClipboardList },
  { id: 'overview', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'sleep', label: 'Sleep', icon: Moon },
  { id: 'recovery', label: 'Recovery', icon: HeartPulse },
  { id: 'activity', label: 'Activity', icon: ActivityIcon },
  { id: 'insights', label: 'Insights', icon: Lightbulb },
  { id: 'models', label: 'AI Models', icon: BrainCircuit },
  { id: 'suggestions', label: 'Suggestions', icon: Sparkles },
  { id: 'evidence', label: 'Evidence Engine', icon: BrainCircuit },
  { id: 'research', label: 'Research Library', icon: BookOpen },
]

const RANGES = [30, 90, 180, 365]

export default function App() {
  const params = new URLSearchParams(window.location.search)
  const authError = params.get('auth_error')
  const [session, setSession] = useState(0)
  const me = useAsync(() => api.me(), [session])

  useEffect(() => {
    if (params.has('connected') || params.has('auth_error')) window.history.replaceState({}, '', '/')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (me.loading && !me.data) return <Spinner />
  if ((me.error instanceof HttpError && me.error.status === 401) || !me.data) {
    return <Login onLogin={() => setSession((s) => s + 1)} error={authError && `Sign-in failed (${authError}). Check that the redirect URI in your Oura app is exactly http://localhost:8000/api/auth/callback and try again.`} />
  }
  return <Shell me={me.data} reloadMe={me.reload} onSignedOut={() => setSession((s) => s + 1)} />
}

function Shell({ me, reloadMe, onSignedOut }: { me: Me; reloadMe: () => void; onSignedOut: () => void }) {
  const [page, setPage] = useState('today')
  const [moreOpen, setMoreOpen] = useState(false)
  const [range, setRange] = useState(90)
  const [navOpen, setNavOpen] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [syncMsg, setSyncMsg] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  // Only fetch what the open page needs, so Today stays fast.
  const needs = (ids: string[]) => me.days > 0 && ids.includes(page)
  const needDash = needs(['overview', 'sleep', 'recovery', 'activity', 'insights'])
  const today = useAsync(() => (me.days ? api.today() : Promise.resolve(null)), [version, me.days])
  const dash = useAsync(() => (needDash ? api.dashboard(range) : Promise.resolve(null)), [range, version, needDash])
  const models = useAsync(() => (needs(['overview', 'models']) ? api.models() : Promise.resolve(null)),
    [version, needs(['overview', 'models'])])
  const tips = useAsync(() => (needs(['overview', 'suggestions']) ? api.suggestions() : Promise.resolve(null)),
    [version, needs(['overview', 'suggestions'])])
  const report = useAsync(() => (needs(['report']) ? api.report() : Promise.resolve(null)), [version, needs(['report'])])

  const sync = async () => {
    setSyncing(true); setSyncMsg(null)
    try {
      const r = await api.sync()
      setSyncMsg(r.status === 'ok' ? 'Synced' : `Synced with warnings: ${r.error}`)
      reloadMe(); setVersion((v) => v + 1)
    } catch (e) {
      setSyncMsg((e as Error).message)
    } finally {
      setSyncing(false)
    }
  }

  // Pull new data automatically: on the first visit after connecting, whenever the last sync is
  // older than 30 minutes, and again every 30 minutes while the dashboard stays open.
  useEffect(() => {
    if (me.is_demo || !me.connected) return
    const stale = !me.last_sync || Date.now() - new Date(me.last_sync).getTime() > 30 * 60_000
    if (me.days === 0 || stale) sync()
    const timer = window.setInterval(sync, 30 * 60_000)
    return () => window.clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const go = (p: string) => { setPage(p); setNavOpen(false); window.scrollTo({ top: 0 }) }

  const content = () => {
    if (page === 'research') return <Research />
    if (page === 'evidence') return <EvidenceEngine />
    if (page === 'settings') return <Settings me={me} onSync={sync} syncing={syncing} onSignedOut={onSignedOut} />
    if (!me.days) {
      return syncing ? <Spinner label="Downloading your Oura history… this can take a minute." />
        : <div className="py-16 text-center text-sm text-muted">No data yet. Press <b>Sync</b> to import your Oura history.</div>
    }
    if (page === 'today') {
      if (today.error) return <ErrorBox error={today.error} />
      return today.data ? <Today today={today.data} /> : <Spinner label="Looking at your data…" />
    }
    if (page === 'report') {
      if (report.error) return <ErrorBox error={report.error} />
      return report.data ? <Report report={report.data} /> : <Spinner label="Analysing your data…" />
    }
    if (dash.error) return <ErrorBox error={dash.error} />
    if (!dash.data) return <Spinner />
    switch (page) {
      case 'sleep': return <Sleep dash={dash.data} />
      case 'recovery': return <Recovery dash={dash.data} />
      case 'activity': return <Activity dash={dash.data} age={me.age} />
      case 'insights': return <Insights dash={dash.data} />
      case 'models': return models.data ? <ModelsPage models={models.data} /> : <Spinner label="Training models…" />
      case 'suggestions': return tips.data ? <Suggestions tips={tips.data} /> : <Spinner />
      default: return <Overview dash={dash.data} models={models.data} tips={tips.data} go={go} />
    }
  }

  const showRange = ['overview', 'sleep', 'recovery', 'activity', 'insights'].includes(page)

  return (
    <div className="flex min-h-full">
      <aside className={`fixed inset-y-0 left-0 z-30 w-64 border-r border-line bg-panel transition-transform lg:translate-x-0 ${navOpen ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-16 items-center gap-3 px-5">
          <img src="/favicon.svg" className="h-7 w-7" alt="" />
          <span className="font-semibold">Oura Assistant</span>
          <button className="ml-auto lg:hidden" onClick={() => setNavOpen(false)}><X className="h-5 w-5" /></button>
        </div>
        <nav className="space-y-1 px-3 py-2">
          {NAV.map((n) => <NavItem key={n.id} n={n} active={page === n.id} onClick={() => go(n.id)} />)}
          <button onClick={() => setMoreOpen((o) => !o)}
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-xs text-muted hover:text-slate-300">
            More <ChevronDown className={`ml-auto h-3.5 w-3.5 transition ${moreOpen || MORE.some((m) => m.id === page) ? 'rotate-180' : ''}`} />
          </button>
          {(moreOpen || MORE.some((m) => m.id === page)) &&
            MORE.map((n) => <NavItem key={n.id} n={n} active={page === n.id} onClick={() => go(n.id)} />)}
        </nav>
        <div className="absolute inset-x-0 bottom-0 border-t border-line p-4 text-xs text-muted">
          {me.is_demo ? 'Demo account · sample data' : me.email ?? 'Connected to Oura'}
          {me.last_day && <div className="mt-0.5">Data through {me.last_day}</div>}
        </div>
      </aside>
      {navOpen && <div className="fixed inset-0 z-20 bg-black/50 lg:hidden" onClick={() => setNavOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b border-line bg-bg/85 px-4 backdrop-blur md:px-8">
          <button className="lg:hidden" onClick={() => setNavOpen(true)}><Menu className="h-5 w-5" /></button>
          {showRange && (
            <div className="flex rounded-lg border border-line p-0.5">
              {RANGES.map((r) => (
                <button key={r} onClick={() => setRange(r)}
                  className={`rounded-md px-3 py-1 text-xs ${range === r ? 'bg-panel-2 text-slate-100' : 'text-muted hover:text-slate-200'}`}>
                  {r === 365 ? '1Y' : `${r}D`}
                </button>
              ))}
            </div>
          )}
          <div className="ml-auto flex items-center gap-3">
            {syncMsg && <span className="hidden text-xs text-muted md:inline">{syncMsg}</span>}
            {!me.is_demo && (
              <button onClick={sync} disabled={syncing}
                className="flex items-center gap-2 rounded-lg bg-readiness/15 px-3 py-1.5 text-xs font-medium text-readiness hover:bg-readiness/25">
                {syncing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} Sync
              </button>
            )}
            {me.is_demo && (
              <a href="/api/auth/login" className="rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-slate-900 hover:bg-slate-200">
                Connect your Oura
              </a>
            )}
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1500px] flex-1 p-4 md:p-8">{content()}</main>
      </div>
    </div>
  )
}


function NavItem({ n, active, onClick }: { n: { label: string; icon: typeof Sun }; active: boolean; onClick: () => void }) {
  return (
    <button onClick={onClick}
      className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${active ? 'bg-sleep/15 text-slate-100' : 'text-muted hover:bg-panel-2 hover:text-slate-200'}`}>
      <n.icon className={`h-4 w-4 ${active ? 'text-sleep' : ''}`} /> {n.label}
    </button>
  )
}
