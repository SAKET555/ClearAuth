import { listLedger, verifyLedger } from '@/api'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { useData } from '@/useData'

export function AuditPage() {
  const entries = useData(listLedger)
  const check = useData(verifyLedger)
  const error = entries.error ?? check.error
  if (error) throw error
  if (!entries.data || !check.data) return <p>Loading…</p>

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">Audit trail</h1>
        {check.data.valid ? (
          <Badge className="bg-emerald-100 text-emerald-900">
            Chain verified ({check.data.entries_checked} entries)
          </Badge>
        ) : (
          <Badge variant="destructive">Chain broken: {check.data.problem}</Badge>
        )}
      </div>
      <p className="text-sm text-muted-foreground">
        Each entry contains the hash of the one before it, so editing an old entry breaks the chain. This makes
        tampering visible. It does not make it impossible.
      </p>
      <Card>
        <CardContent>
          <ol className="space-y-4 border-l pl-6">
            {entries.data.toReversed().map((entry) => (
              <li key={entry.seq}>
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <span className="font-medium">
                    {entry.seq}. {entry.event_type.replaceAll('_', ' ').toLowerCase()}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {new Date(entry.timestamp).toLocaleString()} · {entry.actor} ·{' '}
                    <a className="underline" href={`#case/${entry.case_id}`}>
                      case {entry.case_id.slice(0, 6)}
                    </a>{' '}
                    · <code>{entry.hash.slice(0, 12)}</code>
                  </span>
                </div>
                <details className="text-sm">
                  <summary className="cursor-pointer text-muted-foreground">Details</summary>
                  <pre className="overflow-x-auto rounded bg-muted p-3">{JSON.stringify(entry.payload, null, 2)}</pre>
                </details>
              </li>
            ))}
          </ol>
          {entries.data.length === 0 && <p className="text-muted-foreground">Nothing recorded yet.</p>}
        </CardContent>
      </Card>
    </div>
  )
}
