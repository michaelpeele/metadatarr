import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'

const appDir = new URL('../code/backend/app/', import.meta.url)
const mainSource = readFileSync(new URL('main.py', appDir), 'utf8')
const routerSource = readFileSync(new URL('api/v1/__init__.py', appDir), 'utf8')

assert.equal(existsSync(new URL('api/health.py', appDir)), false)
assert.match(mainSource, /@app\.get\("\/health"\)/)
assert.doesNotMatch(routerSource, /health/)

console.log('health route tests passed')
