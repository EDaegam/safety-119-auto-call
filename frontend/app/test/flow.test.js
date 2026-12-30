import { beforeAll, beforeEach, expect, test, vi } from 'vitest'

let store
beforeAll(async () => {
  vi.useFakeTimers({ now: new Date(2026, 11, 30, 15) })
  const kept = new Map()
  vi.stubGlobal('localStorage', { getItem: k => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) })
  vi.stubGlobal('document', { hidden: false, activeElement: null, getElementById: () => null })
  vi.stubGlobal('scrollTo', () => {})
  vi.stubGlobal('scrollY', 0)
  vi.stubGlobal('innerWidth', 1280)
  vi.stubGlobal('requestAnimationFrame', f => setTimeout(f, 0))
  store = await import('../src/store')
})
beforeEach(() => { store.setLayout('risk'); store.restart() })
const pass = seconds => { for (let k = 0; k < seconds * 5; k++) { vi.advanceTimersByTime(200); store.tick() } }

test('1분 동안 확인하지 않으면 즉시 신고로 올라가고 E 번호로 접수된다', () => {
  pass(11)
  expect(store.riskOf(store.getState(), 0)).toBe('현장 확인')
  pass(60)
  expect(store.riskOf(store.getState(), 0)).toBe('즉시 신고')
  store.finish(0, true)
  expect(store.getState().done[0].no).toMatch(/^E-20261230-/)
})
test('확인한 뒤에는 10분을 기다리고 진화 완료로 닫을 수 있다', () => {
  pass(11)
  store.acknowledge()
  pass(120)
  expect(store.riskOf(store.getState(), 0)).toBe('조치 중')
  store.extinguish()
  expect(store.getState().done[0]).toMatchObject({ state: '초기 진화 완료', no: '' })
})
test('오탐은 사유가 있어야 닫힌다', () => {
  pass(6)
  expect(store.finish(4, false)).toBe(false)
  store.setDraft(4, '난방기 열기')
  expect(store.finish(4, false)).toBe(true)
  expect(store.getState().done[4].state).toBe('오탐 종결')
})
test('다시 시작한 뒤에도 지난 화재 기록은 감지된 상태로 보인다', () => {
  const old = store.getState().log.find(e => e.i === 0)
  expect(store.seen(store.getState(), 0)).toBe(false)
  store.showLog(old.ts)
  expect(store.seen(store.getState(), 0)).toBe(true)
  expect(store.shotTime(store.getState(), 0)).toBe('13:04:12')
})
test('불꽃 알림도 사유를 적으면 오탐으로 닫힌다', () => {
  pass(11)
  expect(store.finish(0, false)).toBe(false)
  store.setDraft(0, '용접 불꽃')
  store.finish(0, false)
  expect(store.getState().done[0]).toMatchObject({ state: '오탐 종결', note: '용접 불꽃', no: '' })
})
