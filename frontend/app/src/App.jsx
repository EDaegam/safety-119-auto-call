import { useEffect, useLayoutEffect } from 'react'
import { getState, isWide, set, showTab, tick, useStore } from './store'
import { connect } from './server'
import { useAlarmSound } from './hooks'
import CaseDetail from './components/CaseDetail'
import Dialogs from './components/Dialogs'
import Header from './components/Header'
import History from './components/History'
import Intro from './components/Intro'
import LiveJudge from './components/LiveJudge'
import Monitor from './components/Monitor'
import { usePlaying } from './components/SensorTrace'
import Stats from './components/Stats'

export default function App() {
  const s = useStore(), wide = isWide(s), playing = usePlaying()
  const control = s.view === 'live' || s.view === 'past', needsServer = s.view === 'server' || s.view === 'stats'
  useAlarmSound()
  useEffect(() => { const t = setInterval(tick, 200); return () => clearInterval(t) }, [])
  useEffect(() => { if (needsServer && s.server === 'idle') connect() }, [needsServer, s.server])
  useLayoutEffect(() => { document.body.classList.toggle('wide', wide) }, [wide])
  useEffect(() => { document.documentElement.classList.toggle('running', playing) }, [playing])
  useEffect(() => {
    const onKey = e => {
      if (e.key !== 'Escape' || getState().dialog) return
      if (getState().view === 'past') return showTab('live')
      if (getState().view === 'live') { set({ solo: false }); requestAnimationFrame(() => document.getElementById('c' + getState().current)?.focus()) }
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [])
  return <>
    <Header />
    {s.notice && <output id="notice">{s.notice}</output>}
    {control && <main>{s.view === 'past' ? <History /> : <Monitor />}<CaseDetail /></main>}
    <LiveJudge hidden={s.view !== 'server'} />
    {s.view === 'stats' && <Stats />}
    <Intro hidden={s.view !== 'intro'} />
    <Dialogs />
    {s.toast && <div id="toast" role="status" className={'show' + (s.toast.calm ? ' calm' : '')}>{s.toast.text}</div>}
  </>
}
