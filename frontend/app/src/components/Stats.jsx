import { useEffect, useState } from 'react'
import { useStore } from '../store'
import { call, isTeamServer } from '../server'
import { eventView } from '../search'
import { OUTCOMES, falseRate, summarize } from '../stats'
import Phrases from './Phrases'
import ServerOff from './ServerOff'

export default function Stats() {
  const s = useStore(), [data, setData] = useState(null), [failed, setFailed] = useState(false), [chosen, setChosen] = useState(null)
  const ok = s.server === 'ok'
  useEffect(() => {
    if (!ok) return
    let live = true
    const load = async () => {
      try {
        const [stats, events, zones] = await Promise.all([call('/api/stats'), call('/api/events?limit=200'), isTeamServer() ? fetch('/video/zones').then(r => r.ok ? r.json() : undefined).catch(() => undefined) : undefined])
        if (live) { setData({ ...summarize(stats, zones), events }); setFailed(false) }
      } catch { if (live) setFailed(true) }
    }
    load()
    const t = setInterval(load, 10000)
    return () => { live = false; clearInterval(t) }
  }, [ok, s.serverTurn])

  if (!ok) return <section className="stats"><ServerOff /></section>
  if (!data) return <section className="stats"><p className="statNote">{failed ? '통계를 불러오지 못했습니다' : '통계를 불러오는 중'}</p></section>
  const { buildings, tied, others, total, top, most, causes, events } = data
  const tallest = Math.max(...buildings.map(b => b.floors.length))
  const all = [...buildings.flatMap(b => b.floors), ...others]
  const zone = all.find(z => z.zone_id === chosen) ?? top
  return (
    <section className="stats">
      <div className="statHead">
        <h2>{!top.alerts ? '등록된 구역에서 감지된 알림 없음' : tied > 1 ? `${tied}개 구역에서 ${top.alerts}건씩 감지` : `${top.zone_id}에서 가장 자주 감지`}</h2>
        <p><Phrases items={[tied > 1 || !top.alerts ? `전체 알림 ${total.alerts}건` : `알림 ${total.alerts}건 중 ${top.alerts}건`, '시뮬레이터 기록', '실제 현장 통계 아님']} /></p>
        <dl>{OUTCOMES.map(([key, name]) => <div key={key}><dt><i className={key} />{name}</dt><dd>{total[key]}</dd></div>)}</dl>
      </div>
      <div className="statBody">
        <div className="site">
          {buildings.map(b => (
            <div className="building" key={b.name} style={{ height: `${b.floors.length / tallest * 100}%` }}>
              {b.floors.map(z => (
                <button key={z.zone_id} className="floor" aria-pressed={z === zone} style={{ '--heat': `${z.alerts / most * 100}%` }} onClick={() => setChosen(z.zone_id)}>
                  <span>{z.floor}</span><b>{z.alerts}<small>건</small></b>
                  <span className="amount"><Split z={z} /></span>
                </button>
              ))}
              <h3>{b.name}</h3>
            </div>
          ))}
        </div>
        <ZonePanel z={zone} events={events} />
      </div>
      <div className="statFoot">
        <div>
          <h3>오탐 원인</h3>
          {causes.length ? causes.map(c => <p className="cause" key={c.cause}><span>{c.label}</span><i style={{ '--w': c.count / Math.max(...causes.map(c => c.count)) }} /><b>{c.count}</b></p>) : <p className="statNote">오탐 없음</p>}
        </div>
        {others.length > 0 && (
          <div>
            <h3>등록 안 된 위치<small>{others.length}곳</small></h3>
            <div className="others">{others.map(z => <button key={z.zone_id} aria-pressed={z === zone} onClick={() => setChosen(z.zone_id)}>{z.zone_id}<b>{z.alerts}</b></button>)}</div>
          </div>
        )}
      </div>
    </section>
  )
}

function Split({ z }) {
  return <span className="split" aria-hidden="true">{OUTCOMES.map(([key, name]) => z[key] > 0 && <i key={key} className={key} style={{ flexGrow: z[key] }} title={`${name} ${z[key]}건`} />)}</span>
}

function ZonePanel({ z, events }) {
  const recent = events.filter(e => e.zone_id === z.zone_id && e.status !== 'NORMAL').slice(0, 6).map(eventView), rate = falseRate(z)
  return (
    <div className="zonePanel" aria-live="polite">
      <div className="flex"><h3>{z.zone_id}</h3><span><Phrases items={[`알림 ${z.alerts}건`, `감지 ${z.detections}번`]} /></span></div>
      <Split z={z} />
      <ul>{OUTCOMES.map(([key, name]) => <li key={key}><i className={key} />{name}<b>{z[key]}</b></li>)}</ul>
      {rate !== null && <p className="rate">처리한 알림 중 오탐 <b>{rate}%</b></p>}
      <h4>최근 알림</h4>
      {recent.map(r => <button className="recent" key={r.key} onClick={r.open}><b className={r.kind}>{r.name}</b><small><Phrases items={r.info} /></small><time>{r.at}</time></button>)}
      {!recent.length && <p className="statNote">감지된 알림 없음</p>}
    </div>
  )
}
