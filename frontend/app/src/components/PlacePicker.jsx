import { useEffect, useRef, useState } from 'react'
import { FIRE, PLACES, placeCams } from '../data'
import { choosePlace, levelOf, pending, riskOf, useStore } from '../store'
import Icon from './Icon'

export default function PlacePicker() {
  const s = useStore(), [open, setOpen] = useState(false), box = useRef(null), button = useRef(null)
  const name = s.filter < 0 ? '전체 시설' : PLACES[s.filter]

  useEffect(() => {
    if (!open) return
    box.current.querySelector('[aria-selected=true]')?.focus({ preventScroll: true })
    const outside = e => { if (!box.current.contains(e.target)) setOpen(false) }
    document.addEventListener('click', outside)
    return () => document.removeEventListener('click', outside)
  }, [open])

  const choose = v => { choosePlace(v); setOpen(false); button.current.focus() }
  function onKey(e) {
    if (!open) return
    const list = [...box.current.querySelectorAll('li')], k = list.indexOf(document.activeElement)
    if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); button.current.focus() }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); list[(k + (e.key === 'ArrowDown' ? 1 : list.length - 1)) % list.length].focus() }
    else if ((e.key === 'Enter' || e.key === ' ') && k >= 0) { e.preventDefault(); choose(k - 1) }
    else if (e.key === 'Tab') setOpen(false)
  }

  return (
    <div className={'pick' + (open ? ' open' : '')} ref={box} onKeyDown={onKey}>
      <button id="pickBtn" ref={button} aria-haspopup="listbox" aria-expanded={open} aria-label={`시설 선택, 현재 ${name}`} onClick={() => setOpen(!open)}><span>{name}</span><Icon name="down" /></button>
      <ul role="listbox" aria-label="시설 선택">
        {['전체 시설', ...PLACES].map((label, k) => {
          const v = k - 1, ids = placeCams(v), hot = ids.filter(i => pending(s, i)), top = hot.includes(FIRE) ? FIRE : hot[0]
          return (
            <li key={label} role="option" tabIndex={-1} aria-selected={s.filter === v} className={s.filter === v ? 'on' : ''} onClick={() => choose(v)}>
              <b>{label}</b><span className="cnt">CCTV {ids.length}대</span>
              <em className={hot.length ? levelOf(s, top) : ''}>{!hot.length ? '정상' : v < 0 ? `확인 대기 ${hot.length}건` : riskOf(s, top)}</em>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
