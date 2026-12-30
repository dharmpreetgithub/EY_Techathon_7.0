import { CaseView, Claim, Outcome, Phase, Status } from './api'

export const STATUS: Record<Status, [string, string]> = {
  supported: ['✓', 'Supported'], contradicted: ['≠', "Doesn't match"], unclear: ['?', 'Unclear'],
  missing: ['○', 'Not yet'], expert_only: ['→', 'Reviewer decides'],
}
export const OUTCOME: Record<Outcome, string> = {
  evidence_complete: 'Evidence complete', evidence_incomplete: 'Evidence incomplete', needs_expert_review: 'Needs expert review',
}
export const PHASE: Record<Phase, string> = {
  open: 'With technician', submitted: 'Waiting for review', accepted: 'Evidence accepted', taken_over: 'Taken over by reviewer',
}
export const Mark = ({ s }: { s: Status }) => (
  <span className={`mark ${s}`}><i aria-hidden>{STATUS[s][0]}</i>{STATUS[s][1]}</span>
)
export const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : 'No time'

const LABEL: Record<string, string> = { spoken: 'You said', photo: 'Photo shows', ticket: 'Ticket says', measured: 'Recorded', limit: 'Limit', needed: 'Needed' }
const PAIRS: Record<string, [string, string]> = {
  speech_photo_disagree: ['spoken', 'photo'], ticket_mismatch: ['ticket', 'photo'], lookalike_chars: ['ticket', 'photo'],
  out_of_limit: ['measured', 'limit'], unit_mismatch: ['photo', 'needed'],
}
/** The two values that disagree, side by side. */
export function Clash({ claim, reviewer = false }: { claim: Claim; reviewer?: boolean }) {
  const pair = PAIRS[claim.reason]
  if (!pair) return null
  return (
    <dl className="clash">
      {pair.map((k) => (
        <div key={k}><dt>{reviewer && k === 'spoken' ? 'Technician said' : LABEL[k]}</dt><dd>{claim.details[k]}</dd></div>
      ))}
    </dl>
  )
}
export const Simulated = ({ v }: { v: CaseView }) => <>
  {v.simulated && <p className="sim" role="note"><b>Simulated readings.</b> Photo values in this job were typed for a demonstration, not read from the photo.</p>}
  {v.demo_speech && <p className="sim" role="note"><b>Demo speech.</b> Some words in this job were picked from a list, not heard from a voice.</p>}
</>
