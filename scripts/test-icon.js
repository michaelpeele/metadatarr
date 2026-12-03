import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const sourceIcon = readFileSync(new URL('../code/frontend/public/favicon.svg', import.meta.url), 'utf8')
const indexHtml = readFileSync(new URL('../code/frontend/index.html', import.meta.url), 'utf8')
const distIcon = readFileSync(new URL('../code/frontend/dist/favicon.svg', import.meta.url), 'utf8')
const distHtml = readFileSync(new URL('../code/frontend/dist/index.html', import.meta.url), 'utf8')
const appleTouchIcon = readFileSync(new URL('../code/frontend/public/apple-touch-icon.png', import.meta.url))

assert.match(sourceIcon, /^<svg\b/)
assert.match(sourceIcon, /aria-label="MetaDatarr icon"/)
assert.match(sourceIcon, /stroke="#38bdf8"/)
assert.match(sourceIcon, /fill="#f8fafc"/)
assert.equal((sourceIcon.match(/<rect\b/g) || []).length >= 10, true)
assert.equal((sourceIcon.match(/<path\b/g) || []).length >= 5, true)

assert.match(indexHtml, /href="\/favicon\.svg"/)
assert.match(distHtml, /href="\/favicon\.svg"/)
assert.equal(distIcon, sourceIcon)

const pngSignature = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])
assert.deepEqual(appleTouchIcon.subarray(0, 8), pngSignature)
assert.equal(appleTouchIcon.readUInt32BE(16), 180)
assert.equal(appleTouchIcon.readUInt32BE(20), 180)

assert.match(indexHtml, /name="viewport"[^>]*viewport-fit=cover/)
assert.match(indexHtml, /name="theme-color"[^>]*content="#0f172a"/)
assert.match(indexHtml, /name="apple-mobile-web-app-capable"[^>]*content="yes"/)
assert.match(indexHtml, /name="apple-mobile-web-app-status-bar-style"[^>]*content="black-translucent"/)
assert.match(indexHtml, /name="apple-mobile-web-app-title"[^>]*content="MetaDatarr"/)
assert.match(indexHtml, /rel="apple-touch-icon"[^>]*href="\/apple-touch-icon\.png"/)

console.log('icon tests passed')
