import { expect, test } from 'vitest'
import { nextReceipt, receiptType, sensorPair, span } from '../src/data'
import { falseRate, summarize } from '../src/stats'

const at = new Date(2026, 11, 30, 15).getTime()
const zone = (zone_id, alerts, rest = {}) => ({ zone_id, alerts, detections: alerts, confirmed: 0, resolved: 0, dismissed: 0, waiting: 0, ...rest })

test('접수번호는 E와 C를 합쳐 하루 단위로 센다', () => {
  expect(nextReceipt('E', at, [])).toBe('E-20261230-0001')
  expect(nextReceipt('C', at, [{ no: 'E-20261230-0004' }, { no: 'C-20261229-0009' }, { no: '' }])).toBe('C-20261230-0005')
  expect(receiptType('C-20261230-0005')).toBe('C · 현장 확인')
  expect(receiptType('119-20261230-0001')).toBe('')
})
test('시간과 센서 변화를 읽기 쉽게 쓴다', () => {
  expect([span(9), span(65), span(3660)]).toEqual(['9초', '1분 05초', '1시간 1분'])
  expect(sensorPair(true).change).toBe('1초간 +10')
})
test('통계는 등록된 구역을 층으로 묶고 나머지는 따로 모은다', () => {
  const s = summarize({ zones: [zone('A동-1층', 5, { dismissed: 3, confirmed: 1, waiting: 1 }), zone('위치 모름', 9)], causes: [] })
  expect(s.buildings.map(b => [b.name, b.floors.map(f => f.floor)])).toEqual([['A동', ['3층', '2층', '1층']], ['B동', ['2층', '1층']]])
  expect(s.top.zone_id).toBe('A동-1층')
  expect(s.tied).toBe(1)
  expect(s.others.map(z => z.zone_id)).toEqual(['위치 모름'])
  expect(s.total.alerts).toBe(14)
  expect(falseRate(s.top)).toBe(75)
})
test('기록이 없어도 통계가 깨지지 않는다', () => {
  const s = summarize({ zones: [], causes: [] })
  expect(s.top.alerts).toBe(0)
  expect(falseRate(s.top)).toBeNull()
})
