import { useState } from 'react'
import { askWhatIf, listPolicies } from '@/api'
import { StatusBadge } from '@/components/StatusBadge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useData } from '@/useData'

export function WhatIfPage() {
  const policies = useData(listPolicies)
  const [chosen, setChosen] = useState(null)
  if (policies.error) throw policies.error
  if (!policies.data) return <p>Loading…</p>

  const adjustable = policies.data.filter((policy) => policy.limits.length > 0)
  const policy = adjustable.find((candidate) => candidate.policy_id === chosen) ?? adjustable[0]
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">What if a rule were different?</h1>
        <p className="text-sm text-muted-foreground">
          Decides past cases again with other limits. The facts are already verified, so no LLM is used. Nothing is
          saved.
        </p>
      </div>
      <select
        aria-label="Policy"
        className="w-full rounded-md border bg-background px-3 py-2 text-sm"
        value={policy.policy_id}
        onChange={(event) => setChosen(event.target.value)}
      >
        {adjustable.map((candidate) => (
          <option key={candidate.policy_id} value={candidate.policy_id}>
            {candidate.domain.name}: {candidate.title}
          </option>
        ))}
      </select>
      {/* The key starts the form fresh for each policy, so limits never carry over to another one. */}
      <Question key={policy.policy_id} policy={policy} />
    </div>
  )
}

function Question({ policy }) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(policy.limits.map((limit) => [limit.criterion_id, String(limit.value)])),
  )
  const [answer, setAnswer] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function compare() {
    setBusy(true)
    setError('')
    setAnswer(null)
    try {
      const limits = Object.fromEntries(Object.entries(values).map(([id, value]) => [id, Number(value)]))
      setAnswer(await askWhatIf(policy.policy_id, limits))
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Try other limits</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {policy.limits.map((limit) => (
            <label key={limit.criterion_id} className="flex flex-wrap items-center gap-3 text-sm">
              <Input
                type="number"
                min="0"
                className="w-24"
                value={values[limit.criterion_id]}
                onChange={(event) => {
                  setValues({ ...values, [limit.criterion_id]: event.target.value })
                  // The old answer belongs to the old numbers.
                  setAnswer(null)
                }}
              />
              Today: {limit.description}
            </label>
          ))}
          <Button disabled={busy || Object.values(values).some((value) => value === '')} onClick={compare}>
            Compare with today&apos;s policy
          </Button>
          {error && (
            <p role="alert" className="text-sm text-rose-700">
              {error}
            </p>
          )}
        </CardContent>
      </Card>
      {answer && <Answer answer={answer} />}
    </>
  )
}

function Answer({ answer }) {
  const overruled = answer.changed.filter((item) => item.after === 'APPROVE' && item.status === 'HUMAN_DENIED').length
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Approved automatically: {answer.approved_before} today, {answer.approved_after} with these limits
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3" aria-live="polite">
        <p className="text-sm text-muted-foreground">
          {answer.cases_checked} past cases checked, {answer.changed.length} would change.
          {answer.cases_skipped > 0 && ` ${answer.cases_skipped} skipped because they have no verified facts.`}
        </p>
        {overruled > 0 && (
          <p role="alert" className="rounded-lg border border-rose-300 bg-rose-50 p-4 text-sm text-rose-900">
            <strong>Careful.</strong> These limits would automatically approve {overruled} of the cases that a person
            denied.
          </p>
        )}
        {answer.changed.length > 0 && (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Case</TableHead>
                <TableHead>What happened</TableHead>
                <TableHead>With these limits</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {answer.changed.map((item) => (
                <TableRow key={item.case_id}>
                  <TableCell>
                    <a className="font-medium underline" href={`#case/${item.case_id}`}>
                      {item.case_id.slice(0, 6)}
                    </a>
                  </TableCell>
                  <TableCell>
                    <StatusBadge status={item.status} />
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {item.after === 'APPROVE'
                      ? 'Approved automatically'
                      : `Sent to a person: ${item.reasons.join('; ')}`}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  )
}
