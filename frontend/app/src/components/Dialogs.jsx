import { useRef } from 'react'
import { loc } from '../data'
import { clearRecords, restart, set, setLayout, setOption, shotTime, useStore } from '../store'
import { useReducedMotion } from '../hooks'
import { isTeamServer, resetServer } from '../server'
import { Picture } from './CameraWall'
import Icon from './Icon'
import Modal from './Modal'


export default function Dialogs() {
  return <><Preferences /><Setup /><Large /></>
}

function Switch({ name, children, value }) {
  return <label className="switch"><input type="checkbox" checked={value} onChange={e => setOption(name, e.target.checked)} />{children}</label>
}

function Preferences() {
  const s = useStore(), reduced = useReducedMotion(), open = s.dialog === 'prefs'
  return (
    <Modal id="prefs" open={open} onClose={() => open && set({ dialog: null })}>
      <div className="flex"><h2>시연 설정</h2><button onClick={() => set({ dialog: null })}>닫기</button></div>
      <p>시연용 사진·센서 값 / 모의 접수 내역 브라우저 저장</p>
      <Switch name="playTrace" value={s.playTrace}>센서 변화 재생</Switch>
      <p id="motionNote">{reduced ? '시스템 동작 줄이기 적용 중' : '현장 관제에서만 재생'}</p>
      <Switch name="sound" value={s.sound}>알림음 (현장 확인 2번 · 즉시 신고 반복)</Switch>
      <Switch name="fastAck" value={s.fastAck}>재확인 시간 시연용 30초 (기본 10분)</Switch>
      <Switch name="hoverLock" value={s.hoverLock}>발표에서 마우스 올려도 화면 안 바뀌게</Switch>
      <div className="prefLinks">
        <button onClick={() => set({ dialog: 'setup' })}>화면 구성 다시 고르기</button>
        <button onClick={restart}>평상시부터 다시 보기</button>
        <button onClick={clearRecords}>시연 기록 초기화</button>
        {isTeamServer() && <button onClick={resetServer}>실시간 판정 기록 비우기</button>}
      </div>
    </Modal>
  )
}

const CHOICES = [
  { value: 'risk', name: '위험한 곳 크게', text: '위험도가 높은 순서로 화면이 커집니다.', grid: 'grow', cells: ['r1', 'r2', 'n', 'n', 'n', 'n'] },
  { value: 'same', name: '같은 크기 유지', text: '자리는 그대로 두고 테두리로만 알립니다.', grid: 'same', cells: ['r1', '', '', '', 'r2', ''] },
]
function Mini({ kind = '', cells, name }) {
  return <div><div className={'mini ' + kind}>{cells.map((c, k) => <i key={k} className={c} />)}</div><small>{name}</small></div>
}
function Setup() {
  const s = useStore(), form = useRef(null), open = s.dialog === 'setup'
  const save = () => open && setLayout(new FormData(form.current).get('layout') || 'risk')
  return (
    <Modal id="setup" open={open} onClose={save} aria-labelledby="setupTitle">
      <h2 id="setupTitle">감지됐을 때 CCTV 배치</h2>
      <p>평상시에는 모두 같은 크기입니다. 나중에 설정에서 바꿀 수 있습니다.</p>
      <form method="dialog" ref={form} key={String(open)}>
        <div className="choices" role="radiogroup" aria-labelledby="setupTitle">
          {CHOICES.map(c => (
            <label className="choice" key={c.value}>
              <b><input type="radio" name="layout" value={c.value} defaultChecked={(s.layout || 'risk') === c.value} />{c.name}</b><span>{c.text}</span>
              <div className="minis" aria-hidden="true"><Mini cells={['', '', '', '', '', '']} name="평상시" /><Mini kind={c.grid} cells={c.cells} name="감지됐을 때" /></div>
            </label>
          ))}
        </div>
        <div className="setupGo"><button>이 구성으로 보기</button></div>
      </form>
    </Modal>
  )
}

function Large() {
  const s = useStore(), open = s.dialog === 'large'
  return (
    <Modal id="large" open={open} onClose={() => open && set({ dialog: null })} aria-label="감지 영상 확대">
      {open && <><div className="flex"><b>{loc(s.current)}　{shotTime(s, s.current)}</b><button className="closeView" onClick={() => set({ dialog: null })}><Icon name="close" />닫기</button></div><Picture i={s.current} /></>}
    </Modal>
  )
}
