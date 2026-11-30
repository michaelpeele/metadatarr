import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import process from 'node:process'

const root = new URL('../', import.meta.url)
const read = (relative) => readFileSync(new URL(relative, root), 'utf8')

let failures = 0

function check(label, fn) {
  try {
    fn()
    console.log(`ok - ${label}`)
  } catch (error) {
    failures += 1
    console.error(`not ok - ${label}: ${error.message}`)
  }
}

const rootPackage = JSON.parse(read('package.json'))
const version = rootPackage.version

check('root package.json version is MAJOR.MINOR.PATCH', () => {
  assert.match(version, /^\d+\.\d+\.\d+$/)
})

const frontendPackage = JSON.parse(read('code/frontend/package.json'))
check('frontend package.json version matches root', () => {
  assert.equal(frontendPackage.version, version)
})

const lockfile = JSON.parse(read('code/frontend/package-lock.json'))
check('frontend lockfile top-level version matches root', () => {
  assert.equal(lockfile.version, version)
})
check('frontend lockfile packages[""] version matches root', () => {
  assert.ok(lockfile.packages && lockfile.packages[''], 'lockfile packages[""] missing')
  assert.equal(lockfile.packages[''].version, version)
})

check('optional VERSION file, if present, matches root', () => {
  const versionPath = fileURLToPath(new URL('VERSION', root))
  if (!existsSync(versionPath)) {
    return
  }
  assert.equal(readFileSync(versionPath, 'utf8').trim(), version)
})

const changelog = read('CHANGELOG.md')
check('CHANGELOG.md has an Unreleased heading', () => {
  assert.match(changelog, /^## \[Unreleased\]/m)
})
check(`CHANGELOG.md has a ${version} heading`, () => {
  assert.match(changelog, new RegExp(`^## \\[${version.replace(/\./g, '\\.')}\\]`, 'm'))
})

const docker = read('.github/workflows/docker-publish.yml')
check('docker publish workflow keeps exact ref tag', () => {
  assert.match(docker, /type=ref,event=tag/)
})
check('docker publish workflow keeps latest raw tag', () => {
  assert.match(docker, /type=raw,value=latest/)
})
check("docker publish workflow keeps 'v*' tag trigger", () => {
  assert.match(docker, /^\s+tags:\s*\n\s+- 'v\*'/m)
})
check('docker publish workflow has no semver aliases', () => {
  assert.doesNotMatch(docker, /type=semver/)
  assert.doesNotMatch(docker, /type=raw,value=v\d+(\.\d+)*\b/)
})

check('root test chain runs test:versioning', () => {
  const testScript = rootPackage.scripts && rootPackage.scripts.test
  assert.ok(testScript, 'root package.json has no test script')
  assert.match(testScript, /npm run test:versioning\b/)
})

if (failures > 0) {
  console.error(`\n${failures} versioning check(s) failed`)
  process.exit(1)
}

console.log('\nversioning checks passed')
