import { useEffect, useState } from 'react'
import { call, CaseView, Job, post, remember } from './api'

export function Home() {
  const [jobs, setJobs] = useState<Job[] | null>(null)
  const [error, setError] = useState('')
  const [lang, setLang] = useState(localStorage.getItem('lang') ?? 'hi-en')
  useEffect(() => { call<Job[]>('/jobs').then(setJobs).catch(() => setError('Jobs could not be loaded. Check your signal and reload.')) }, [])
  const open = async (j: Job) => {
    try { remember(await post<CaseView>('/cases', { job: j.id, lang })); location.hash = `#/job/${j.id}` } catch {
      if (localStorage.getItem(`case:${j.id}`)) location.hash = `#/job/${j.id}`
      else setError('This job could not be opened. Check your signal and try again.')
    }
  }
  return (
    <main className="home">
      <header className="bar"><b className="brand">Pakka Saboot</b><a href="#/review">Reviewer</a></header>
      <h1>Your jobs</h1>
      <fieldset className="seg"><legend>Copilot speaks</legend>
        {[['hi-en', 'Hindi-English'], ['en', 'English']].map(([v, t]) => (
          <label key={v}><input type="radio" name="lang" checked={lang === v} onChange={() => { setLang(v); localStorage.setItem('lang', v) }} />{t}</label>
        ))}
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      {!jobs && !error && <p>Loading jobs…</p>}
      <ul className="jobs">{jobs?.map((j) => (
        <li key={j.id}><button onClick={() => open(j)}>
          <span><b>{j.title}</b><small>{j.id}, {j.site}</small></span><em>{j.started ? 'Continue' : 'Start'}</em>
        </button></li>
      ))}</ul>
      <p className="fine">Prototype with made-up jobs. It records evidence for a reviewer and never certifies safety.</p>
    </main>
  )
}
