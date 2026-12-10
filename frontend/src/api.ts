// The shapes the backend returns (see backend/api.py), and one function per request.

export type Status = 'PROCESSING' | 'AUTO_APPROVED' | 'PENDING_REVIEW' | 'HUMAN_APPROVED' | 'HUMAN_DENIED'
export type Outcome = 'met' | 'not_met' | 'missing'

export interface CaseSummary {
  id: string
  cpt: string
  title: string
  status: Status
  created_at: string
  flagged: boolean
}

export interface Criterion {
  criterion_id: string
  description: string
  outcome: Outcome
  section: string
  reason: string
  quote: string | null
}

export interface Fact {
  value: boolean | number | string | null
  quote: string | null
  status: 'verified' | 'absent' | 'quote_not_found' | 'inconsistent' | 'conflicting'
  note_span: [number, number] | null
}

export interface Result {
  decision: 'APPROVE' | 'PEND'
  reasons: string[]
  criteria: Criterion[]
  facts: Record<string, Fact>
  scan: { matches: { pattern: string; text: string }[] }
  letter: string | null
}

export interface CaseDetail extends CaseSummary {
  note: string
  result: Result | null
  reviewer: string | null
  review_reason: string | null
}

export interface Policy {
  cpt: string
  title: string
  version: string
  sections: Record<string, string>
}

export interface LedgerEntry {
  seq: number
  case_id: string
  event_type: string
  timestamp: string
  actor: string
  payload: Record<string, unknown>
  hash: string
}

export interface ChainCheck {
  valid: boolean
  entries_checked: number
  problem: string | null
}

const TOKEN_KEY = 'clearauth-token'

export function saveToken(token: string) {
  // sessionStorage is emptied when the tab closes.
  sessionStorage.setItem(TOKEN_KEY, token)
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method: body ? 'POST' : 'GET',
    headers: { 'Content-Type': 'application/json', 'X-Access-Token': sessionStorage.getItem(TOKEN_KEY) ?? '' },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    throw new ApiError(response.status, typeof detail === 'string' ? detail : `Request failed (${response.status})`)
  }
  return response.json()
}

export const listCases = () => request<CaseSummary[]>('/cases')
export const getCase = (id: string) => request<CaseDetail>(`/cases/${id}`)
export const createCase = (cpt: string, note: string) => request<CaseDetail>('/cases', { cpt, note })
export const reviewCase = (id: string, action: 'APPROVE' | 'DENY', reviewer: string, reason: string) =>
  request<CaseDetail>(`/cases/${id}/review`, { action, reviewer, reason })
export const listPolicies = () => request<Policy[]>('/policies')
export const listLedger = () => request<LedgerEntry[]>('/ledger')
export const verifyLedger = () => request<ChainCheck>('/ledger/verify')
