import { FIRE, PICS, TIMES, loc, sensorPair } from '../data'
import { cams, levelOf, openCase, pending, riskOf, showLog, showTab, useStore } from '../store'
import CopyButton from './CopyButton'
import { Elapsed } from './Elapsed'
import { Slope } from './SensorTrace'

export default function Ledger() {
  const s = useStore(), waiting = cams(s).sort((a, b) => a - b).filter(i => pending(s, i))
  const receipts = cams(s).filter(i => s.done[i]?.no).sort((a, b) => s.done[b].ts - s.done[a].ts)
  return (
    <div className="ledger">
      <div className="events waiting">
        <div className="flex"><h2>확인 대기<span>{waiting.length}건</span></h2><button className="all" onClick={() => showTab('past')}>전체 이력 보기</button></div>
        {waiting.map(i => <AlertRow key={i} i={i} />)}
      </div>
      <div className={'events receipts' + (receipts.length ? '' : ' noReceipts')}>
        <div className="flex"><h2>모의 접수번호{receipts.length > 0 && <small>최신순</small>}</h2></div>
        {receipts.map(i => <Receipt key={i} i={i} r={s.done[i]} />)}
        {!receipts.length && <p className="empty">접수 내역 없음</p>}
      </div>
      <div className="ledgerFoot">시연용 사진·센서 데이터<span>실제 신고 없음</span></div>
    </div>
  )
}

function AlertRow({ i }) {
  const s = useStore(), fire = i === FIRE, { from, to, change } = sensorPair(fire)
  return (
    <button type="button" id={'r' + i} aria-current={i === s.current} className={`event incident ${levelOf(s, i)}${i === s.current ? ' active' : ''}`} onClick={() => openCase(i)}>
      <strong>{riskOf(s, i)}</strong>
      <span className="scene" style={{ backgroundImage: `url(${PICS[i]})` }} aria-hidden="true" />
      <span className="where"><b>{loc(i)}</b><span className="tl"><time>{TIMES[i]}</time><Elapsed i={i} /></span></span>
      <span className="what">{fire ? '작은 불 · 쓰레기통 불꽃' : '불꽃·연기 미검출'}</span>
      <span className="compare">
        <span className="kind">{fire ? '연기 값' : <>온도<small>(°C)</small></>}</span>
        <span className="values"><span>{from}</span><Slope /><span className="sr">에서</span><b>{to}</b></span>
        <span className="elapsed"><small>시연 기준</small><span>{change}</span></span>
      </span>
    </button>
  )
}

function Receipt({ i, r }) {
  return (
    <div className="receipt">
      <button className="jump" onClick={() => showLog(r.ts)}><time title={r.at}>{new Date(r.ts).toTimeString().slice(0, 8)}</time><span>{loc(i)}</span><b>{r.no}</b></button>
      <CopyButton no={r.no} />
    </div>
  )
}
