import { useEffect, useRef } from 'react'

export default function Modal({ open, onClose, children, ...rest }) {
  const ref = useRef(null)
  useEffect(() => {
    if (open && !ref.current.open) ref.current.showModal()
    if (!open && ref.current.open) ref.current.close()
  }, [open])
  return <dialog ref={ref} onClose={onClose} {...rest}>{children}</dialog>
}
