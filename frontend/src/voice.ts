/** Uses the browser's own speech service for now. Chrome sends the audio to Google to do this. */
interface Result { isFinal: boolean; 0: { transcript: string; confidence: number } }
interface Recogniser {
  lang: string; interimResults: boolean; continuous: boolean; start(): void; stop(): void; abort(): void
  onresult: ((e: { results: ArrayLike<Result> }) => void) | null
  onerror: ((e: { error: string }) => void) | null; onend: (() => void) | null
}
type Ctor = new () => Recogniser
const w = window as unknown as { SpeechRecognition?: Ctor; webkitSpeechRecognition?: Ctor }
const Speech = w.SpeechRecognition ?? w.webkitSpeechRecognition
export const canListen = Boolean(Speech)

export function listen(lang: string, on: { heard(t: string): void; done(t: string, confidence: number): void; failed(why: string): void }) {
  hush()
  const r = new Speech!()
  let text = '', confidence = 1, failed = false
  r.lang = lang === 'en' ? 'en-IN' : 'hi-IN'
  r.interimResults = true
  r.continuous = false
  r.onresult = (e) => {
    const all = Array.from(e.results)
    text = all.map((x) => x[0].transcript).join(' ').trim()
    const scores = all.filter((x) => x.isFinal).map((x) => x[0].confidence).filter((c) => c > 0)
    confidence = scores.length ? Math.min(...scores) : 1     // some phones report 0, meaning "not given"
    on.heard(text)
  }
  r.onerror = (e) => {
    failed = true
    on.failed(e.error === 'not-allowed' ? 'Microphone is blocked. Allow it in the browser, or type instead.'
      : e.error === 'network' ? 'Voice needs a signal. Type instead, and it will be sent later.'
      : 'I could not hear that. Tap Talk and try again, or type.')
  }
  r.onend = () => { if (!failed) text ? on.done(text, confidence) : on.failed('I could not hear that. Tap Talk and try again, or type.') }
  r.start()
  return () => r.stop()
}

export function speak(text: string, lang: string) {
  if (!('speechSynthesis' in window)) return
  hush()
  const u = new SpeechSynthesisUtterance(text)
  u.lang = lang === 'en' ? 'en-IN' : 'hi-IN'
  const voice = speechSynthesis.getVoices().find((v) => v.lang === u.lang)
  if (voice) u.voice = voice
  speechSynthesis.speak(u)
}
export const hush = () => { if ('speechSynthesis' in window) speechSynthesis.cancel() }
