import { FIRE, TIMES, loc, sensorPair } from '../data'
import { cams, levelOf, openCase, pending, riskOf, showLog, showTab, useStore } from '../store'
import CopyButton from './CopyButton'
import { Countdown, Elapsed } from './Elapsed'

export default function Ledger() {
  const s = useStore(), waiting = cams(s).sort((a, b) => a - b).filter(i => pending(s, i))
  const receipts = cams(s).filter(i => s.done[i]?.no).sort((a, b) => s.done[b].ts - s.done[a].ts)
  return (
    <div className="ledger">
      <div className="events waiting">
        <div className="flex"><h2>확인 대기<span>{waiting.length}건</span></h2><button className="all" onClick={() => showTab('past')}>전체 이력 보기</button></div>
        {waiting.map(i => <AlertRow key={i} i={i} />)}
        {receipts.map(i => <Receipt key={'n' + i} i={i} r={s.done[i]} />)}
      </div>
      <div className="ledgerFoot">시연용 사진·센서 데이터<span>실제 신고 없음</span></div>
    </div>
  )
}

function AlertRow({ i }) {
  const s = useStore(), fire = i === FIRE, { from, to, unit } = sensorPair(fire)
  return (
    <button type="button" id={'r' + i} aria-current={i === s.current} className={`event incident ${levelOf(s, i)}${i === s.current ? ' active' : ''}`} onClick={() => openCase(i)}>
      <strong>{riskOf(s, i)}</strong>
      <span className="where"><b>{loc(i)}</b><time>{TIMES[i]}</time></span>
      <span className="what">{fire ? '작은 불 · 쓰레기통 불꽃' : '불꽃·연기 미검출'}</span>
      <span className="rise"><span>{fire ? '연기 값' : '온도'}</span><b>{from} → {to}{unit}</b></span>
      <span className="due">{fire && !s.escalated ? <Countdown /> : <Elapsed i={i} />}</span>
    </button>
  )
}

function Receipt({ i, r }) {
  return (
    <div className="receipt">
      <button className="jump" onClick={() => showLog(r.ts)}><strong>모의 접수</strong><span className="where"><b>{loc(i)}</b><time>{TIMES[i]}</time></span><b className="no">{r.no}</b></button>
      <CopyButton no={r.no} />
    </div>
  )
}
