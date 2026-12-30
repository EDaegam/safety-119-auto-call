import cam0 from './assets/cam0.jpg'
import cam1 from './assets/cam1.jpg'
import cam2 from './assets/cam2.jpg'
import cam3 from './assets/cam3.jpg'
import cam4 from './assets/cam4.jpg'
import cam5 from './assets/cam5.jpg'
import calm from './assets/cam0-calm.jpg'

export const PICS = [cam0, cam1, cam2, cam3, cam4, cam5]
export const CALM_PIC = calm
export const PLACES = ['역전지하상가', '대전컨벤션센터', '유성온천역']
export const ZONES = ['A통로', 'B통로', '로비', '전시홀', '대합실', '승강장']
export const TIMES = ['13:04:12', '12:45:00', '12:51:12', '12:36:30', '13:04:06', '12:21:00']
export const ORDER = [0, 4, 2, 1, 3, 5]
export const FIRE = 0
export const HEAT = 4
export const ALERTS = [HEAT, FIRE]
export const START_TIME = '13:04:02'
export const ACK_LIMIT = 60

export const loc = i => PLACES[i >> 1] + ' ' + ZONES[i]
export const placeCams = place => ORDER.filter(i => place < 0 || i >> 1 === place)
export const toSec = t => t.split(':').reduce((a, v) => a * 60 + Number(v), 0)
export const clock = sec => new Date(sec * 1000).toISOString().slice(11, 19)

export function span(sec) {
  sec = Math.max(0, Math.floor(sec))
  const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60
  return h ? `${h}시간 ${m}분` : m ? `${m}분 ${String(s).padStart(2, '0')}초` : `${s}초`
}

export function day(ts) {
  const d = new Date(ts), z = n => String(n).padStart(2, '0')
  return `${z(d.getMonth() + 1)}/${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}`
}

export function sensorPair(fire) {
  const to = TIMES[fire ? FIRE : HEAT], unit = fire ? '' : '°C'
  const [a, b] = fire ? [4, 14] : [27, 46]
  return { from: a, to: b, unit, fromTime: clock(toSec(to) - 1), toTime: to, change: `1초간 +${b - a}${unit}` }
}

const TYPES = { E: '즉시 신고', C: '현장 확인' }
export const receiptType = no => /^[EC]-/.test(no) ? `${no[0]} · ${TYPES[no[0]]}` : ''

export function nextReceipt(type, ts, log) {
  const d = new Date(ts)
  const today = d.getFullYear() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0')
  const last = Math.max(0, ...log.map(e => String(e.no || '').split('-')).filter(p => p[1] === today).map(p => Number(p[2]) || 0))
  return `${type}-${today}-${String(last + 1).padStart(4, '0')}`
}
