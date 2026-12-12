import { Badge } from '@/components/ui/badge'

// Every badge has words as well as a colour, so it does not depend on seeing colours.
// Each entry is [label, colour classes].
const STATUS = {
  PROCESSING: ['Processing', 'bg-slate-100 text-slate-700'],
  AUTO_APPROVED: ['Auto-approved', 'bg-emerald-100 text-emerald-900'],
  PENDING_REVIEW: ['Needs review', 'bg-amber-100 text-amber-900'],
  HUMAN_APPROVED: ['Approved by reviewer', 'bg-sky-100 text-sky-900'],
  HUMAN_DENIED: ['Denied by reviewer', 'bg-rose-100 text-rose-900'],
}
const OUTCOME = {
  met: ['Met', 'bg-emerald-100 text-emerald-900'],
  not_met: ['Not met', 'bg-rose-100 text-rose-900'],
  missing: ['Missing', 'bg-amber-100 text-amber-900'],
}

export function StatusBadge({ status }) {
  const [label, color] = STATUS[status]
  return <Badge className={color}>{label}</Badge>
}

export function OutcomeBadge({ outcome }) {
  const [label, color] = OUTCOME[outcome]
  return <Badge className={color}>{label}</Badge>
}
