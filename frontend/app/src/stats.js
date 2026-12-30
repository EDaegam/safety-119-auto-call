export const OUTCOMES = [['confirmed', '접수'], ['resolved', '진화 완료'], ['dismissed', '오탐'], ['waiting', '확인 대기']]
const DEFAULT_ZONES = ['A동-1층', 'A동-2층', 'A동-3층', 'B동-1층', 'B동-2층']
const none = name => ({ zone_id: name, alerts: 0, detections: 0, confirmed: 0, dismissed: 0, resolved: 0, waiting: 0 })

export function summarize({ zones: rows, causes }, registered = DEFAULT_ZONES) {
  const zones = rows.map(z => ({ ...none(z.zone_id), ...z }))
  const known = registered.map(name => zones.find(z => z.zone_id === name) ?? none(name))
  const others = zones.filter(z => !registered.includes(z.zone_id))
  const buildings = []
  for (const zone of known) {
    const [, name, floor] = zone.zone_id.match(/^(.+)-(.+)$/) ?? [null, '기타', zone.zone_id]
    let b = buildings.find(b => b.name === name)
    if (!b) buildings.push(b = { name, floors: [] })
    b.floors.push({ ...zone, floor })
  }
  buildings.forEach(b => b.floors.sort((a, c) => parseInt(c.floor) - parseInt(a.floor)))
  const total = none('전체')
  for (const z of zones) for (const k of Object.keys(total)) if (k !== 'zone_id') total[k] += z[k]
  const top = known.reduce((a, b) => b.alerts > a.alerts ? b : a, known[0])
  const tied = known.filter(z => z.alerts === top.alerts).length
  return { buildings, tied, others, total, top, most: Math.max(1, ...known.map(z => z.alerts)), causes }
}

export function falseRate(z) {
  const handled = z.confirmed + z.resolved + z.dismissed
  return handled ? Math.round(z.dismissed / handled * 100) : null
}
