import { FormEvent, useState } from 'react'
import { Heard } from './api'

/** Shows what was heard. Nothing is recorded as evidence until the technician agrees or corrects it. */
export function Confirm({ heard, onYes, onAgain }: { heard: Heard; onYes(text: string): void; onAgain(): void }) {
  const [text, setText] = useState(heard.text)
  const changed = text.trim() !== heard.text.trim()
  return (
    <form className="confirm" aria-label="Check what was heard" onSubmit={(e: FormEvent) => { e.preventDefault(); if (text.trim()) onYes(text.trim()) }}>
      <label htmlFor="heard-text">I heard this. Is it right?</label>
      <textarea id="heard-text" rows={2} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
      {!changed && heard.numbers.length > 0 && <p>Number: <b>{heard.numbers.join(', ')}</b></p>}
      <div><button className="yes" disabled={!text.trim()}>{changed ? 'Send corrected' : 'Yes, send'}</button>
        <button type="button" onClick={onAgain}>Say it again</button></div>
    </form>
  )
}
