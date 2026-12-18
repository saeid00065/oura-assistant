import type { Today as TodayData } from '../api'

const MOOD_COLOR = { good: '#34d399', normal: '#818cf8', low: '#fbbf24' }

export default function Today({ today }: { today: TodayData }) {
  const s = today.status
  const day = new Date(`${today.day}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })
  const vs = s.sleep_vs_usual_min
  return (
    <div className="mx-auto max-w-xl space-y-10 py-6">
      <section>
        <p className="text-xs uppercase tracking-wider text-muted">{day}</p>
        <h1 className="mt-2 text-2xl font-semibold leading-snug" style={{ color: MOOD_COLOR[s.mood] }}>{s.advice}</h1>
        <p className="mt-2 text-sm text-muted">
          Readiness {s.readiness ?? '–'} (usual {s.usual_readiness ?? '–'})
          {s.sleep && <> · slept {s.sleep}{vs != null && Math.abs(vs) >= 10 && ` (${vs > 0 ? '+' : '−'}${Math.abs(vs)} min vs usual)`}</>}
        </p>
        {!today.fresh && (
          <p className="mt-2 text-xs text-amber-300/80">Last night isn't here yet. Open the Oura app so your ring syncs.</p>
        )}
      </section>

      <section>
        <h2 className="mb-4 text-xs uppercase tracking-wider text-muted">Do today</h2>
        <ol className="space-y-6">
          {today.actions.map((a, i) => (
            <li key={a.id} className="flex gap-4">
              <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-panel-2 text-sm font-semibold">
                {i + 1}
              </span>
              <div>
                <p className="text-lg font-medium text-slate-100">{a.title}</p>
                <p className="mt-1 text-sm leading-relaxed text-slate-400">{a.why}</p>
                {a.source && (
                  <a href={a.source.url ?? '#'} target="_blank" rel="noreferrer" title={a.source.title}
                    className="mt-1 inline-block text-xs text-muted hover:text-sleep">
                    Research: {a.source.label} ↗
                  </a>
                )}
              </div>
            </li>
          ))}
        </ol>
      </section>

      {today.week.length > 0 && (
        <section>
          <h2 className="mb-3 text-xs uppercase tracking-wider text-muted">
            Bedtime goal, last 7 nights · {today.week.filter((w) => w.hit).length}/7
          </h2>
          <div className="flex gap-2">
            {today.week.map((w, i) => (
              <div key={i} className="flex flex-1 flex-col items-center gap-1.5">
                <span className={`h-3 w-3 rounded-full ${w.hit ? 'bg-hrv' : w.hit === false ? 'bg-line' : 'border border-line'}`} />
                <span className="text-[11px] text-muted">{w.night}</span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
