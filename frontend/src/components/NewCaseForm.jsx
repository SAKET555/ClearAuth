import { useState } from 'react'
import { createCase } from '@/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { EXAMPLES } from '@/examples'

export function NewCaseForm({ policies, onCreated }) {
  const [policyId, setPolicyId] = useState('72148')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit() {
    setBusy(true)
    setError('')
    try {
      onCreated((await createCase(policyId, note)).id)
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  const domains = [...new Set(policies.map((policy) => policy.domain.name))]
  const documentName = policies.find((policy) => policy.policy_id === policyId)?.domain.document ?? 'request'
  return (
    <Card>
      <CardHeader>
        <CardTitle>New request</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted-foreground">Load an example:</span>
          {EXAMPLES.map((example) => (
            <Button
              key={example.name}
              variant="outline"
              size="sm"
              onClick={() => {
                setPolicyId(example.policy_id)
                setNote(example.note)
              }}
            >
              {example.name}
            </Button>
          ))}
        </div>
        <select
          aria-label="Policy"
          className="w-full rounded-md border bg-background px-3 py-2 text-sm"
          value={policyId}
          onChange={(event) => setPolicyId(event.target.value)}
        >
          {domains.map((domain) => (
            <optgroup key={domain} label={domain}>
              {policies
                .filter((policy) => policy.domain.name === domain)
                .map((policy) => (
                  <option key={policy.policy_id} value={policy.policy_id}>
                    {policy.policy_id}: {policy.title}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
        <Textarea
          aria-label="Request text"
          className="min-h-32"
          placeholder={`Paste the ${documentName}. Synthetic data only: never paste real personal information.`}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        <Button disabled={busy || note.trim() === ''} onClick={submit}>
          {busy ? 'Reading the request… this can take a minute' : 'Submit'}
        </Button>
        {error && (
          <p role="alert" className="text-sm text-rose-700">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
