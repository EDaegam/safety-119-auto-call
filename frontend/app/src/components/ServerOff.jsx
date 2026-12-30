import { useState } from 'react'
import { useStore } from '../store'
import { connect } from '../server'

export default function ServerOff() {
  const s = useStore(), [url, setUrl] = useState(s.serverUrl)
  return (
    <div className="srvOff">
      <h2 role="status">{s.server === 'off' ? '서버가 아직 연결되지 않았습니다' : '서버에 연결하는 중입니다'}</h2>
      <p>서버를 켜면 실제 판정 결과 표시</p>
      <form onSubmit={e => { e.preventDefault(); connect(url) }}>
        <input id="srvUrl" type="url" aria-label="서버 주소" value={url} onChange={e => setUrl(e.target.value)} required />
        <button className="primary">연결</button>
      </form>
    </div>
  )
}
