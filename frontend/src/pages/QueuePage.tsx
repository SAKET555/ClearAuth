import { useState } from 'react'
import { listCases, listPolicies, type Status } from '@/api'
import { NewCaseForm } from '@/components/NewCaseForm'
import { StatusBadge } from '@/components/StatusBadge'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useData } from '@/useData'

const FILTERS: [string, Status | null][] = [
  ['All', null],
  ['Needs review', 'PENDING_REVIEW'],
  ['Auto-approved', 'AUTO_APPROVED'],
]

export function QueuePage() {
  const cases = useData(listCases)
  const policies = useData(listPolicies)
  const [filter, setFilter] = useState<Status | null>(null)
  if (cases.error) throw cases.error
  if (!cases.data) return <p>Loading…</p>

  const all = cases.data
  const matching = (status: Status | null) => all.filter((item) => !status || item.status === status)
  return (
    <div className="space-y-6">
      <NewCaseForm
        policies={policies.data ?? []}
        onCreated={(id) => {
          window.location.hash = `case/${id}`
        }}
      />
      <Card>
        <CardContent className="space-y-3">
          <div className="flex gap-2">
            {FILTERS.map(([label, status]) => (
              <Button
                key={label}
                size="sm"
                variant={filter === status ? 'default' : 'outline'}
                aria-pressed={filter === status}
                onClick={() => setFilter(status)}
              >
                {label} ({matching(status).length})
              </Button>
            ))}
          </div>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Status</TableHead>
                <TableHead>Procedure</TableHead>
                <TableHead>Received</TableHead>
                <TableHead>Case</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {matching(filter).map((item) => (
                <TableRow key={item.id}>
                  <TableCell className="space-x-2">
                    <StatusBadge status={item.status} />
                    {item.flagged && <Badge variant="destructive">Possible injection</Badge>}
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {item.cpt}: {item.title}
                  </TableCell>
                  <TableCell>{new Date(item.created_at).toLocaleString()}</TableCell>
                  <TableCell>
                    <a className="font-medium underline" href={`#case/${item.id}`}>
                      Open {item.id.slice(0, 6)}
                    </a>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {matching(filter).length === 0 && <p className="text-muted-foreground">No cases here yet.</p>}
        </CardContent>
      </Card>
    </div>
  )
}
