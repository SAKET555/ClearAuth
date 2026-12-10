import { useState } from 'react'
import { type CaseDetail, reviewCase } from '@/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'

/** Only a person can deny, and only with a reason. The backend checks this again. */
export function ReviewPanel({ caseId, onDone }: { caseId: string; onDone: (updated: CaseDetail) => void }) {
  const [reviewer, setReviewer] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function decide(action: 'APPROVE' | 'DENY') {
    setBusy(true)
    setError('')
    try {
      onDone(await reviewCase(caseId, action, reviewer, reason))
    } catch (problem) {
      setError((problem as Error).message)
      setBusy(false)
    }
  }

  const hasName = reviewer.trim() !== ''
  const hasReason = reason.trim() !== ''
  return (
    <Card>
      <CardHeader>
        <CardTitle>Your decision</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <Input
          aria-label="Your name"
          placeholder="Your name"
          value={reviewer}
          onChange={(event) => setReviewer(event.target.value)}
        />
        <Textarea
          aria-label="Reason"
          placeholder="Reason (required to deny)"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
        <div className="flex gap-2">
          <Button disabled={busy || !hasName} onClick={() => decide('APPROVE')}>
            Approve
          </Button>
          <Button variant="destructive" disabled={busy || !hasName || !hasReason} onClick={() => decide('DENY')}>
            Deny
          </Button>
        </div>
        {error && (
          <p role="alert" className="text-sm text-rose-700">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
