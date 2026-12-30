import { useCallback, useEffect, useState } from 'react'
import { call, CaseRow, CaseView, Claim, Evidence, post, Refused } from './api'
import { Clash, Mark, OUTCOME, PHASE, Simulated, when } from './parts'

const RANK = { contradicted: 0, unclear: 1, missing: 2, expert_only: 3, supported: 4 }
const sorted = (cs: Claim[]) => [...cs].sort((a, b) => RANK[a.status] - RANK[b.status])
const about = (v: CaseView, claim: string) => v.evidence.filter((e) => e.observations.some((o) => o.claim_id === claim))

function readAs(e: Evidence, claim: string) {
  const o = e.observations.find((x) => x.claim_id === claim)!
  const what = o.value !== null ? `${o.value}${o.unit ? ` ${o.unit}` : ''}` : o.visible === null ? 'Nothing read' : e.source === 'speech' ? (o.visible ? 'Done' : 'Not done') : o.visible ? 'Item visible' : 'Item not visible'
  return e.reader === 'simulated' ? `${what} (simulated)` : e.reader === 'demo' ? `${what} (demo speech)` : what
}

function EvidenceList({ v, claim }: { v: CaseView; claim: Claim }) {
  const list = about(v, claim.claim_id), used = new Set(claim.evidence.map((r) => r.split('#')[0]))
  if (!list.length) return <p className="fine">No evidence was given for this.</p>
  return <ul className="proof">{list.map((e) => (
    <li key={e.id} className={used.has(e.id) ? 'used' : ''}>
      {e.source === 'photo' ? <a href={`/api/cases/${v.case}/photos/${e.id}`} target="_blank" rel="noreferrer"><img src={`/api/cases/${v.case}/photos/${e.id}`} alt={`Photo for ${claim.name}`} /></a> : <blockquote>“{e.text}”{e.heard && <small>Corrected by the technician. The app first heard: “{e.heard}”</small>}</blockquote>}
      <dl><div><dt>Read as</dt><dd>{readAs(e, claim.claim_id)}</dd></div>
        {e.source === 'photo' && <div><dt>Taken</dt><dd>{when(e.captured_at)}</dd></div>}
        {e.issues.length > 0 && <div><dt>Problem</dt><dd>{e.issues.join(', ')}</dd></div>}
        <div><dt>Used in result</dt><dd>{used.has(e.id) ? 'Yes' : 'No, replaced or set aside'}</dd></div></dl>
    </li>))}</ul>
}

export function Review({ id }: { id?: string }) {
  const [rows, setRows] = useState<CaseRow[] | null>(null)
  const [v, setV] = useState<CaseView | null>(null)
  const [pick, setPick] = useState('')
  const [note, setNote] = useState('')
  const [name, setName] = useState(localStorage.getItem('reviewer') ?? '')
  const [error, setError] = useState('')
  const list = useCallback(() => call<CaseRow[]>('/cases').then(setRows).catch(() => setError('Jobs could not be loaded. Reload to try again.')), [])
  useEffect(() => { list() }, [list])
  useEffect(() => {
    setV(null); setNote(''); setError('')
    if (id) call<CaseView>(`/cases/${id}`).then((x) => { setV(x); setPick(sorted(x.claims)[0].claim_id) }).catch(() => setError('This job could not be loaded.'))
  }, [id])
  const decide = async (decision: string) => {
    setError('')
    if (!name.trim()) return setError('Enter your name first.')
    localStorage.setItem('reviewer', name.trim())
    try { setV(await post<CaseView>(`/cases/${id}/review`, { decision, note, reviewer: name.trim() })); setNote(''); list() } catch (e) {
      setError(e instanceof Refused ? e.message : 'The server could not be reached. Nothing was saved.')
    }
  }
  const claim = v?.claims.find((c) => c.claim_id === pick)
  return (
    <div className={`review ${id ? 'has' : ''}`}>
      <nav aria-label="Jobs"><header className="bar"><b className="brand">Review</b><a href="#/">Technician</a></header>
        {rows?.length === 0 && <p className="fine">No jobs have been started yet.</p>}
        <ul>{rows?.map((r) => <li key={r.id}><a href={`#/review/${r.id}`} aria-current={r.id === id ? 'page' : undefined}>
          <b>{r.title}</b><small>{r.id}, {when(r.updated_at)}</small><span>{PHASE[r.phase]}{r.open > 0 && `, ${r.open} open`}</span></a></li>)}</ul></nav>
      <main>
        {!id && <p className="empty">Choose a job to see its evidence.</p>}
        {error && !v && <p className="error" role="alert">{error}</p>}
        {v && <>
          <header className="head"><a className="back" href="#/review">← All jobs</a><h1>{v.ticket.title}</h1>
            <p>{v.case}, assigned {when(v.ticket.assigned_at)}. {PHASE[v.phase]}.</p>
            <p className={`outcome ${v.outcome}`}>{OUTCOME[v.outcome]}</p><a href={`#/dossier/${v.case}`}>Open printable dossier</a></header>
          <Simulated v={v} />
          <div className="split">
            <ul className="claims" aria-label="Claims">{sorted(v.claims).map((c) => <li key={c.claim_id}><button aria-pressed={c.claim_id === pick} onClick={() => setPick(c.claim_id)}><Mark s={c.status} /><span>{c.statement}</span></button></li>)}</ul>
            {claim && <section className="detail"><h2>{claim.statement}</h2><p>{claim.explanation}</p><Clash claim={claim} reviewer />
              {claim.kind !== 'expert_only' && <EvidenceList v={v} claim={claim} />}</section>}
          </div>
          {v.questions_refused.length > 0 && <section className="asked"><h2>Questions for you</h2><p>The technician asked these. The copilot did not answer.</p><ul>{v.questions_refused.map((q, i) => <li key={i}>“{q}”</li>)}</ul></section>}
          {v.phase === 'submitted' && <section className="decide"><h2>Your decision</h2>
            <label className="field">Your name<input value={name} maxLength={80} onChange={(e) => setName(e.target.value)} /></label>
            <label className="field">Note to the technician<textarea rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} /></label>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="row"><button className="main" onClick={() => decide('accept')}>Accept evidence</button><button onClick={() => decide('return')}>Send back</button><button onClick={() => decide('take_over')}>Take over</button></div>
            <p className="fine">Accepting means the evidence is enough for your review. It does not certify safety.</p></section>}
          {v.phase === 'open' && <p className="fine">The technician is still working. You can decide once they send it.</p>}
        </>}
      </main>
    </div>
  )
}

export function Dossier({ id }: { id: string }) {
  const [v, setV] = useState<CaseView | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { call<CaseView>(`/cases/${id}`).then(setV).catch(() => setError('This dossier could not be loaded.')) }, [id])
  if (!v) return <main className="dossier"><p>{error || 'Loading…'}</p></main>
  return (
    <main className="dossier">
      <p className="noprint row"><a href={`#/review/${id}`}>← Back to review</a><button className="main" onClick={() => print()}>Print or save as PDF</button></p>
      <h1>Evidence dossier: {v.ticket.title}</h1>
      <p>{v.case}. {v.task_pack.name}, version {v.task_pack.version}. Assigned {when(v.ticket.assigned_at)}, last updated {when(v.updated_at)}.</p>
      <p className={`outcome ${v.outcome}`}>{OUTCOME[v.outcome]}</p><p><b>{v.notice}</b></p>
      <Simulated v={v} />
      {sorted(v.claims).map((c) => <section key={c.claim_id}><h2>{c.statement}</h2><p><Mark s={c.status} /> {c.explanation}</p><Clash claim={c} reviewer />{c.kind !== 'expert_only' && <EvidenceList v={v} claim={c} />}</section>)}
      {v.past_disagreements.length > 0 && <section><h2>Disagreements raised during the job</h2><ul className="past">{v.past_disagreements.map((d, i) => <li key={i}>{v.claims.find((c) => c.claim_id === d.claim)?.name}: “{d.text}”</li>)}</ul></section>}
      {v.questions_refused.length > 0 && <section><h2>Questions left for the reviewer</h2><ul>{v.questions_refused.map((q, i) => <li key={i}>“{q}”</li>)}</ul></section>}
      {v.reviews.length > 0 && <section><h2>Review history</h2><ul>{v.reviews.map((r, i) => <li key={i}>{when(r.at)}, {r.reviewer}: {r.decision === 'accept' ? 'accepted the evidence' : r.decision === 'return' ? 'sent back' : 'took over'}{r.note && `. ${r.note}`}</li>)}</ul></section>}
      <p className="fine">Record of {v.ledger.entries} entries, {v.ledger.intact ? 'chain intact' : 'CHAIN BROKEN: entries were changed'}. Last entry {v.ledger.last_hash.slice(0, 16)}.</p>
    </main>
  )
}
