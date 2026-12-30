import { FormEvent, useCallback, useEffect, useRef, useState } from 'react'
import { call, CaseView, getCase, Heard, post, Refused, remember } from './api'
import { Clash, Mark, OUTCOME, PHASE, Simulated } from './parts'
import { PhotoSheet, Taken } from './PhotoSheet'
import { add, Capture, flush, waiting } from './queue'
import { Confirm } from './Confirm'
import { canListen, canRecord, hush, listen, record, speak, speakFrom } from './voice'

const newId = () => crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`
const where = () => new Promise<Record<string, string>>((ok) => navigator.geolocation?.getCurrentPosition(
  (p) => ok({ lat: String(p.coords.latitude), lon: String(p.coords.longitude) }), () => ok({}), { timeout: 5000, maximumAge: 60000 }) ?? ok({}))

export function Worker({ id }: { id: string }) {
  const [v, setV] = useState<CaseView | null>(null)
  const [error, setError] = useState('')
  const [queued, setQueued] = useState(0)
  const [heard, setHeard] = useState<string | null>(null)       // null = not listening
  const [draft, setDraft] = useState<(Heard & { confidence: number }) | null>(null)   // heard by the browser, not confirmed yet
  const [settled, setSettled] = useState<string[]>([])         // answered here, perhaps still waiting to be sent
  const [thinking, setThinking] = useState(false)               // a recording is being turned into words
  const [typing, setTyping] = useState(false)
  const [camera, setCamera] = useState(false)
  const [simulate, setSimulate] = useState(true)
  const [listens, setListens] = useState('browser')             // browser, server or demo
  const [samples, setSamples] = useState<string[] | null>(null) // demo sentences on offer
  const [muted, setMuted] = useState(localStorage.getItem('muted') === '1')
  const stopListening = useRef<(() => void) | null>(null)
  const quiet = useRef(muted); quiet.current = muted
  const serverVoice = useRef(false)

  const show = useCallback((next: CaseView, aloud = true) => {
    setV(next)
    if (next.pending?.length) {
      if (aloud && !quiet.current) speak(next.lang === 'en' ? `I heard: ${next.pending[0].text}` : `Maine suna: ${next.pending[0].text}`, next.lang)
      return
    }
    const last = [...next.messages].reverse().find((m) => m.who === 'copilot')
    if (!aloud || !last?.text || quiet.current) return
    if (serverVoice.current) speakFrom(`/api/cases/${next.case}/speech?n=${next.messages.length}`, last.text, next.lang)
    else speak(last.text, next.lang)
  }, [])
  const sync = useCallback(async () => {
    const { views, errors } = await flush()
    const mine = views.filter((x) => x.case === id).at(-1)
    if (mine) show(mine)
    if (errors.length) setError(errors.at(-1)!)
    setQueued(await waiting(id))
  }, [id, show])

  useEffect(() => {
    getCase(id).then((x) => show(x, false)).catch((e) => setError(e instanceof Refused ? 'This job does not exist.' : 'This job could not be loaded. Check your signal.'))
    call<{ photo_reader: string; listen: string; speak: string }>('/health').then((h) => {
      setSimulate(h.photo_reader === 'simulated'); setListens(h.listen); serverVoice.current = h.speak === 'server'
      localStorage.setItem('listens', h.listen)
    }).catch(() => setListens(localStorage.getItem('listens') ?? 'browser'))       // no signal: use what this phone last saw
    sync()
    window.addEventListener('online', sync)
    return () => { window.removeEventListener('online', sync); stopListening.current?.(); hush() }
  }, [id, show, sync])
  useEffect(() => {
    if (!queued) return
    const t = setInterval(sync, 5000)
    return () => clearInterval(t)
  }, [queued, sync])

  const capture = async (c: Capture) => { setError(''); await add(c); setQueued(await waiting(id)); await sync() }
  const say = (text: string, via: 'typed' | 'browser' | 'demo', confidence = 1) => capture({ kind: 'say', caseId: id, id: newId(), text, confidence, via })
  const talk = () => {
    if (heard !== null) return stopListening.current?.()
    if (listens === 'demo') {
      if (samples) return setSamples(null)
      return void call<string[]>(`/cases/${id}/demo-speech`).then(setSamples).catch(() => setError('The sample sentences could not be loaded.'))
    }
    if (listens === 'server' && canRecord) {
      setError(''); setHeard('Speak now, then tap Stop.')
      stopListening.current = record({
        done: (file) => { setHeard(null); setThinking(true); capture({ kind: 'audio', caseId: id, id: newId(), file }).finally(() => setThinking(false)) },
        failed: (why) => { setHeard(null); setError(why) },
      })
      return
    }
    if (!canListen) { setTyping(true); return setError('This browser has no voice input. Use Chrome, or type here.') }
    setError(''); setHeard('')
    stopListening.current = listen(v!.lang, {
      heard: setHeard,
      done: (t, c) => { setHeard(null); setDraft({ id: newId(), text: t, numbers: [], confidence: c }) },
      failed: (why) => { setHeard(null); setError(why) },
    })
  }
  const agree = (h: Heard, text: string) => {
    setSettled((s) => [...s, h.id]); setDraft(null)
    capture({ kind: 'say', caseId: id, id: h.id, text, confidence: draft?.confidence ?? 1, via: 'browser', heard: h.text })
  }
  const again = (h: Heard) => {
    if (draft) setDraft(null)
    else { setSettled((s) => [...s, h.id]); post<CaseView>(`/cases/${id}/heard/${h.id}/drop`).then((x) => show(remember(x), false)).catch(() => {}) }
    talk()
  }
  const photo = async (t: Taken) => {
    setCamera(false)
    const place = v!.ticket.lat !== null ? await where() : {}
    const fields: Record<string, string> = { tz_offset: String(-new Date().getTimezoneOffset()), ...place }
    if (t.capturedAt) fields.captured_at = t.capturedAt
    if (t.simulated) fields.simulated = t.simulated
    await capture({ kind: 'photo', caseId: id, id: newId(), claim: t.claim, file: t.file, fields })
  }
  const act = async (path: string, body?: unknown) => {
    setError('')
    try { show(remember(await post<CaseView>(`/cases/${id}/${path}`, body))) } catch (e) {
      setError(e instanceof Refused ? e.message : 'No signal. Try this again when you are connected.')
    }
  }

  if (!v) return <main className="worker"><p>{error || 'Loading job…'}</p>{error && <a href="#/">Back to jobs</a>}</main>
  const checks = v.claims.filter((c) => c.kind !== 'expert_only'), ready = checks.filter((c) => c.status === 'supported').length
  const target = v.ask && checks.find((c) => c.claim_id === v.ask!.claim), last = v.messages.at(-1)
  const unsure = draft ?? v.pending?.find((h) => !settled.includes(h.id))
  const returned = v.phase === 'open' ? v.reviews.at(-1) : undefined
  const refused = last?.who === 'copilot' && last.refused
  return (
    <main className="worker">
      <header className="bar"><a href="#/" aria-label="Back to jobs">←</a><span><b>{v.ticket.title}</b><small>{v.case}</small></span>
        <button className="quiet" aria-pressed={muted} onClick={() => { setMuted(!muted); localStorage.setItem('muted', muted ? '0' : '1'); hush() }}>{muted ? 'Voice off' : 'Voice on'}</button></header>
      {queued > 0 && !thinking && <p className="offline" role="status">{queued} saved on this phone. Waiting to send.</p>}
      {returned && <p className="returned"><b>Reviewer sent this back:</b> {returned.note}</p>}

      {v.phase !== 'open' ? (
        <section className="ask"><h1>{PHASE[v.phase]}</h1><p>{OUTCOME[v.outcome]}. The reviewer decides what happens next.</p></section>
      ) : (
        <section className={`ask ${target?.status ?? 'done'}`} aria-live="polite">
          {refused && <p className="refused">{last.text!.split('. ').slice(0, 2).join('. ')}.</p>}
          <h1>{v.ask ? v.ask.text : last?.who === 'copilot' && !refused ? last.text : 'Nothing more is needed from you.'}</h1>
          {target && <Clash claim={target} />}
          {v.ask && <button className="quiet" onClick={() => act('skip', { claim: v.ask!.claim, why: 'Technician could not provide this' })}>I can't get this</button>}
        </section>
      )}
      {error && <p className="error" role="alert">{error}</p>}

      <section className="checks"><h2>{ready} of {checks.length} ready</h2>
        <ul>{checks.map((c) => <li key={c.claim_id} className={c.claim_id === v.ask?.claim ? 'now' : ''}><span>{c.name}</span><Mark s={c.status} /></li>)}</ul></section>
      <Simulated v={v} />
      <details className="log"><summary>Conversation</summary><ol>{v.messages.map((m, i) => (
        <li key={i} className={m.who}>{m.photo ? <img src={`/api/cases/${v.case}/photos/${m.photo}`} alt="Photo you sent" loading="lazy" /> : m.skipped ? 'Skipped this check' : m.text || PHASE.accepted}</li>
      ))}</ol></details>

      {v.phase === 'open' && <footer className="dock">
        {typing && <form onSubmit={(e: FormEvent<HTMLFormElement>) => {
          e.preventDefault()
          const box = e.currentTarget.elements.namedItem('t') as HTMLInputElement
          if (box.value.trim()) { say(box.value.trim(), 'typed'); box.value = '' }
        }}><input name="t" autoFocus autoComplete="off" maxLength={1000} aria-label="Type what you would say" placeholder="4.2 ohm" /><button>Send</button></form>}
        {samples && <div className="samples" role="group" aria-label="Demo speech"><p><b>Demo speech.</b> Pick a sentence. Nothing is being heard.</p>
          {samples.map((s) => <button key={s} onClick={() => { setSamples(null); say(s, 'demo') }}>{s}</button>)}</div>}
        {unsure && heard === null && <Confirm key={unsure.id} heard={unsure} onYes={(t) => agree(unsure, t)} onAgain={() => again(unsure)} />}
        {thinking && <p className="heard" role="status">Working out what you said…</p>}
        {heard !== null && <p className="heard" aria-live="polite">{heard || 'Listening…'}</p>}
        <div className="keys">
          <button onClick={() => { hush(); setCamera(true) }}>Photo</button>
          <button className={`talk ${heard !== null ? 'on' : ''}`} disabled={thinking} onClick={talk}>{heard !== null ? 'Stop' : 'Talk'}</button>
          <button aria-pressed={typing} onClick={() => setTyping(!typing)}>Type</button>
        </div>
        {(!v.ask || ready > 0) && <button className={v.ask ? 'quiet' : 'main'} disabled={queued > 0 || Boolean(unsure)} onClick={() => {
          if (!v.ask || confirm('Some checks are still open. Send it to the reviewer anyway?')) act('submit')
        }}>Send to reviewer</button>}
      </footer>}
      {camera && <PhotoSheet claims={checks} first={v.ask?.claim ?? checks[0].claim_id} simulate={simulate} onClose={() => setCamera(false)} onSend={photo} />}
    </main>
  )
}
