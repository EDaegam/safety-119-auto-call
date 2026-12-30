import { readFileSync, writeFileSync } from 'node:fs'

const at = path => new URL(path, import.meta.url)
const slot = '<script type="application/octet-stream" id="deckData">'
const page = readFileSync(at('dist/index.html'), 'utf8')
if (page.split(slot + '</script>').length !== 2) throw new Error('발표를 넣을 자리가 없습니다')
const deck = readFileSync(at('../../docs/presentation/plan-presentation.html')).toString('base64')
writeFileSync(at('../mockup/index.html'), page.replace(slot, () => slot + deck))
