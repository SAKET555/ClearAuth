import { useCallback, useState } from 'react'
import { getCase, listPolicies } from '@/api'
import { CriteriaTable } from '@/components/CriteriaTable'
import { NoteView } from '@/components/NoteView'
import { ReviewPanel } from '@/components/ReviewPanel'
import { StatusBadge } from '@/components/StatusBadge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useData } from '@/useData'

export function CasePage({ id }) {
  const loaded = useData(useCallback(() => getCase(id), [id]))
  const policies = useData(listPolicies)
  const [reviewed, setReviewed] = useState(null)
  const [section, setSection] = useState(null)
  if (loaded.error) throw loaded.error
  const item = reviewed ?? loaded.data
  if (!item) return <p>Loading…</p>

  const { result } = item
  const policy = policies.data?.find((candidate) => candidate.policy_id === item.policy_id)
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">
          {item.policy_id}: {item.title}
        </h1>
        <StatusBadge status={item.status} />
      </div>

      {item.flagged && (
        <div role="alert" className="rounded-lg border border-rose-300 bg-rose-50 p-4 text-rose-900">
          <strong>Possible injection.</strong> This request contains text that may be trying to give the system
          instructions, so it cannot be approved automatically. Found:{' '}
          {result?.scan.matches.map((match) => `“${match.text}”`).join(', ')}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="first-letter:uppercase">{policy?.domain.document ?? 'Request'}</CardTitle>
            </CardHeader>
            <CardContent>
              <NoteView note={item.note} facts={result?.facts ?? {}} />
              <p className="mt-3 text-sm text-muted-foreground">Highlighted text is verified evidence.</p>
            </CardContent>
          </Card>
          {result?.letter && (
            <Card>
              <CardHeader>
                <CardTitle>Draft letter to the {policy?.domain.recipient.toLowerCase() ?? 'sender'}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="mb-3 text-sm text-muted-foreground">Written by an LLM. Check it before sending.</p>
                <p className="whitespace-pre-wrap">{result.letter}</p>
              </CardContent>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          {item.status === 'PENDING_REVIEW' && <ReviewPanel caseId={item.id} onDone={setReviewed} />}
          {item.reviewer && (
            <Card>
              <CardHeader>
                <CardTitle>Reviewed by {item.reviewer}</CardTitle>
              </CardHeader>
              <CardContent>{item.review_reason || 'No reason given.'}</CardContent>
            </Card>
          )}
          <Card>
            <CardHeader>
              <CardTitle>Policy check</CardTitle>
            </CardHeader>
            <CardContent>
              {result && result.criteria.length > 0 ? (
                <CriteriaTable criteria={result.criteria} onOpenSection={setSection} />
              ) : (
                <p>{result?.reasons.join('; ') ?? 'Not finished yet.'}</p>
              )}
              {section && (
                <div aria-live="polite" className="mt-4 rounded-lg bg-muted p-4 text-sm whitespace-pre-wrap">
                  {/* The text is Markdown. Only its heading marks need removing. */}
                  {policy?.sections[section]?.replace(/^#+ /, '') ?? 'This section could not be loaded.'}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
