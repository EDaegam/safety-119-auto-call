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

  const calm = ids.filter(i => !pending(s, i)), mid = hot.slice(1), cols = calm.length < 2 ? 1 : 2
  const side = calm.slice(0, mid.length ? 4 : 6), under = calm.slice(side.length)
  const rest = calm.length === 1 && !mid.length ? 1 : (cols - side.length % cols) % cols
  return (
    <div className="wall risk">
      <Camera i={hot[0]} size="big" />
      <div className="riskSide"><div>
        {mid.length > 0 && <div className="mid">{mid.map(i => <Camera key={i} i={i} size="second" />)}</div>}
        {calm.length > 0 && <div className="calm" style={{ '--c': cols }}>
          {side.map(i => <Camera key={i} i={i} />)}
          {rest > 0 && <span className="calmSum" style={{ gridColumn: 'span ' + rest }}>나머지 {calm.length}대</span>}
        </div>}
      </div></div>
      {under.length > 0 && <div className="calm under">{under.map(i => <Camera key={i} i={i} />)}</div>}
    </div>
  )
}
