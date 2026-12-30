import { useEffect, useRef, useState } from 'react'
import { getState, setOption, useStore } from '../store'

function deckUrl() {
  const text = document.getElementById('deckData').textContent.trim()
  if (!text) return null
  return URL.createObjectURL(new Blob([Uint8Array.from(atob(text), c => c.charCodeAt(0))], { type: 'text/html' }))
}

export default function Intro({ hidden }) {
  const s = useStore(), frame = useRef(null), [url, setUrl] = useState(null)
  const send = data => frame.current?.contentWindow?.postMessage(data, '*')
  useEffect(() => { if (!hidden) { if (url === null) setUrl(deckUrl() ?? ''); frame.current?.focus() } }, [hidden])
  useEffect(() => send({ t: '119sound', on: s.sound }), [s.sound])
  useEffect(() => send({ t: '119hover', on: !s.hoverLock }), [s.hoverLock])
  useEffect(() => {
    const onMessage = e => { if (e.data?.t === '119sound' && !!e.data.on !== getState().sound) setOption('sound', !!e.data.on) }
    addEventListener('message', onMessage)
    return () => removeEventListener('message', onMessage)
  }, [])
  function onLoad() {
    frame.current.contentWindow.focus()
    send({ t: '119sound', on: s.sound })
    send({ t: '119hover', on: !s.hoverLock })
  }
  return <section id="intro" hidden={hidden}>{url && <iframe id="introFrame" ref={frame} src={url} title="프로젝트 소개 발표" allow="fullscreen *" allowFullScreen onLoad={onLoad} />}</section>
}
