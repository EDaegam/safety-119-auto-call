import { useEffect, useRef } from 'react'
import { sensorPair } from '../data'
import { useStore } from '../store'
import { useHidden, useReducedMotion } from '../hooks'

export function usePlaying() {
  const s = useStore(), reduced = useReducedMotion(), hidden = useHidden()
  return s.playTrace && !reduced && !hidden && s.view === 'live' && s.dialog === null
}

function useLoop(playing, draw) {
  const latest = useRef(draw)
  latest.current = draw
  useEffect(() => {
    if (!playing) return
    let id = 0
    const frame = t => {
      const k = (t % 6000) / 6000
      latest.current(k, Math.min(1, k * 1.35))
      id = requestAnimationFrame(frame)
    }
    id = requestAnimationFrame(frame)
    return () => cancelAnimationFrame(id)
  }, [playing])
}

export function Slope() {
  const beam = useRef(null)
  useLoop(usePlaying(), (k, f) => {
    beam.current.style.transform = `translate(${6 + 88 * f}%,0)`
    beam.current.style.opacity = Math.min(1, (1 - k) * 10, k * 14)
  })
  return <span className="slope" aria-hidden="true"><i ref={beam} /></span>
}

export default function SensorTrace({ fire }) {
  const { from, to, unit, fromTime, toTime, change } = sensorPair(fire)
  const cursor = useRef(null), value = useRef(null)
  useLoop(usePlaying(), (k, f) => {
    cursor.current.style.transform = `translate(${2 + 96 * f}%,${(53 - 44 * f) / 62 * 100}%)`
    cursor.current.style.opacity = Math.min(1, (1 - k) * 12, k * 14)
    value.current.textContent = (from + (to - from) * f).toFixed(1) + unit
  })
  return (
    <div className={'trace ' + (fire ? 'smoke' : 'heat')}>
      <div className="endpoints"><span>직전 <b>{from}{unit}</b></span><strong>{change}</strong><span>감지 <b>{to}{unit}</b></span></div>
      <div className="plotBox">
        <svg className="plot" viewBox="0 0 300 62" preserveAspectRatio="none" aria-hidden="true">
          <defs><linearGradient id="fillTrace" x2="0" y2="1"><stop stopColor="currentColor" stopOpacity=".28" /><stop offset="1" stopColor="currentColor" stopOpacity=".015" /></linearGradient></defs>
          <path className="guides" d="M6 9H294 M6 31H294 M6 53H294 M78 4V58 M150 4V58 M222 4V58" />
          <path fill="url(#fillTrace)" stroke="none" d="M6 53L294 9V59H6Z" />
          <path className="track" d="M6 53L294 9" vectorEffect="non-scaling-stroke" />
        </svg>
        <i className="cursor" ref={cursor} />
      </div>
      <div className="sampleTimes"><time>{fromTime}</time><span>시연 기준</span><time>{toTime}</time></div>
      <div className="traceFoot"><span className="movingValue">변화 재생 <b aria-hidden="true" ref={value} /></span><span className="stillValue">감지 기록</span><span className="movingValue">중간값은 예시</span></div>
    </div>
  )
}
