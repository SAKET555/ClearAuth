import { useState } from 'react'
import { createCase, type Policy } from '@/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { EXAMPLES } from '@/examples'

export function NewCaseForm({ policies, onCreated }: { policies: Policy[]; onCreated: (id: string) => void }) {
  const [cpt, setCpt] = useState('72148')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit() {
    setBusy(true)
    setError('')
    try {
      onCreated((await createCase(cpt, note)).id)
    } catch (problem) {
      setError((problem as Error).message)
      setBusy(false)
    }
  }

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
                setCpt(example.cpt)
                setNote(example.note)
              }}
            >
              {example.name}
            </Button>
          ))}
        </div>
        <select
          aria-label="Procedure"
          className="w-full rounded-md border bg-background px-3 py-2 text-sm"
          value={cpt}
          onChange={(event) => setCpt(event.target.value)}
        >
          {policies.map((policy) => (
            <option key={policy.cpt} value={policy.cpt}>
              {policy.cpt}: {policy.title}
            </option>
          ))}
        </select>
        <Textarea
          aria-label="Clinical note"
          className="min-h-32"
          placeholder="Clinical note. Synthetic data only: never paste a real patient's note."
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        <Button disabled={busy || note.trim() === ''} onClick={submit}>
          {busy ? 'Reading the note… this can take a minute' : 'Submit'}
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
