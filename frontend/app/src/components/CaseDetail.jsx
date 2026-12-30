import { useRef } from 'react'
import { FIRE, HEAT, PICS, clock, loc, receiptType, sensorPair } from '../data'
import { acknowledge, anyPending, cams, closePanel, escalateAt, escalateWhy, extinguish, finish, firstVerdict, levelOf, openCase, openPlan, pending, pickedLog, recordOf, riskOf, seen, set, setDraft, shotTime, useStore } from '../store'
import { Picture } from './CameraWall'
import CopyButton from './CopyButton'
import { Drain, Elapsed, Left, Took } from './Elapsed'
import Icon from './Icon'
import SensorTrace from './SensorTrace'

export default function CaseDetail() {
  const s = useStore(), i = s.current, past = s.view === 'past'
  if (past && !pickedLog(s) && !pending(s, i)) return <aside id="side" tabIndex={-1}><p className="empty">감지되면 여기에 기록이 남습니다</p></aside>

  const r = recordOf(s, i), waiting = !r && pending(s, i), fire = i === FIRE && seen(s, i), heat = i === HEAT && seen(s, i)
  const next = cams(s).find(j => pending(s, j) && j !== i)
  const tone = waiting ? (levelOf(s, i) === 'urgent' ? 'hot' : 'amber') : ''
  const nextButton = next !== undefined && <button className="nextBtn" onClick={() => openCase(next)}>다음 알림</button>
  const zoom = (
    <span className="links">
      {!s.plan && !past && <button className="zoomOpen" onClick={() => openPlan(i)}><Icon name="plan" />배치도</button>}
      <button className="zoomOpen" onClick={() => set({ dialog: 'large' })}><Icon name="expand" />영상 확대</button>
    </span>
  )
  return (
    <aside id="side" tabIndex={-1}>
      <button className="backList" onClick={() => scrollTo(0, 0)}>{past ? '이력 목록' : '관제 화면'}</button>
      <div className="flex">
        <strong className={'state ' + tone}>{!waiting && <Icon name="check" />}{waiting ? riskOf(s, i) : r ? r.state : riskOf(s, i)}</strong>
        <span className="when"><time>감지　{shotTime(s, i)}</time>{waiting ? <Elapsed i={i} /> : <Took i={i} />}</span>
      </div>
      <h1>{loc(i)}</h1>
      {waiting && <Todo key={'todo' + i} i={i} />}
      <div className="evidence" onClick={() => set({ dialog: 'large' })}>{fire ? <div className="crop" style={{ backgroundImage: `url(${PICS[FIRE]})` }} /> : <Picture i={i} />}</div>
      {fire
        ? <><div className="proof"><span>불꽃 감지</span><strong>불일 가능성 88%</strong></div><div className="subline"><p className="sub">오른쪽 기둥 옆 쓰레기통</p>{zoom}</div></>
        : <div className="proof">불꽃·연기 미검출{zoom}</div>}
      {fire && r && <Stage r={r} />}
      {fire || heat ? <Reading key={'sensor' + i} fire={fire} /> : <div className="sensor">{i === HEAT ? '온도 센서' : '연기 감지기'} 정상</div>}
      {r ? <Record r={r} i={i} /> : waiting && <Memo key={'memo' + i} i={i} nextButton={nextButton} />}
      {!waiting && (s.view === 'live' && !anyPending(s)
        ? <div className="recordActions"><button className="nextBtn" onClick={closePanel}>CCTV 전체 보기</button></div>
        : (!r || nextButton) && <div className="recordActions">{!r && <span>정상 기록</span>}{nextButton}</div>)}
    </aside>
  )
}

function Todo({ i }) {
  const s = useStore(), fire = i === FIRE
  const report = first => <button className={first ? 'first' : ''} onClick={() => finish(i, true)}>119 모의 접수</button>
  if (!fire) return <div className="todo"><div className="todoTop"><b>현장 확인 필요</b><span>119 미접수</span></div>{report(true)}</div>
  if (s.escalated) return (
    <div className="todo hot">
      <div className="todoTop"><b className="big">119 미접수</b><span>{escalateWhy(s)} · {clock(escalateAt(s))}</span></div>
      {report(true)}
      {s.sound && !s.hushed && <button onClick={() => set({ hushed: true })}>경보음 끄기</button>}
    </div>
  )
  const acked = s.ackAt != null
  return (
    <div className={'todo' + (acked ? ' acked' : '')}>
      <div className="todoTop"><b>{acked ? '재확인까지' : '즉시 신고까지'}</b><Left /></div>
      <Drain />
      <button className="first" onClick={acked ? extinguish : acknowledge}>{acked ? '진화 완료' : '확인 · 조치하러 감'}</button>
      {report(false)}
    </div>
  )
}

function Stage({ r }) {
  const how = r.esc ? r.escWhy + ' → 즉시 신고' : r.no ? '진화 전 119 접수' : r.state
  return <div className="stage done"><b>작은 불</b><span>{how}{r.ack != null && ' · 확인 ' + clock(r.ack)}</span></div>
}

function Reading({ fire }) {
  const name = fire ? '연기 값' : '온도', { from, to, unit, change } = sensorPair(fire)
  const reasons = fire ? [['연기 상승폭', 92], ['현재 연기 값', 74], ['최근 최고 연기 값', 52]] : [['온도 상승폭', 70], ['현재 온도', 58], ['최근 최고 온도', 30]]
  return (
    <details className="sensor">
      <summary>
        <span className="rise"><span>{name} 급상승</span><b>{from} → {to}{unit}</b><small>{change}</small></span>
        <span className="shap">센서 변화<Icon name="down" /></span>
      </summary>
      <SensorTrace fire={fire} />
      <details className="reasons">
        <summary><span>위험하다고 본 이유</span><Icon name="down" /></summary>
        <p>영향이 큰 순서 · 예시</p>
        {reasons.map(([label, width]) => <div className="metric" key={label}>{label}<i><b style={{ width: width + '%' }} /></i></div>)}
      </details>
    </details>
  )
}

function Record({ r, i }) {
  const s = useStore()
  return (
    <div className="log">
      <h3>{r.no ? '모의 접수번호' : r.state}</h3>
      {r.no && <div className="flex"><b>{r.no}</b><CopyButton no={r.no} /></div>}
      {receiptType(r.no) && <div>{receiptType(r.no)}</div>}
      <div>최초 판정　{firstVerdict(s, i, r)}</div>
      {r.ack != null && <div>현장 확인　{clock(r.ack)}</div>}
      <div>안전관리자　{r.at}</div>
      {r.note && <p>{r.note}</p>}
    </div>
  )
}

function Memo({ i, nextButton }) {
  const s = useStore(), memo = useRef(null)
  return <>
    <label>현장 확인 메모
      <textarea id="memo" ref={memo} rows="2" value={s.drafts[i] || ''} onChange={e => setDraft(i, e.target.value)} placeholder="조치 내용 또는 오탐 사유" />
    </label>
    <output id="error">{s.error}</output>
    <div className="action">
      {nextButton}
      <button onClick={() => finish(i, false) || memo.current.focus()}>오탐 종결</button>
    </div>
  </>
}
