export default function Phrases({ items }) {
  const list = items.filter(Boolean)
  return list.map((text, k) => <span className="ph" key={k}>{text}{k < list.length - 1 ? ' · ' : ''}</span>)
}
