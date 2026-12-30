import { call, CaseView, Refused, remember } from './api'

/** Captures wait here, in order, until the server has them. Each keeps its own id, so a resend is harmless. */
export type Capture =
  | { kind: 'say'; caseId: string; id: string; text: string; confidence: number; via: 'typed' | 'browser' | 'demo'; heard?: string }
  | { kind: 'audio'; caseId: string; id: string; file: Blob }
  | { kind: 'photo'; caseId: string; id: string; claim: string; file: Blob; fields: Record<string, string> }

const db = new Promise<IDBDatabase>((ok, no) => {
  const r = indexedDB.open('pakka', 1)
  r.onupgradeneeded = () => r.result.createObjectStore('queue', { autoIncrement: true })
  r.onsuccess = () => ok(r.result)
  r.onerror = () => no(r.error)
})
async function store<T>(mode: IDBTransactionMode, run: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const tx = (await db).transaction('queue', mode), req = run(tx.objectStore('queue'))
  return new Promise((ok, no) => { tx.oncomplete = () => ok(req.result); tx.onerror = tx.onabort = () => no(tx.error) })
}

async function deliver(c: Capture): Promise<CaseView> {
  if (c.kind === 'say') {
    return remember(await call(`/cases/${c.caseId}/utterances`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: c.id, text: c.text, confidence: c.confidence, via: c.via ?? 'typed', heard: c.heard ?? null }) }))
  }
  const form = new FormData()
  if (c.kind === 'audio') {
    form.set('id', c.id)
    form.set('file', c.file, 'speech')
    return remember(await call(`/cases/${c.caseId}/audio`, { method: 'POST', body: form }))
  }
  Object.entries({ id: c.id, claim: c.claim, ...c.fields }).forEach(([k, v]) => form.set(k, v))
  form.set('file', c.file, 'photo.jpg')
  return remember(await call(`/cases/${c.caseId}/photos`, { method: 'POST', body: form }))
}

export const add = (c: Capture) => store('readwrite', (s) => s.add(c))
export const waiting = async (caseId: string) => (await store('readonly', (s) => s.getAll()) as Capture[]).filter((c) => c.caseId === caseId).length

let running: Promise<{ views: CaseView[]; errors: string[] }> | null = null
/** Sends everything it can, oldest first, and stops at the first lost connection. */
export function flush() {
  running ??= (async () => {
    const views: CaseView[] = [], errors: string[] = []
    for (;;) {
      const [key] = await store('readonly', (s) => s.getAllKeys(null, 1))
      if (key === undefined) break
      try { views.push(await deliver(await store('readonly', (s) => s.get(key)) as Capture)) } catch (e) {
        if (!(e instanceof Refused) || e.status >= 500) break
        errors.push(e.message)          // the server said no, so sending it again would not help
      }
      await store('readwrite', (s) => s.delete(key))
    }
    return { views, errors }
  })().finally(() => { running = null })
  return running
}
