import { FIRE, HEAT, PLACES, ZONES, sensorPair } from '../data'
import { choosePlanPlace, escalateWhy, levelOf, openCase, pending, recordOf, riskOf, seen, shotTime, useStore } from '../store'
import { Countdown, Elapsed, Took } from './Elapsed'
import PlanMap from './PlanMap'

export default function PlanView() {
  const s = useStore(), place = s.current >> 1
  return (
    <div className="planWrap">
      <div className="plan">
        <div className="planHead" role="group" aria-label="시설">
          {PLACES.map((name, k) => {
            const hot = [k * 2, k * 2 + 1].find(i => pending(s, i))
            return <button key={name} className={k === place ? 'on' : ''} aria-pressed={k === place} onClick={() => choosePlanPlace(k)}><span>{name}</span>{hot !== undefined && <em className={levelOf(s, hot)}>{riskOf(s, hot)}</em>}</button>
          })}
        </div>
        <PlanMap />
        <div className="legend">
          <span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="none" strokeWidth="2" /></svg>카메라</span>
          <span><svg viewBox="0 0 14 14"><rect className="dot" x="3" y="3" width="8" height="8" /></svg>연기 감지기</span>
          <span><svg viewBox="0 0 14 14"><path className="dot" d="M7 2l6 10H1z" /></svg>온도 센서</span>
        </div>
      </div>
      <div className="zones"><ZoneInfo i={place * 2} /><ZoneInfo i={place * 2 + 1} /></div>
    </div>
  )
}

function ZoneInfo({ i }) {
  const s = useStore(), r = recordOf(s, i), fire = i === FIRE && seen(s, i), heat = i === HEAT && seen(s, i)
  const { from, to, unit, change } = sensorPair(fire)
  const stage = r ? (r.esc ? r.escWhy : r.no ? '119 접수' : '초기 진화') : s.escalated ? escalateWhy(s) : s.ackAt == null ? '미확인' : '조치 중'
  return (
    <button className={['zinfo', levelOf(s, i), i === s.current && 'sel'].filter(Boolean).join(' ')} aria-pressed={i === s.current} onClick={() => openCase(i)}>
      <span className="zh"><b>{ZONES[i]}</b><em>{r ? r.state : riskOf(s, i)}</em></span>
      <dl>
        <dt>카메라</dt><dd>{fire ? <>불꽃 <b>88%</b></> : heat ? '불꽃·연기 없음' : '이상 없음'}</dd>
        {fire && <><dt>단계</dt><dd>작은 불 · {stage} {!r && !s.escalated && <Countdown />}</dd></>}
        {fire || heat
          ? <><dt>{fire ? '연기' : '온도'}</dt><dd>{from} → <b>{to}{unit}</b><small>{change}</small></dd><dt>위치</dt><dd>{fire ? '오른쪽 기둥 옆 쓰레기통' : '개찰구 앞'}</dd></>
          : <><dt>연기</dt><dd>정상</dd></>}
        <dt>감지</dt><dd>{shotTime(s, i)} <Elapsed i={i} />{!pending(s, i) && <Took i={i} />}</dd>
      </dl>
    </button>
  )
}
