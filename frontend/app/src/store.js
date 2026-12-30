import { useSyncExternalStore } from 'react'
import { flushSync } from 'react-dom'
import { ACK_LIMIT, ALERTS, FIRE, HEAT, START_TIME, TIMES, clock, loc, nextReceipt, placeCams, toSec } from './data'

const read = key => { try { return localStorage.getItem(key) } catch { return null } }
const readJson = (key, empty) => { try { return JSON.parse(read(key)) ?? empty } catch { return empty } }
const write = (key, value) => { try { localStorage.setItem(key, value) } catch { set({ notice: '이 브라우저에서는 기록이 새로고침 후 사라질 수 있습니다.' }) } }

const saved = readJson('119.log', [])
const layout = read('119.layout')

let state = {
  view: 'live',
  filter: -1, current: FIRE, solo: false, plan: false, panel: false, back: null,
  done: readJson('119.training.v5', {}), log: Array.isArray(saved) ? saved : [], picked: null,
  arrived: [], ackAt: null, escalated: false, fastAck: false, hushed: false,
  drafts: {}, error: '', notice: '', toast: null,
  layout: layout === 'risk' || layout === 'same' ? layout : null,
  sound: read('119.sound') !== 'off',
  playTrace: read('119.trace.enabled') !== 'off',
  hoverLock: read('119.hoverLock') !== 'off',
  dialog: null,
}
if (state.layout === null) state.dialog = 'setup'
state.log = ALERTS.filter(i => state.done[i]?.ts).reduce((log, i) => addLog(log, i, state.done[i]), state.log)

const listeners = new Set()
export const getState = () => state
export function set(patch) {
  state = { ...state, ...patch }
  listeners.forEach(f => f())
}
const subscribe = f => { listeners.add(f); return () => listeners.delete(f) }
export const useStore = () => useSyncExternalStore(subscribe, getState)

let openedAt = Date.now()
let lastTick = openedAt
export const demoNow = () => toSec(START_TIME) + (Date.now() - openedAt) / 1000

export const seen = (s, i) => !ALERTS.includes(i) || !!recordOf(s, i) || s.arrived.includes(i)
export const pending = (s, i) => !s.done[i] && s.arrived.includes(i)
export const anyPending = s => ALERTS.some(i => pending(s, i))
export const isWide = s => s.view === 'live' && !s.panel && !anyPending(s)
export const pickedLog = s => s.view === 'past' && s.picked !== null ? s.log.find(e => e.ts === s.picked) ?? null : null
export const recordOf = (s, i) => { const e = pickedLog(s); return e?.i === i ? e : s.done[i] }
export const levelOf = (s, i) => !pending(s, i) ? '' : i === FIRE && s.escalated ? 'urgent' : 'review'
export const rank = (s, i) => !pending(s, i) ? 0 : levelOf(s, i) === 'urgent' ? 3 : i === FIRE ? 2 : 1
export const cams = s => placeCams(s.filter)
export const shotTime = (s, i) => seen(s, i) ? TIMES[i] : START_TIME
export function riskOf(s, i) {
  if (!seen(s, i)) return '정상'
  if (i === FIRE) return s.escalated ? '즉시 신고' : s.ackAt != null && pending(s, FIRE) ? '조치 중' : '현장 확인'
  return i === HEAT ? '현장 확인' : '정상'
}

export const resultWait = s => s.fastAck ? 30 : 600
export const escalateAt = s => s.ackAt == null ? toSec(TIMES[FIRE]) + ACK_LIMIT : s.ackAt + resultWait(s)
export const timeLeft = s => Math.max(0, Math.ceil(escalateAt(s) - demoNow()))
export const escalateWhy = s => s.ackAt == null ? '1분 미확인' : (s.fastAck ? '확인 후 30초' : '확인 후 10분') + ' 미보고'
export function firstVerdict(s, i, r) {
  const up = r ? r.esc : i === FIRE && pending(s, FIRE) && s.escalated
  return (ALERTS.includes(i) ? '현장 확인' : '정상') + (up ? ` → 즉시 신고(${r ? r.escWhy : escalateWhy(s)})` : '')
}

function addLog(log, i, r) {
  if (log.some(e => e.ts === r.ts && e.i === i)) return log
  return [{ ...r, i }, ...log].sort((a, b) => b.ts - a.ts).slice(0, 200)
}
function saveRecords() {
  write('119.training.v5', JSON.stringify(state.done))
  write('119.log', JSON.stringify(state.log))
}
function close(i, record) {
  const r = { ts: Date.now(), at: new Date().toLocaleString('ko-KR'), took: Math.round(demoNow() - toSec(TIMES[i])), ack: null, esc: false, escWhy: '', no: '', ...record }
  set({ done: { ...state.done, [i]: r }, log: addLog(state.log, i, r), picked: r.ts, error: '' })
  saveRecords()
}

export function toast(text, calm = false) {
  const id = Date.now() + Math.random()
  set({ toast: { id, text, calm } })
  setTimeout(() => state.toast?.id === id && set({ toast: null }), 6000)
}

export function showTab(view) {
  if (view === 'live' && state.view === 'past' && state.back) {
    const { y, ...back } = state.back
    set({ ...back, view, back: null, toast: null })
    requestAnimationFrame(() => scrollTo(0, y))
    return
  }
  const back = view === 'past' && state.view !== 'past' ? { filter: state.filter, solo: state.solo, current: state.current, y: scrollY } : null
  set({ view, toast: null, solo: false, filter: -1, back, error: '', ...(view === 'past' ? firstPick() : {}) })
  scrollTo(0, 0)
}
function firstPick() {
  const live = ALERTS.filter(i => pending(state, i)).sort((a, b) => rank(state, b) - rank(state, a))
  if (pending(state, state.current)) return { picked: null }
  if (live.length) return { picked: null, current: live[0] }
  return state.log.length ? { picked: state.log[0].ts, current: state.log[0].i } : { picked: null }
}
export function openPage(view) { set({ view, toast: null }); scrollTo(0, 0) }

export function openCase(i, picked = null) {
  if (isWide(state)) return set({ current: i, solo: state.plan ? state.solo : !state.solo })
  set({ current: i, picked, solo: state.view !== 'past' && state.solo, error: '' })
  if (innerWidth <= 950) requestAnimationFrame(() => {
    const side = document.getElementById('side')
    side?.scrollIntoView(); side?.focus({ preventScroll: true })
  })
}
export function openLog(ts) { const e = state.log.find(e => e.ts === ts); if (e) openCase(e.i, ts) }
export function showLog(ts) {
  if (state.view !== 'past') showTab('past')
  openLog(ts)
  requestAnimationFrame(() => document.getElementById('l' + ts)?.scrollIntoView({ block: 'nearest' }))
}
export function openPlan(i) { set({ view: 'live', back: null, filter: -1, plan: true, solo: false, current: i }); scrollTo(0, 0) }
export function setMode(mode) { set({ solo: mode === 'solo', plan: mode === 'plan' }) }
export function choosePlace(filter) {
  const ids = placeCams(filter)
  set({ filter, solo: false, current: ids.find(i => pending(state, i)) ?? ids[0] })
}
export function choosePlanPlace(k) {
  const ids = [k * 2, k * 2 + 1]
  set({ filter: state.filter >= 0 ? k : -1, current: ids.find(i => pending(state, i)) ?? k * 2 })
}
export function closePanel() { set({ panel: false, solo: false, plan: false }); scrollTo(0, 0) }
export const setDraft = (i, text) => set({ drafts: { ...state.drafts, [i]: text } })

export function acknowledge() {
  if (!pending(state, FIRE) || state.escalated) return
  set({ ackAt: demoNow() })
  toast(`${loc(FIRE)} · 확인 ${clock(state.ackAt)} · ${state.fastAck ? '30초' : '10분'} 안에 결과 보고`, true)
}
export function extinguish() {
  if (!pending(state, FIRE)) return
  close(FIRE, { state: '초기 진화 완료', ack: state.ackAt, note: (state.drafts[FIRE] || '').trim() })
}
export function finish(i, report) {
  if (!pending(state, i)) return true
  const note = (state.drafts[i] || '').trim()
  if (!report && !note) { set({ error: '오탐 사유 입력 필요' }); return false }
  const esc = i === FIRE && state.escalated
  close(i, {
    state: report ? '모의 접수 완료' : '오탐 종결', note, esc, escWhy: esc ? escalateWhy(state) : '',
    ack: i === FIRE ? state.ackAt : null,
    no: report ? nextReceipt(esc ? 'E' : 'C', Date.now(), state.log) : '',
  })
  return true
}

export function restart() {
  openedAt = lastTick = Date.now()
  const done = { ...state.done }
  ALERTS.forEach(i => delete done[i])
  set({
    done, arrived: [], ackAt: null, escalated: false, hushed: false, drafts: {}, error: '', back: null, dialog: null,
    view: 'live', filter: -1, panel: false, solo: false, plan: false, current: FIRE, picked: null,
  })
  saveRecords()
  scrollTo(0, 0)
}
export function clearRecords() {
  if (!confirm('이 화면에서 처리한 시연 기록을 지울까요?')) return
  set({ done: {}, log: [] })
  restart()
}

export function tick() {
  const now = Date.now(), passed = now - lastTick
  lastTick = now
  if (!ALERTS.every(i => seen(state, i))) {
    if (state.dialog === 'setup' || state.view !== 'live' || document.hidden) openedAt += passed
    else if (due().length) fade(() => due().forEach(arrive))
  }
  const late = demoNow() >= escalateAt(state)
  if (late === state.escalated) return
  set({ escalated: late })
  if (late && pending(state, FIRE)) toast(`${loc(FIRE)} · ${escalateWhy(state)} → 즉시 신고`)
}
const due = () => ALERTS.filter(i => !seen(state, i) && demoNow() >= toSec(TIMES[i]))
let fading = false
function fade(change) {
  if (fading) return
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion:reduce)').matches) return change()
  fading = true
  const done = () => { fading = false }
  document.startViewTransition(() => flushSync(change)).finished.then(done, done)
}
function arrive(i) {
  const busy = document.activeElement?.id === 'memo' || (pending(state, state.current) && !!state.drafts[state.current])
  set({
    panel: true, solo: isWide(state) ? false : state.solo, arrived: [...state.arrived, i],
    current: !busy && cams(state).includes(i) ? i : state.current,
  })
}

export function setLayout(layout) {
  const start = state.layout === null
  write('119.layout', layout)
  set({ layout, dialog: null })
  if (start || (!state.done[FIRE] && !state.done[HEAT] && state.ackAt == null)) restart()
  else set({ solo: false, plan: false })
}
export function setOption(key, value) {
  const names = { sound: '119.sound', playTrace: '119.trace.enabled', hoverLock: '119.hoverLock' }
  if (names[key]) write(names[key], value ? 'on' : 'off')
  set({ [key]: value })
}
