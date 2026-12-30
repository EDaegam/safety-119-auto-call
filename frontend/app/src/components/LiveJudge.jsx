import { useEffect, useRef, useState } from 'react'
import { set, useStore } from '../store'
import { isTeamServer } from '../server'
import ServerOff from './ServerOff'

export default function LiveJudge({ hidden }) {
  const s = useStore(), live = useRef(null), video = useRef(null)
  const [src, setSrc] = useState(null), [videoUsed, setVideoUsed] = useState(false), [ready, setReady] = useState(false)
  const team = isTeamServer(), showVideo = team && s.video, ok = s.server === 'ok'

  useEffect(() => { if (ok) { setReady(false); setSrc(`${s.serverUrl}/?v=${Date.now()}`) } }, [ok, s.serverTurn])
  useEffect(() => { if (showVideo) setVideoUsed(true) }, [showVideo])
  useEffect(() => { if (hidden || !showVideo) video.current?.contentWindow.postMessage('119pause', location.origin) }, [hidden, showVideo])
  useEffect(() => {
    if (!ready || !s.wanted) return
    live.current.contentWindow.postMessage({ t: '119open', id: s.wanted.id }, new URL(s.serverUrl).origin)
    set({ wanted: null })
  }, [ready, s.wanted])
  useEffect(() => {
    const onMessage = e => { if (e.origin === location.origin && e.data?.t === '119open') set({ view: 'server', video: false, wanted: { id: e.data.id, key: Date.now() } }) }
    addEventListener('message', onMessage)
    return () => removeEventListener('message', onMessage)
  }, [])

  return (
    <section id="server" hidden={hidden} className={ok && team ? 'hasVid' : ''}>
      {!ok && !hidden && <ServerOff />}
      {ok && team && (
        <div className="srvTabs">
          <button className={s.video ? '' : 'on'} onClick={() => set({ video: false })}>센서·사진</button>
          <button id="videoTab" className={s.video ? 'on' : ''} onClick={() => set({ video: true })}>동영상</button>
        </div>
      )}
      {src && <iframe id="srvFrame" key={src} ref={live} src={src} title="실시간 판정 화면" allow="local-network-access; loopback-network" hidden={!ok || showVideo} onLoad={() => setReady(true)} />}
      {videoUsed && <iframe id="vidFrame" ref={video} src="/video/" title="동영상 판정 화면" hidden={!ok || !showVideo} />}
    </section>
  )
}
