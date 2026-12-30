import { FormEvent, useEffect, useRef, useState } from 'react'
import { Claim } from './api'

export interface Taken { file: Blob; claim: string; capturedAt: string | null; simulated: string | null }

/** Takes a photo in the app, or accepts one from the phone. Only an in-app photo gets its time from here. */
export function PhotoSheet({ claims, first, simulate, onClose, onSend }: {
  claims: Claim[]; first: string; simulate: boolean; onClose(): void; onSend(t: Taken): void
}) {
  const box = useRef<HTMLDialogElement>(null), video = useRef<HTMLVideoElement>(null), stream = useRef<MediaStream | null>(null)
  const [shot, setShot] = useState<{ file: Blob; url: string; at: string | null } | null>(null)
  const [live, setLive] = useState<'starting' | 'on' | 'off'>('starting')
  const [claimId, setClaimId] = useState(first)
  const [sim, setSim] = useState({ visible: 'yes', value: '', unit: 'ohm', display: 'digital' })
  const kind = claims.find((c) => c.claim_id === claimId)!.kind

  const stop = () => stream.current?.getTracks().forEach((t) => t.stop())
  const start = async () => {
    setLive('starting')
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1920 } } })
      if (!video.current) return stop()
      video.current.srcObject = stream.current
    } catch { setLive('off') }
  }
  useEffect(() => { box.current?.showModal(); start(); return stop }, [])
  useEffect(() => () => { if (shot) URL.revokeObjectURL(shot.url) }, [shot])

  const snap = () => {
    const v = video.current!, c = document.createElement('canvas')
    c.width = v.videoWidth; c.height = v.videoHeight
    c.getContext('2d')!.drawImage(v, 0, 0)
    const at = new Date().toISOString()
    c.toBlob((b) => { if (b) { stop(); setShot({ file: b, url: URL.createObjectURL(b), at }) } }, 'image/jpeg', 0.92)
  }
  const send = (e: FormEvent) => {
    e.preventDefault()
    if (!shot) return
    const reading = kind === 'presence' ? { visible: sim.visible === 'yes' }
      : kind === 'measurement' ? { value: Number(sim.value), unit: sim.unit, display: sim.display } : { value: sim.value.trim() }
    onSend({ file: shot.file, claim: claimId, capturedAt: shot.at, simulated: simulate ? JSON.stringify(reading) : null })
  }
  return (
    <dialog ref={box} className="sheet" onClose={onClose} aria-label="Take a photo">
      <form onSubmit={send}>
        <header><b>Photo</b><button type="button" className="quiet" onClick={() => box.current?.close()}>Cancel</button></header>
        <div className={shot ? 'view small' : 'view'}>
          {shot ? <img src={shot.url} alt="The photo you just took" /> : <video ref={video} autoPlay playsInline muted hidden={live !== 'on'} onLoadedData={() => setLive('on')} />}
          {!shot && live === 'starting' && <p>Opening the camera…</p>}
          {!shot && live === 'off' && <p>The camera isn't available here. Choose a photo from the phone instead.</p>}
        </div>
        {!shot && <div className="row">
          <button type="button" className="main" disabled={live !== 'on'} onClick={snap}>Take photo</button>
          <label className="filebtn">Choose from phone<input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) { stop(); setShot({ file: f, url: URL.createObjectURL(f), at: null }) }
          }} /></label>
        </div>}
        {shot && <>
          <label className="field">What does this photo show?
            <select value={claimId} onChange={(e) => setClaimId(e.target.value)}>{claims.map((c) => <option key={c.claim_id} value={c.claim_id}>{c.name[0].toUpperCase() + c.name.slice(1)}</option>)}</select>
          </label>
          {simulate && <fieldset className="simbox"><legend>Simulated photo reading</legend>
            {kind === 'presence' && <label className="field">Item visible in photo
              <select value={sim.visible} onChange={(e) => setSim({ ...sim, visible: e.target.value })}><option value="yes">Yes</option><option value="no">No</option></select></label>}
            {kind === 'measurement' && <>
              <label className="field">Meter shows<input required type="number" step="any" inputMode="decimal" value={sim.value} onChange={(e) => setSim({ ...sim, value: e.target.value })} /></label>
              <div className="row"><label className="field">Unit<select value={sim.unit} onChange={(e) => setSim({ ...sim, unit: e.target.value })}><option>ohm</option><option>kiloohm</option></select></label>
                <label className="field">Meter type<select value={sim.display} onChange={(e) => setSim({ ...sim, display: e.target.value })}><option value="digital">Digital</option><option value="analog">Dial</option></select></label></div></>}
            {kind === 'identity' && <label className="field">Label reads<input required value={sim.value} onChange={(e) => setSim({ ...sim, value: e.target.value })} /></label>}
            {kind === 'date' && <label className="field">Date on sticker<input required type="date" value={sim.value} onChange={(e) => setSim({ ...sim, value: e.target.value })} /></label>}
          </fieldset>}
          <div className="row"><button type="button" onClick={() => { setShot(null); start() }}>Retake</button><button className="main">Use photo</button></div>
        </>}
      </form>
    </dialog>
  )
}
