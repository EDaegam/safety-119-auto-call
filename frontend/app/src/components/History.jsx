import { useState } from 'react'
import { ALERTS, FIRE, TIMES, day, loc, span, toSec } from '../data'
import { firstVerdict, levelOf, openCase, openLog, openPlan, pending, pickedLog, riskOf, showLog, showTab, useStore } from '../store'
import CopyButton from './CopyButton'
import { Elapsed } from './Elapsed'
import Phrases from './Phrases'
import PlanMap from './PlanMap'

export default function History() {
  const s = useStore(), waiting = ALERTS.filter(i => pending(s, i)).sort((a, b) => toSec(TIMES[b]) - toSec(TIMES[a]))
  const count = f => s.log.filter(f).length
  const tally = [['모의 접수', count(e => e.no)], ['오탐', count(e => e.state === '오탐 종결')], ['초기 진화', count(e => e.state === '초기 진화 완료')], ['대기', waiting.length]]
  return (
    <section className="monitor hist">
      <div className="histTop">
        <button className="returnBtn" onClick={() => showTab('live')}>뒤로가기</button>
        <h2>처리 이력</h2>
        <p className="tally">{tally.map(([name, n]) => <span key={name}>{name} <b>{n}</b></span>)}</p>
        <Lookup />
      </div>
      <div className="histList">
        <div className="hrow hcols" aria-hidden="true"><div className="hmain"><span>감지</span><span>처리</span><span>위치</span><span>내용 · 접수번호</span></div><span className="hact" /></div>
        {waiting.map(i => (
          <Row key={i} id={'r' + i} i={i} kind={levelOf(s, i)} on={s.picked === null && s.current === i} state={riskOf(s, i)} onClick={() => openCase(i)}
            facts={['최초 판정 ' + firstVerdict(s, i), <Elapsed key="t" i={i} />]} what={i === FIRE ? '불꽃 감지 · 연기 값 상승' : '온도 상승 · 불꽃 미검출'} />
        ))}
        {s.log.map(e => (
          <Row key={e.ts + '-' + e.i} id={'l' + e.ts} i={e.i} kind={e.no ? 'sent' : 'closed'} on={s.picked === e.ts} state={e.state} no={e.no} onClick={() => openLog(e.ts)}
            facts={['최초 판정 ' + firstVerdict(s, e.i, e), e.took != null && '처리 ' + span(e.took), day(e.ts)]} what={e.no ? <b className="no">{e.no}</b> : e.note || '메모 없음'} />
        ))}
        {!waiting.length && !s.log.length && <p className="empty">감지된 기록 없음</p>}
      </div>
      {(pickedLog(s) || pending(s, s.current)) && (
        <section className="histPlan">
          <div className="flex">
            <h3><span className="pt">감지 당시 위치</span><span><Phrases items={[loc(s.current), TIMES[s.current]]} /></span></h3>
            <button className="all" onClick={() => openPlan(s.current)}>지금 배치도 보기</button>
          </div>
          <PlanMap />
        </section>
      )}
      <div className="hint">시연용 사진·센서 데이터</div>
    </section>
  )
}

function Row({ id, i, kind, on, state, facts, what, no, onClick }) {
  return (
    <div className={`hrow ${kind}${on ? ' active' : ''}`}>
      <button id={id} className="hmain" aria-current={on} onClick={onClick}>
        <time>{TIMES[i]}</time><strong>{state}</strong>
        <span className="where"><b>{loc(i)}</b><small><Phrases items={facts} /></small></span>
        <span className="hwhat">{what}</span>
      </button>
      <span className="hact">{no && <CopyButton no={no} />}</span>
    </div>
  )
}

function Lookup() {
  const s = useStore(), [no, setNo] = useState(''), [failed, setFailed] = useState(false)
  function submit(e) {
    e.preventDefault()
    const found = s.log.find(e => e.no && e.no === no.trim().toUpperCase())
    setFailed(!found)
    if (found) { setNo(found.no); showLog(found.ts) }
  }
  return (
    <form onSubmit={submit}>
      <input id="q" aria-label="모의 접수번호" placeholder={failed ? '없는 번호' : '예: E-20261230-0001'} value={no} onChange={e => setNo(e.target.value)} required />
      <button className="primary">조회</button>
      {failed && <output id="fail">일치하는 접수번호 없음</output>}
    </form>
  )
}
