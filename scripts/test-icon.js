import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const sourceIcon = readFileSync(new URL('../code/frontend/public/favicon.svg', import.meta.url), 'utf8')
const indexHtml = readFileSync(new URL('../code/frontend/index.html', import.meta.url), 'utf8')
const distIcon = readFileSync(new URL('../code/frontend/dist/favicon.svg', import.meta.url), 'utf8')
const distHtml = readFileSync(new URL('../code/frontend/dist/index.html', import.meta.url), 'utf8')

assert.match(sourceIcon, /^<svg\b/)
assert.match(sourceIcon, /aria-label="MetaDatarr icon"/)
assert.match(sourceIcon, /stroke="#38bdf8"/)
assert.match(sourceIcon, /fill="#f8fafc"/)
assert.equal((sourceIcon.match(/<rect\b/g) || []).length >= 10, true)
assert.equal((sourceIcon.match(/<path\b/g) || []).length >= 5, true)

assert.match(indexHtml, /href="\/favicon\.svg"/)
assert.match(distHtml, /href="\/favicon\.svg"/)
assert.equal(distIcon, sourceIcon)

console.log('icon tests passed')
