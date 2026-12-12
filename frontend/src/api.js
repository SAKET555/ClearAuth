// One function per backend request (see backend/api.py).
//
// What the backend returns, in short:
//   case summary:  { id, cpt, title, status, created_at, flagged }
//                  status is PROCESSING, AUTO_APPROVED, PENDING_REVIEW, HUMAN_APPROVED or HUMAN_DENIED
//   case detail:   a summary plus { note, result, reviewer, review_reason }. result is null until processing ends.
//   result:        { decision: 'APPROVE' or 'PEND', reasons, criteria, facts, scan: { matches }, letter }
//   criterion:     { criterion_id, description, outcome: 'met', 'not_met' or 'missing', section, reason, quote }
//   fact:          { value, quote, status, note_span: [start, end] or null }
//   policy:        { cpt, title, version, sections: { '2.1': 'text', ... } }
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
export const createCase = (cpt, note) => request('/cases', { cpt, note })
// action is 'APPROVE' or 'DENY'.
export const reviewCase = (id, action, reviewer, reason) => request(`/cases/${id}/review`, { action, reviewer, reason })
export const listPolicies = () => request('/policies')
export const listLedger = () => request('/ledger')
export const verifyLedger = () => request('/ledger/verify')
