import { ACK_LIMIT, TIMES, span, toSec } from '../data'
import { demoNow, levelOf, pending, recordOf, resultWait, timeLeft, useStore } from '../store'
import { useClock } from '../hooks'

export function Elapsed({ i }) {
  const s = useStore()
  const text = useClock(() => span(demoNow() - toSec(TIMES[i])))
  return pending(s, i) ? <span className={'ago ' + levelOf(s, i)}>{text} 경과</span> : null
}

export function Took({ i }) {
  const r = recordOf(useStore(), i)
  return r?.took != null ? <span className="took">처리 {span(r.took)}</span> : null
}

export function Countdown() {
  const s = useStore()
  const left = useClock(() => span(timeLeft(s)))
  return <span className="countdown">{s.ackAt == null ? '즉시 신고까지' : '재확인까지'} <em>{left}</em></span>
}

export function Left() {
  const s = useStore()
  return <em>{useClock(() => span(timeLeft(s)))}</em>
}

export function Drain() {
  const s = useStore()
  const width = useClock(() => (timeLeft(s) / (s.ackAt == null ? ACK_LIMIT : resultWait(s)) * 100).toFixed(1))
  return <i className="drain"><i style={{ width: width + '%' }} /></i>
}
