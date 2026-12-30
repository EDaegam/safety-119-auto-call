import { ALERTS, FIRE, TIMES, day, loc } from './data'
import { openCase, pending, riskOf, showLog, showTab } from './store'
import { openEvent } from './server'

export const TAGS = ['즉시 신고', '현장 확인', '진화 완료', '오탐', '동영상', '센서 고장']
const STATUS = { WAITING: '확인 대기', CONFIRMED: '접수 완료', DISMISSED: '오탐 처리', RESOLVED: '진화 완료', NORMAL: '정상' }
const flat = t => String(t ?? '').toLowerCase().replace(/\s+/g, '')

export function eventView(e) {
  const kind = e.decision === 'REPORT' ? 'E' : e.decision === 'NORMAL' ? '' : 'C'
  const state = e.status === 'WAITING' && e.acked_at ? '조치 중' : STATUS[e.status] || ''
  const tags = [e.source === 'VIDEO' && '동영상', e.sensor_fault && e.source !== 'VIDEO' && '센서 고장', e.image_fault && '사진 없음', !e.zone_known && '위치 확인 필요', e.overdue_reason]
  return {
    key: 's' + e.id, kind, name: { E: '즉시 신고', C: '현장 확인', '': '정상' }[kind], where: e.zone_id,
    at: e.last_received_at.slice(5, 16).replace('-', '/').replace('T', ' '), info: [e.receipt_no, state, ...tags].filter(Boolean),
    open: () => openEvent(e.id),
  }
}
function fromServer(e) {
  const v = eventView(e), fire = v.kind === 'E' || e.image_score >= .15 || e.sensor_abnormal
  return { ...v, more: [v.kind && '알림', v.kind === 'C' && '사람 확인', fire && '화재 불', e.receipt_no && '모의 접수', e.detector_id, e.last_received_at] }
}
function fromDemo(s) {
  const waiting = ALERTS.filter(i => pending(s, i)).map(i => ({
    key: 'w' + i, kind: riskOf(s, i) === '즉시 신고' ? 'E' : 'C', name: riskOf(s, i), where: loc(i), at: TIMES[i],
    info: ['확인 대기', i === FIRE ? '불꽃 감지' : '온도 상승'], more: ['알림', '화재', i === FIRE ? '불 연기' : '온도'], open: () => { if (s.view !== 'live') showTab('live'); openCase(i) },
  }))
  return waiting.concat(s.log.map(r => {
    const kind = r.esc || /^E-/.test(r.no || '') ? 'E' : 'C'
    return {
      key: 'l' + r.ts + r.i, kind, name: kind === 'E' ? '즉시 신고' : '현장 확인', where: loc(r.i), at: day(r.ts), info: [r.no, r.state, r.note].filter(Boolean),
      more: ['알림', '화재', r.i === FIRE ? '불꽃 연기' : '온도', r.no && '모의 접수', /진화/.test(r.state) && '진화 완료'], open: () => showLog(r.ts),
    }
  }))
}

export function search(query, events, s) {
  const words = query.trim().split(/[\s·,]+/).map(flat).filter(Boolean)
  if (!words.length) return null
  const match = r => { const text = flat([r.name, r.where, r.at, ...r.info, ...r.more.filter(Boolean)].join(' ')); return words.every(w => text.includes(w)) }
  const wantsNormal = words.some(w => '정상'.includes(w))
  return [
    { title: '실시간 판정', rows: events.map(fromServer).filter(r => r.kind || wantsNormal).filter(match) },
    { title: '현장 관제 시연', rows: fromDemo(s).filter(match) },
  ].filter(g => g.rows.length)
}
