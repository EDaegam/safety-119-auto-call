const PATHS = {
  expand: 'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6',
  down: 'M6 9l6 6 6-6',
  single: 'M3 4h18v16H3z',
  two: 'M3 4h18v16H3z M12 4v16',
  six: 'M2 4h20v16H2z M2 12h20M9 4v16M15 4v16',
  plan: 'M3 4h18v16H3z M3 12h7v8 M14 4v8h7',
  check: 'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0 M7.5 12l3 3 6-6',
  close: 'M5 5l14 14M5 19 19 5',
  settings: 'M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0',
  search: 'M17 10.5a6.5 6.5 0 1 1-13 0a6.5 6.5 0 1 1 13 0M15.5 15.5 21 21',
}
export default function Icon({ name }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name]} /></svg>
}
