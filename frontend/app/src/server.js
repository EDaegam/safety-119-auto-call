import { getState, set, toast } from './store'

const given = document.querySelector('meta[name=server-url]')?.content
const fallback = given ? new URL(given, location.href).href : `http://${location.protocol === 'http:' ? location.hostname : 'localhost'}:8000`
const read = () => { try { return localStorage.getItem('119.server') } catch { return null } }

set({ serverUrl: given ? fallback : read() || fallback, server: 'idle', video: false, wanted: null })

export function isTeamServer() {
  try { return /^https?:$/.test(location.protocol) && new URL(getState().serverUrl).origin === location.origin } catch { return false }
}
export const canCall = () => getState().server === 'ok' || isTeamServer()

let turn = 0
export async function connect(url = getState().serverUrl) {
  const mine = ++turn
  url = url.trim().replace(/\/+$/, '')
  set({ server: 'connecting' })
  let ok = false
  try {
    if (/^https?:$/.test(new URL(url).protocol)) ok = (await (await fetch(url + '/api/health', { signal: AbortSignal.timeout(8000) })).json()).status === 'ok'
  } catch { ok = false }
  if (mine !== turn) return
  if (!ok) return set({ server: 'off' })
  try { localStorage.setItem('119.server', url) } catch { set({ notice: '서버 주소를 저장하지 못했습니다.' }) }
  set({ serverUrl: url, server: 'ok', serverTurn: mine })
}

export async function call(path) {
  const res = await fetch(getState().serverUrl + path, { signal: AbortSignal.timeout(8000) })
  if (!res.ok) throw new Error(String(res.status))
  return res.json()
}

export const openEvent = id => set({ view: 'server', video: false, wanted: { id, key: Date.now() } })

export async function resetServer() {
  if (!confirm('팀 서버의 실시간 판정 기록을 모두 비울까요?\n다른 컴퓨터에서도 함께 사라집니다.')) return
  set({ dialog: null })
  try {
    const res = await fetch('/demo/reset', { method: 'POST', headers: { 'X-Demo-Reset': '1' } })
    if (!res.ok) throw new Error()
    const { deleted } = await res.json()
    toast(deleted ? `실시간 판정 기록 ${deleted}건을 비웠습니다` : '비울 실시간 판정 기록이 없습니다', true)
    if (getState().server === 'ok') connect()
  } catch { toast('실시간 판정 기록을 비우지 못했습니다') }
}
