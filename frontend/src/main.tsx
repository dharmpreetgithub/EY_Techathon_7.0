import '@fontsource/mukta/400.css'
import '@fontsource/mukta/600.css'
import '@fontsource/mukta/700.css'
import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Home } from './Home'
import { Dossier, Review } from './Review'
import { Worker } from './Worker'
import './styles.css'

function App() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => { const on = () => { setHash(location.hash); scrollTo(0, 0) }; addEventListener('hashchange', on); return () => removeEventListener('hashchange', on) }, [])
  const [, page, id] = hash.split('/')
  if (page === 'job' && id) return <Worker key={id} id={id} />
  if (page === 'dossier' && id) return <Dossier key={id} id={id} />
  if (page === 'review') return <Review id={id} />
  return <Home />
}
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
if ('serviceWorker' in navigator && import.meta.env.PROD) navigator.serviceWorker.register('/sw.js')
