import { useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import { call, canCall, openEvent } from '../server'
import { TAGS, search } from '../search'
import Icon from './Icon'
import Phrases from './Phrases'

export default function SearchBox() {
  const s = useStore(), box = useRef(null), input = useRef(null)
  const [open, setOpen] = useState(false), [query, setQuery] = useState(''), [events, setEvents] = useState([]), [old, setOld] = useState(null)
  const groups = open ? search(query, events, s) : null
  const no = query.trim().toUpperCase(), wholeNo = /^(E|C|119)-\d{8}-\d{4}$/.test(no)
  const missing = open && wholeNo && groups?.length === 0

  useEffect(() => {
    if (!open || !canCall()) return
    let live = true
    const load = () => call('/api/events?limit=200').then(list => live && setEvents(list)).catch(() => {})
    load()
    const t = setInterval(load, 5000)
    return () => { live = false; clearInterval(t) }
  }, [open])
  useEffect(() => {
    setOld(null)
    if (!missing || !canCall()) return
    let live = true
    call('/api/reports/' + encodeURIComponent(no)).then(r => live && setOld(r)).catch(() => {})
    return () => { live = false }
  }, [missing, no])
  useEffect(() => { if (open) input.current.focus() }, [open])

  const close = () => setOpen(false)
  const pick = go => { close(); input.current.blur(); go() }
  function onKey(e) {
    const hits = [...box.current.querySelectorAll('#findOut button')], k = hits.indexOf(document.activeElement)
    if (e.key === 'Escape') { e.stopPropagation(); setQuery(''); close(); document.activeElement.blur() }
    else if (e.key === 'ArrowDown') { e.preventDefault(); hits[Math.min(k + 1, hits.length - 1)]?.focus() }
    else if (e.key === 'ArrowUp') { e.preventDefault(); (hits[k - 1] ?? input.current).focus() }
    else if (e.key === 'Enter' && e.target === input.current && !e.nativeEvent.isComposing && query.trim()) box.current.querySelector('.hit')?.click()
  }

  return (
    <div id="find" role="search" className={open ? 'on' : ''} ref={box} onKeyDown={onKey}
      onBlur={e => { if (!box.current.contains(e.relatedTarget)) close() }}>
      <button id="findBtn" aria-label="검색 열기" aria-expanded={open} onClick={() => setOpen(true)}><Icon name="search" /></button>
      <input id="findQ" ref={input} type="text" placeholder="접수번호 · 즉시 신고 · 구역" aria-label="알림 검색" autoComplete="off" spellCheck="false" maxLength="60"
        value={query} onFocus={() => setOpen(true)} onClick={() => setOpen(true)} onChange={e => { setQuery(e.target.value); setOpen(true) }} />
      {open && (
        <div id="findOut" onMouseDown={e => { if (e.target.closest('button')) e.preventDefault() }}>
          {!groups && <><h3>자주 찾는 말</h3><div className="tags">{TAGS.map(t => <button key={t} onClick={() => { setQuery(t); input.current.focus() }}>{t}</button>)}</div></>}
          {groups?.map(g => (
            <div key={g.title}>
              <h3>{g.title} {g.rows.length}건</h3>
              {g.rows.slice(0, 30).map(r => (
                <button className="hit" key={r.key} onClick={() => pick(r.open)}>
                  <b className={r.kind}>{r.name}</b><span>{r.where}</span><time>{r.at}</time><small><Phrases items={r.info} /></small>
                </button>
              ))}
              {g.rows.length > 30 && <p>최근 30건만 표시</p>}
            </div>
          ))}
          {groups?.length === 0 && (old
            ? <><h3>실시간 판정 1건</h3><button className="hit" onClick={() => pick(() => openEvent(old.event_id))}><b>접수</b><span>{old.receipt_no}</span></button></>
            : <p>검색 결과 없음</p>)}
        </div>
      )}
    </div>
  )
}
