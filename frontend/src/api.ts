export type Status = 'supported' | 'contradicted' | 'missing' | 'unclear' | 'expert_only'
export type Kind = 'presence' | 'measurement' | 'identity' | 'date' | 'expert_only'
export interface Observation {
  claim_id: string; visible: boolean | null; value: number | string | null; unit: string | null
  display: string | null; confidence: number; hedged: boolean; locator: string
}
export interface Evidence {
  id: string; source: 'photo' | 'speech'; captured_at: string | null; text: string | null; heard?: string | null
  issues: string[]; reader: string | null; observations: Observation[]
}
export interface Claim {
  claim_id: string; statement: string; name: string; kind: Kind; status: Status; reason: string
  explanation: string; value: number | string | null; unit: string | null; evidence: string[]; details: Record<string, string>
}
export interface Message {
  who: 'copilot' | 'worker' | 'reviewer'; at: string; text?: string; photo?: string; claims?: string[]
  skipped?: string; refused?: boolean; decision?: string
}
/** Words a speech service heard. They count for nothing until the worker confirms them. */
export interface Heard { id: string; text: string; numbers: string[] }
export type Phase = 'open' | 'submitted' | 'accepted' | 'taken_over'
export type Outcome = 'evidence_complete' | 'evidence_incomplete' | 'needs_expert_review'
export interface CaseView {
  case: string; phase: Phase; lang: 'hi-en' | 'en'; outcome: Outcome; notice: string; simulated: boolean; demo_speech: boolean
  ticket: { id: string; title: string; assigned_at: string; lat: number | null; lon: number | null; fields: Record<string, string> }
  task_pack: { id: string; version: string; name: string }
  ask: { claim: string; reason: string; text: string } | null
  claims: Claim[]; messages: Message[]; pending?: Heard[]; evidence: Evidence[]; questions_refused: string[]
  past_disagreements: { claim: string; reason: string; text: string }[]
  reviews: { decision: string; note: string; reviewer: string; at: string }[]
  ledger: { entries: number; last_hash: string; intact: boolean }
  opened_at: string; updated_at: string
}
export interface Job { id: string; title: string; site: string; pack: string; started: boolean }
export interface CaseRow { id: string; title: string; phase: Phase; outcome: Outcome; open: number; simulated: boolean; updated_at: string }

/** The server answered and said no. A failed connection throws a plain TypeError instead. */
export class Refused extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}

export async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api${path}`, init)
  if (r.status >= 502) throw new TypeError('server unreachable')
  if (!r.ok) {
    const body = await r.json().catch(() => null)
    throw new Refused(typeof body?.detail === 'string' ? body.detail : 'That could not be saved. Check it and try again.', r.status)
  }
  return r.json()
}

export const post = <T,>(path: string, body: unknown = {}) =>
  call<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

const key = (id: string) => `case:${id}`
export const remember = (v: CaseView) => { try { localStorage.setItem(key(v.case), JSON.stringify(v)) } catch { /* storage full */ } return v }
export async function getCase(id: string): Promise<CaseView> {
  try { return remember(await call<CaseView>(`/cases/${id}`)) } catch (e) {
    const saved = localStorage.getItem(key(id))
    if (!(e instanceof Refused) && saved) return JSON.parse(saved)
    throw e
  }
}
