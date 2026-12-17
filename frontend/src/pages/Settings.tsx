import { useState } from 'react'
import { Loader2, LogOut, RefreshCw, Trash2 } from 'lucide-react'
import { api, type Me } from '../api'
import { Badge, Card, CardTitle, PageHeader } from '../components/ui'

export default function Settings({ me, onSync, syncing, onSignedOut }: {
  me: Me; onSync: () => void; syncing: boolean; onSignedOut: () => void
}) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)

  const remove = async () => {
    setBusy(true)
    try { await api.deleteAccount(); onSignedOut() } finally { setBusy(false) }
  }

  return (
    <>
      <PageHeader title="Account" subtitle="Your connection, data and privacy" />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardTitle title="Oura connection" />
          <dl className="grid grid-cols-[140px_1fr] gap-y-2 text-sm">
            <dt className="text-muted">Account</dt><dd>{me.is_demo ? <Badge color="#fbbf24">Demo data</Badge> : (me.email ?? 'Oura user')}</dd>
            <dt className="text-muted">Status</dt><dd>{me.connected ? <Badge color="#34d399">Connected</Badge> : <Badge>Not connected</Badge>}</dd>
            <dt className="text-muted">Data range</dt><dd>{me.first_day ?? '–'} → {me.last_day ?? '–'} ({me.days} days)</dd>
            <dt className="text-muted">Last sync</dt><dd>{me.last_sync ? new Date(me.last_sync).toLocaleString() : '–'}</dd>
            {me.last_sync_error && <><dt className="text-muted">Last error</dt><dd className="text-red-300">{me.last_sync_error}</dd></>}
          </dl>
          {!me.is_demo && (
            <button onClick={onSync} disabled={syncing}
              className="mt-5 flex items-center gap-2 rounded-lg bg-readiness/15 px-4 py-2 text-sm font-medium text-readiness hover:bg-readiness/25">
              {syncing ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} Sync now
            </button>
          )}
        </Card>

        <Card>
          <CardTitle title="Privacy" subtitle="Your data is only used to compute your own dashboard" />
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-300">
            <li>Oura tokens are encrypted at rest.</li>
            <li>Models are trained per user. Your data is never pooled with other users' data.</li>
            <li>Deleting your account removes all synced data immediately.</li>
          </ul>
          <div className="mt-5 flex flex-wrap gap-3">
            <button onClick={async () => { await api.logout(); onSignedOut() }}
              className="flex items-center gap-2 rounded-lg border border-line px-4 py-2 text-sm hover:border-slate-400">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
            {!confirm ? (
              <button onClick={() => setConfirm(true)}
                className="flex items-center gap-2 rounded-lg border border-red-500/40 px-4 py-2 text-sm text-red-300 hover:bg-red-500/10">
                <Trash2 className="h-4 w-4" /> Delete account and data
              </button>
            ) : (
              <button onClick={remove} disabled={busy}
                className="flex items-center gap-2 rounded-lg bg-red-500 px-4 py-2 text-sm font-medium text-white hover:bg-red-600">
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />} Confirm permanent deletion
              </button>
            )}
          </div>
        </Card>
      </div>
    </>
  )
}
