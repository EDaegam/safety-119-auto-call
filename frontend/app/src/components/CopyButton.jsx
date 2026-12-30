import { useState } from 'react'

function copyOld(text) {
  const t = document.createElement('textarea')
  t.value = text
  t.style.cssText = 'position:fixed;top:0;left:0;opacity:0'
  document.body.append(t)
  t.select()
  const ok = document.execCommand('copy')
  t.remove()
  return ok
}

export default function CopyButton({ no }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    let ok = true
    try { await navigator.clipboard.writeText(no) } catch { ok = copyOld(no) }
    if (!ok) return window.prompt('접수번호 복사', no)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }
  return <button className="copy" aria-label={`${no} 복사`} onClick={copy}><span aria-live="polite">{copied ? '복사됨' : '복사'}</span></button>
}
