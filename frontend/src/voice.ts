/** Speech in and out. The server does each part when a service is set up. Otherwise the browser does, and Chrome sends the audio to Google. */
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

const MAX_MS = 28_000                // the services take 30 seconds at most
export const canRecord = typeof MediaRecorder !== 'undefined' && Boolean(navigator.mediaDevices)

/** Records until stopped. The recording is queued like a photo, so it survives a lost signal. */
export function record(on: { done(sound: Blob): void; failed(why: string): void }) {
  hush()
  let stopped = false, rec: MediaRecorder | null = null, timer = 0
  const stop = () => { stopped = true; clearTimeout(timer); if (rec?.state === 'recording') rec.stop() }
  navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } }).then((mic) => {
    const off = () => mic.getTracks().forEach((t) => t.stop())
    if (stopped) { off(); return on.failed('Tap Talk, speak, then tap Stop.') }
    const parts: Blob[] = [], began = Date.now()
    rec = new MediaRecorder(mic, { audioBitsPerSecond: 32_000 })
    rec.ondataavailable = (e) => { if (e.data.size) parts.push(e.data) }
    rec.onstop = () => {
      off()
      if (!parts.length || Date.now() - began < 500) return on.failed('Tap Talk, speak, then tap Stop.')
      toWav(new Blob(parts, { type: rec!.mimeType })).then(on.done, () => on.failed('That recording could not be used. Try again, or type.'))
    }
    rec.start()
    timer = window.setTimeout(stop, MAX_MS)
  }).catch(() => on.failed('Microphone is blocked. Allow it in the browser, or type instead.'))
  return stop
}

/** 16 kHz mono WAV, which every service accepts whatever the phone records in. */
async function toWav(sound: Blob): Promise<Blob> {
  const ctx = new AudioContext()
  const heard = await ctx.decodeAudioData(await sound.arrayBuffer()).finally(() => ctx.close())
  const rate = 16_000, off = new OfflineAudioContext(1, Math.ceil(heard.duration * rate), rate), src = off.createBufferSource()
  src.buffer = heard
  src.connect(off.destination)
  src.start()
  const pcm = (await off.startRendering()).getChannelData(0), out = new DataView(new ArrayBuffer(44 + pcm.length * 2))
  const word = (at: number, s: string) => [...s].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)))
  word(0, 'RIFF'); out.setUint32(4, 36 + pcm.length * 2, true); word(8, 'WAVEfmt '); out.setUint32(16, 16, true)
  out.setUint16(20, 1, true); out.setUint16(22, 1, true); out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true)
  out.setUint16(32, 2, true); out.setUint16(34, 16, true); word(36, 'data'); out.setUint32(40, pcm.length * 2, true)
  pcm.forEach((x, i) => out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 32767, true))
  return new Blob([out.buffer], { type: 'audio/wav' })
}

let playing: HTMLAudioElement | null = null
/** Plays the server's voice, and falls back to the browser's if that fails. */
export function speakFrom(url: string, text: string, lang: string) {
  hush()
  const a = playing = new Audio(url)
  a.play().catch(() => { if (playing === a) speak(text, lang) })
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
export const hush = () => { playing?.pause(); playing = null; if ('speechSynthesis' in window) speechSynthesis.cancel() }
