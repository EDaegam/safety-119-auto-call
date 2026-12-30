import { FIRE, HEAT, PLACES, loc } from '../data'
import { levelOf, openCase, recordOf, useStore } from '../store'

const Units = ({ xs, y, w, h }) => xs.map(x => <rect key={x} className="unit" x={x} y={y} width={w} height={h} />)
const Note = ({ x, y, anchor, children }) => <text className="note" x={x} y={y} textAnchor={anchor}>{children}</text>
function Stairs({ x, y, w, h, vertical }) {
  let d = ''
  if (vertical) for (let k = y + 6; k < y + h; k += 6) d += `M${x} ${k}h${w}`
  else for (let k = x + 6; k < x + w; k += 6) d += `M${k} ${y}v${h}`
  return <g className="stair"><rect x={x} y={y} width={w} height={h} /><path d={d} /></g>
}

function Mall() {
  return <>
    <rect className="floor" x="20" y="140" width="560" height="80" />
    <Units xs={[52, 102, 152, 202, 252, 352, 402, 452, 502]} y={72} w={46} h={64} />
    <Units xs={[52, 102, 152, 202, 252, 302, 352, 402, 452, 502]} y={224} w={46} h={64} />
    <Stairs x={20} y={140} w={26} h={80} /><Stairs x={554} y={140} w={26} h={80} /><Stairs x={302} y={72} w={46} h={64} vertical />
    {[120, 250, 380, 510].map(x => <rect key={x} className="pillar" x={x - 5} y="175" width="10" height="10" />)}
    <path className="wallLine" d="M20 140H580V220H20Z" /><path className="wallLine" d="M300 142V218" strokeDasharray="3 5" opacity=".6" />
    <Note x="22" y="132">1번 출구</Note><Note x="578" y="132" anchor="end">2번 출구</Note><Note x="325" y="64" anchor="middle">3번 출구</Note>
  </>
}
function Convention() {
  return <>
    <rect className="floor" x="20" y="40" width="200" height="280" /><rect className="floor" x="240" y="40" width="340" height="280" />
    <path className="wallLine" d="M220 160V40H20V320H220V200" /><path className="wallLine" d="M240 160V40H580V320H240V200" /><path className="wallLine" d="M220 160H240M220 200H240" />
    <path className="glass" d="M20 52V140M20 220V308" /><rect className="unit" x="92" y="168" width="64" height="26" /><Note x="124" y="210" anchor="middle">안내 데스크</Note>
    {[96, 146, 196, 246].map(y => <Units key={y} xs={[272, 326, 380, 434, 488]} y={y} w={40} h={28} />)}
    <Note x="26" y="182">정문</Note><Stairs x={160} y={262} w={44} h={44} vertical />
  </>
}
function Station() {
  return <>
    <rect className="floor" x="20" y="30" width="560" height="170" /><rect className="floor" x="20" y="236" width="560" height="68" />
    <path className="wallLine" d="M20 30H580V200H20Z" /><path className="wallLine" d="M20 236H580V304H20Z" />
    <Units xs={[200, 222, 244, 266, 288, 310, 332, 354, 376]} y={122} w={10} h={28} /><Note x="292" y="168" anchor="middle">개찰구</Note>
    <Units xs={[42]} y={52} w={46} h={18} /><Units xs={[42]} y={78} w={46} h={18} /><Note x="44" y="112">발매기</Note>
    <Stairs x={470} y={176} w={70} h={66} vertical /><Note x="505" y="168" anchor="middle">계단</Note>
    <path className="glass" d="M24 304H466M544 304H576" strokeDasharray="14 6" opacity=".8" /><path className="rail" d="M20 318H580M20 334H580" /><Note x="576" y="330" anchor="end">선로</Note>
  </>
}

const PLANS = [
  { Draw: Mall, zones: [[46, 140, 254, 80, 'A통로', 56, 160], [300, 140, 254, 80, 'B통로', 310, 160]], cams: [[64, 196, 0], [536, 164, 180]], sensors: [[0, 196, 150, '연기'], [1, 440, 150, '연기']], spot: [262, 204, '쓰레기통 불꽃'] },
  { Draw: Convention, zones: [[20, 40, 200, 280, '로비', 32, 60], [240, 40, 340, 280, '전시홀', 252, 60]], cams: [[40, 296, -50], [560, 62, 135]], sensors: [[0, 176, 70, '연기'], [1, 410, 62, '연기']] },
  { Draw: Station, zones: [[20, 30, 560, 170, '대합실', 32, 50], [20, 236, 450, 68, '승강장', 32, 256]], cams: [[560, 48, 155], [40, 280, 0]], sensors: [[0, 322, 84, '온도'], [1, 300, 262, '연기']] },
]

function Sensor({ x, y, type, level, value }) {
  return <>
    {level && <circle className={'ring ' + level} cx={x} cy={y} r="11" />}
    {type === '온도'
      ? <path className={'sensor ' + level} d={`M${x} ${y - 7}l7 12h-14z`}><title>온도 센서</title></path>
      : <rect className={'sensor ' + level} x={x - 5} y={y - 5} width="10" height="10"><title>연기 감지기</title></rect>}
    {level && <><rect className="valBg" x={x + 11} y={y - 10} width={value.length * 7.4 + 10} height="20" /><text className="val" x={x + 16} y={y + 4}>{value}</text></>}
  </>
}

export default function PlanMap() {
  const s = useStore(), place = s.current >> 1, plan = PLANS[place]
  const mark = i => s.view === 'past' && recordOf(s, i) ? { [FIRE]: 'urgent', [HEAT]: 'review' }[i] ?? '' : levelOf(s, i)
  const sel = i => i === s.current ? ' sel' : ''
  return (
    <svg className="map" viewBox="0 0 600 360" role="img" aria-label={PLACES[place] + ' 배치도'}>
      <plan.Draw />
      {plan.zones.map(([x, y, w, h, name, lx, ly], k) => {
        const i = place * 2 + k
        return <g key={i}><rect className={`zone ${mark(i)}${sel(i)}`} x={x} y={y} width={w} height={h} onClick={() => openCase(i)}><title>{loc(i)}</title></rect><text className="zname" x={lx} y={ly}>{name}</text></g>
      })}
      {plan.sensors.map(([k, x, y, type]) => {
        const i = place * 2 + k, hit = (i === FIRE && type === '연기') || (i === HEAT && type === '온도')
        return <Sensor key={i} x={x} y={y} type={type} level={hit ? mark(i) : ''} value={i === FIRE ? '연기 14' : '46°C'} />
      })}
      {plan.cams.map(([x, y, angle], k) => {
        const i = place * 2 + k
        return <g key={i} className={`pcam ${mark(i)}${sel(i)}`} transform={`translate(${x} ${y})`} onClick={() => openCase(i)}><title>{`카메라 · ${loc(i)}`}</title><path className="cone" transform={`rotate(${angle})`} d="M0 0L66-27A72 72 0 0 1 66 27Z" /><circle r="7.5" /></g>
      })}
      {plan.spot && mark(place * 2) && <Spot at={plan.spot} />}
    </svg>
  )
}

function Spot({ at: [x, y, name] }) {
  return <>
    <circle className="ring urgent" cx={x} cy={y} r="9" /><path className="spot" d={`M${x} ${y - 7}l7 7-7 7-7-7z`} />
    <rect className="valBg" x={x - 4} y={y + 12} width={name.length * 12.6 + 12} height="21" /><text className="val" x={x + 2} y={y + 27}>{name}</text>
  </>
}
