import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { ALERTS, FIRE } from './data'
import { getState, pending } from './store'

export function useClock(read, every = 250) {
  const [value, setValue] = useState(read)
  const latest = useRef(read)
  latest.current = read
  const now = read()
  if (now !== value) setValue(now)
  useEffect(() => {
    const t = setInterval(() => setValue(latest.current()), every)
    return () => clearInterval(t)
  }, [every])
  return now
}

const onResize = f => { addEventListener('resize', f); return () => removeEventListener('resize', f) }
export function useViewport() {
  const size = useSyncExternalStore(onResize, () => innerWidth + 'x' + innerHeight)
  return size.split('x').map(Number)
}

const calm = matchMedia('(prefers-reduced-motion: reduce)')
const onMotion = f => {
  calm.addEventListener('change', f); document.addEventListener('visibilitychange', f)
  return () => { calm.removeEventListener('change', f); document.removeEventListener('visibilitychange', f) }
}
export const useReducedMotion = () => useSyncExternalStore(onMotion, () => calm.matches)
export const useHidden = () => useSyncExternalStore(onMotion, () => document.hidden)

export function useAlarmSound() {
  useEffect(() => {
    let audio = null, nextAlarm = 0, lastChime = 0
    const chimed = new Set()
    const unlock = () => {
      if (!audio) { try { audio = new AudioContext() } catch { return } }
      if (audio.state === 'suspended') audio.resume()
    }
    const beep = (freq, delay, length, volume) => {
      const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + delay
      o.frequency.value = freq
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(volume, t + .02)
      g.gain.setValueAtTime(volume, t + length - .04); g.gain.linearRampToValueAtTime(0, t + length)
      o.connect(g).connect(audio.destination); o.start(t); o.stop(t + length + .02)
    }
    const timer = setInterval(() => {
      const s = getState(), now = performance.now()
      ALERTS.forEach(i => { if (!s.arrived.includes(i)) chimed.delete(i) })
      if (!s.sound || audio?.state !== 'running' || s.dialog === 'setup') return
      if (pending(s, FIRE) && s.escalated && !s.hushed) {
        if (now >= nextAlarm) { beep(960, 0, .28, .22); beep(720, .32, .28, .22); nextAlarm = now + 1400 }
        return
      }
      if (now - lastChime < 900) return
      const i = [...ALERTS].reverse().find(i => pending(s, i) && !chimed.has(i) && !(i === FIRE && (s.escalated || s.ackAt != null)))
      if (i === undefined) return
      chimed.add(i); lastChime = now
      beep(880, 0, .16, .2); beep(880, .26, .16, .2)
    }, 250)
    addEventListener('pointerdown', unlock, true); addEventListener('keydown', unlock, true)
    return () => { clearInterval(timer); removeEventListener('pointerdown', unlock, true); removeEventListener('keydown', unlock, true) }
  }, [])
}

