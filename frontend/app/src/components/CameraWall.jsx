import { CALM_PIC, FIRE, PICS, clock, loc } from '../data'
import { cams, demoNow, isWide, levelOf, openCase, pending, rank, riskOf, seen, shotTime, useStore } from '../store'
import { useClock, useViewport } from '../hooks'
import { Elapsed } from './Elapsed'

export function Picture({ i }) {
  const s = useStore()
  const burning = i === FIRE && seen(s, FIRE) && !isWide(s)
  return (
    <div className="pic" style={{ backgroundImage: `url(${i === FIRE && !burning ? CALM_PIC : PICS[i]})` }}>
      {burning && <div className="box"><b>불꽃 88%</b></div>}
    </div>
  )
}

function Camera({ i, size = '' }) {
  const s = useStore()
  const time = useClock(() => clock(demoNow()), 500)
  const on = pending(s, i)
  return (
    <button id={'c' + i} className={['cam', size, levelOf(s, i), s.current === i && 'active'].filter(Boolean).join(' ')} aria-pressed={s.current === i} onClick={() => openCase(i)}>
      <Picture i={i} />
      <span className="label">{loc(i)}</span>
      <time>{on ? shotTime(s, i) : time}</time>
      {on && <span className="flag">{riskOf(s, i)}{size && <Elapsed i={i} />}</span>}
      {size === 'big' && s.done[i] && <span className="flag ended">{s.done[i].state}</span>}
    </button>
  )
}

function wideColumns(count, [width, height]) {
  if (width <= 740) return Math.min(2, count)
  const fit = c => { const a = width / c / ((height - 130) / Math.ceil(count / c)) / (16 / 9); return Math.min(a, 1 / a) }
  return [1, 2, 3].filter(c => c <= count && count % c === 0).reduce((a, b) => fit(b) > fit(a) ? b : a)
}

export default function CameraWall() {
  const s = useStore(), view = useViewport()
  const ids = cams(s).sort((a, b) => a - b)
  const hot = ids.filter(i => pending(s, i)).sort((a, b) => rank(s, b) - rank(s, a) || a - b)

  if (s.solo) return <div className="wall solo"><Camera i={s.current} /></div>
  if (s.layout === 'same' || !hot.length) {
    const cols = isWide(s) ? wideColumns(ids.length, view) : Math.ceil(Math.sqrt(ids.length))
    return <div className="wall" style={{ '--cols': cols }}>{ids.map(i => <Camera key={i} i={i} />)}</div>
  }

  const keep = s.done[s.current] && ids.includes(s.current) && levelOf(s, hot[0]) !== 'urgent'
  const first = keep ? s.current : hot[0]
  const others = [...hot, ...ids.filter(i => !pending(s, i))].filter(i => i !== first)
  return (
    <div className={'wall risk' + (ids.length === 2 ? ' duo' : '')}>
      <Camera key={first} i={first} size="big" />
      {others.map(i => <Camera key={i} i={i} size={pending(s, i) ? 'second' : ''} />)}
    </div>
  )
}
