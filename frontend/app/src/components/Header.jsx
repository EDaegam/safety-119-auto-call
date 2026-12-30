import { openPage, set, setOption, showTab, useStore } from '../store'
import Icon from './Icon'
import SearchBox from './SearchBox'

const MENU = [['live', '현장 관제'], ['past', '처리 이력'], ['server', '실시간 판정'], ['stats', '구역별 통계'], ['intro', '프로젝트 소개']]

export default function Header() {
  const s = useStore()
  return (
    <header>
      <div className="brand">이대감<i>119</i></div>
      <nav>
        {MENU.map(([view, name]) => (
          <button key={view} id={'menu-' + view} className={s.view === view ? 'on' : ''} aria-pressed={s.view === view}
            onClick={() => view === 'live' || view === 'past' ? showTab(view) : openPage(view)}>{name}</button>
        ))}
      </nav>
      <SearchBox />
      <div className="utility">
        <span>모의 관제　·　실제 신고 없음</span>
        <SoundButton on={s.sound} />
        <button id="settings" aria-label="시연 설정" onClick={() => set({ dialog: 'prefs' })}><Icon name="settings" /></button>
      </div>
    </header>
  )
}

function SoundButton({ on }) {
  const label = on ? '소리 끄기' : '소리 켜기'
  return (
    <button id="sndBtn" className={on ? '' : 'off'} aria-label={label} onClick={() => setOption('sound', !on)}>
      <span className="t">{label}</span>
      <svg viewBox="2 4 19 16" aria-hidden="true"><path d="M3 9.5h3.5L11 5.5v13l-4.5-4H3z" /><path d={on ? 'M14.5 9a4 4 0 0 1 0 6M17 6.5a7.5 7.5 0 0 1 0 11' : 'M14.5 9.5l5 5M19.5 9.5l-5 5'} /></svg>
    </button>
  )
}
