// One function per backend request (see backend/api.py).
//
// What the backend returns, in short:
//   case summary:  { id, policy_id, title, status, created_at, flagged }
//                  status is PROCESSING, AUTO_APPROVED, PENDING_REVIEW, HUMAN_APPROVED or HUMAN_DENIED
//   case detail:   a summary plus { note, result, reviewer, review_reason }. result is null until processing ends.
//   result:        { decision: 'APPROVE' or 'PEND', reasons, criteria, facts, scan: { matches }, letter }
//   criterion:     { criterion_id, description, outcome: 'met', 'not_met' or 'missing', section, reason, quote }
//   fact:          { value, quote, status, note_span: [start, end] or null }
//   policy:        { policy_id, title, version, sections: { '2.1': 'text', ... },
//                    domain: { name, organisation, document, recipient }, limits: [{ criterion_id, description, value }] }
//   what-if:       { cases_checked, cases_skipped, approved_before, approved_after,
//                    changed: [{ case_id, before, after, status, reasons }] }
//   ledger entry:  { seq, case_id, event_type, timestamp, actor, payload, hash }
//   chain check:   { valid, entries_checked, problem }

const TOKEN_KEY = 'clearauth-token'

export function saveToken(token) {
  // sessionStorage is emptied when the tab closes.
  sessionStorage.setItem(TOKEN_KEY, token)
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function request(path, body) {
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

export const listCases = () => request('/cases')
export const getCase = (id) => request(`/cases/${id}`)
export const createCase = (policy_id, note) => request('/cases', { policy_id, note })
// action is 'APPROVE' or 'DENY'.
export const reviewCase = (id, action, reviewer, reason) => request(`/cases/${id}/review`, { action, reviewer, reason })
export const listPolicies = () => request('/policies')
// limits is { criterion_id: number }. Nothing is saved.
export const askWhatIf = (policy_id, limits) => request(`/policies/${policy_id}/what-if`, { limits })
export const listLedger = () => request('/ledger')
export const verifyLedger = () => request('/ledger/verify')
