#!/usr/bin/env node
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)
const { isMetaPromptHandoff, checkHandoffPaths } = require('../src/engine.js')

const target = process.argv[2] || path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '.looparr', 'next_prompt.txt')
const resolved = path.resolve(target)

let text
try {
  text = readFileSync(resolved, 'utf8')
} catch (error) {
  console.error(`Cannot read handoff file ${resolved}: ${error.message}`)
  process.exit(1)
}

const result = isMetaPromptHandoff(text)
if (result.poisoned) {
  console.error(`Rejected handoff in ${resolved}: ${result.reason}`)
  process.exit(1)
}

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const pathResult = checkHandoffPaths(text, projectRoot)
if (pathResult.poisoned) {
  console.error(`Rejected handoff in ${resolved}: ${pathResult.reason}`)
  process.exit(1)
}

console.log(`Handoff clean: ${resolved}`)
