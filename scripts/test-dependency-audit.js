import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const rootPath = fileURLToPath(new URL('../', import.meta.url))

const acceptedExceptions = new Map([
  ['GHSA-68fv-2mgg-jv7q', { package: 'source-map-js', severity: 'high', reason: 'frontend build tool excluded from runtime image' }],
  ['GHSA-587h-7wmj-h5pm', { package: 'vite', severity: 'high', reason: 'dev server excluded from runtime image' }],
  ['GHSA-5gmw-xhrv-c9v3', { package: 'tinypool', severity: 'critical', reason: 'vitest worker excluded from runtime image' }],
  ['GHSA-85c8-ppgw-ccpr', { package: 'tinypool', severity: 'critical', reason: 'vitest worker excluded from runtime image' }],
  ['GHSA-5xrq-8626-4rwp', { package: 'vitest', severity: 'critical', reason: 'vitest UI server excluded from runtime image' }]
])

const shippedImageAdvisories = new Set()

const severityRank = { low: 1, moderate: 2, high: 3, critical: 4 }

function fail(message) {
  console.error(`dependency audit failed: ${message}`)
  process.exit(2)
}

function firstLine(text) {
  return String(text ?? '').trim().split(/\r?\n/)[0] || 'no diagnostic output'
}

function normalizeSeverity(value) {
  const severity = String(value ?? '').toLowerCase()
  return ['low', 'moderate', 'high', 'critical'].includes(severity) ? severity : 'unknown'
}

function advisoryId(advisory) {
  const match = String(advisory.url ?? '').match(/GHSA-[a-z0-9-]+/i)
  return match ? match[0] : String(advisory.source ?? advisory.id ?? '')
}

function inspect(result, label) {
  if (result.error) fail(`${label} could not run: ${result.error.message}`)
  if (result.status === null) fail(`${label} stopped by signal: ${result.signal ?? 'unknown'}`)
  if (result.status > 1) fail(`${label} exited ${result.status}: ${firstLine(result.stderr)}`)
}

function runJson(command, args, label) {
  const result = spawnSync(command, args, {
    cwd: rootPath,
    encoding: 'utf8',
    maxBuffer: 16 * 1024 * 1024
  })
  inspect(result, label)
  try {
    return JSON.parse(result.stdout)
  } catch {
    fail(`${label} returned unreadable output (exit ${result.status}): ${firstLine(result.stderr)}`)
  }
}

function runNpmAudit() {
  const label = 'npm audit'
  const result = spawnSync('npm', ['audit', '--prefix', 'code/frontend', '--audit-level=high'], {
    cwd: rootPath,
    encoding: 'utf8',
    maxBuffer: 16 * 1024 * 1024
  })
  inspect(result, label)
  return { status: result.status, payload: runJson('npm', ['audit', '--prefix', 'code/frontend', '--audit-level=high', '--json'], label) }
}

function runPipAudit(requirements) {
  const label = `pip-audit ${requirements}`
  const result = spawnSync('pip-audit', ['-r', requirements], {
    cwd: rootPath,
    encoding: 'utf8',
    maxBuffer: 16 * 1024 * 1024
  })
  inspect(result, label)
  return { status: result.status, payload: runJson('pip-audit', ['-r', requirements, '--format', 'json'], label) }
}

function parseNpm(payload, status, label) {
  if (payload.error) fail(`${label} error: ${firstLine(payload.error.message ?? JSON.stringify(payload.error))}`)
  try {
    assert.ok(payload.vulnerabilities && typeof payload.vulnerabilities === 'object', 'missing vulnerabilities data')
  } catch (error) {
    fail(`${label} response invalid: ${error.message}`)
  }

  const findings = []
  for (const [packageName, vulnerability] of Object.entries(payload.vulnerabilities)) {
    for (const via of vulnerability.via ?? []) {
      if (typeof via === 'string') continue
      const id = advisoryId(via)
      if (!id) continue
      findings.push({
        id,
        package: via.name ?? packageName,
        severity: normalizeSeverity(via.severity ?? vulnerability.severity)
      })
    }
  }
  if (findings.length === 0 && status !== 0) {
    fail(`${label} exited ${status} without parseable advisories: ${firstLine(payload.metadata?.error)}`)
  }
  return findings
}

function parsePip(payload, status, label) {
  try {
    assert.ok(Array.isArray(payload.dependencies), 'missing dependencies data')
  } catch (error) {
    fail(`${label} response invalid: ${error.message}`)
  }

  const findings = []
  for (const dependency of payload.dependencies) {
    for (const vulnerability of dependency.vulns ?? []) {
      const advisory = vulnerability.advisory && typeof vulnerability.advisory === 'object' ? vulnerability.advisory : {}
      const id = String(vulnerability.id ?? advisory.id ?? advisory.github_id ?? '')
      if (!id) continue
      findings.push({
        id,
        package: dependency.name,
        severity: normalizeSeverity(vulnerability.severity ?? advisory.severity)
      })
    }
  }
  if (findings.length === 0 && status !== 0) {
    fail(`${label} exited ${status} without parseable advisories`)
  }
  return findings
}

function report(label, status, findings) {
  const blocking = []
  const accepted = []
  const informational = []

  for (const finding of findings) {
    const exception = acceptedExceptions.get(finding.id)
    const reviewedException = exception &&
      exception.package === finding.package &&
      exception.severity === finding.severity
    const rank = severityRank[finding.severity] ?? 0

    if (rank >= 3 && reviewedException) {
      accepted.push(finding)
    } else if (finding.severity === 'unknown' || rank >= 3 || shippedImageAdvisories.has(finding.id)) {
      blocking.push(finding)
    } else {
      informational.push(finding)
    }
  }

  const severityOrder = (finding) => (severityRank[finding.severity] ?? 0)
  const printFindings = (items, state) => {
    for (const finding of [...items].sort((a, b) => severityOrder(b) - severityOrder(a))) {
      const exception = acceptedExceptions.get(finding.id)
      const suffix = state === 'accepted' && exception ? `: ${exception.reason}` : ''
      console.log(`  ${finding.id} ${finding.severity} ${finding.package}: ${state}${suffix}`)
    }
  }

  console.log(`${label}: exit=${status}, ${findings.length} findings, ${blocking.length} blocking`)
  if (findings.length === 0) console.log('  no known advisories')
  printFindings(accepted, 'accepted')
  printFindings(informational, 'non-blocking')
  printFindings(blocking, 'BLOCKING')
  return blocking
}

const npmResult = runNpmAudit()
const runtimeResult = runPipAudit('code/backend/requirements.txt')
const devResult = runPipAudit('code/backend/requirements-dev.txt')

const blocking = [
  ...report('npm audit', npmResult.status, parseNpm(npmResult.payload, npmResult.status, 'npm audit')),
  ...report('pip-audit requirements.txt', runtimeResult.status, parsePip(runtimeResult.payload, runtimeResult.status, 'pip-audit requirements.txt')),
  ...report('pip-audit requirements-dev.txt', devResult.status, parsePip(devResult.payload, devResult.status, 'pip-audit requirements-dev.txt'))
]

if (blocking.length > 0) {
  fail(`${blocking.length} blocking advisories`)
}
console.log('dependency audit tests passed')
