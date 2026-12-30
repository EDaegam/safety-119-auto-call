import { cams, restart, set, setMode, useStore } from '../store'
import CameraWall from './CameraWall'
import Icon from './Icon'
import Ledger from './Ledger'
import PlacePicker from './PlacePicker'
import PlanView from './PlanView'

export default function Monitor() {
  const s = useStore(), count = cams(s).length, mode = s.solo ? 'solo' : s.plan ? 'plan' : 'wall'
  const modes = [['wall', count === 2 ? 'two' : 'six', count + '분할'], ['solo', 'single', '1분할'], ['plan', 'plan', '배치도']]
  return (
    <section className="monitor control">
      <div className="viewer">
        <div className="tools">
          <div className="location"><PlacePicker /><small>CCTV {count}대</small></div>
          <div className="mode" role="group" aria-label="화면 분할">
            {modes.map(([id, icon, name]) => <button key={id} aria-pressed={mode === id} className={mode === id ? 'on' : ''} onClick={() => setMode(id)}><Icon name={icon} />{name}</button>)}
            <button id="replayBtn" onClick={restart}>처음부터</button>
            <button id="layoutBtn" onClick={() => set({ dialog: 'setup' })}>화면 구성</button>
          </div>
        </div>
        {s.plan ? <PlanView /> : <CameraWall />}
      </div>
      <Ledger />
    </section>
  )
}
