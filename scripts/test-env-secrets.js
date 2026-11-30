import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

const gitignore = read('../.gitignore');
const template = read('../code/.env.example');
const config = read('../code/backend/app/core/config.py');
const compose = read('../code/docker-compose.yml');
const main = read('../code/backend/app/main.py');
const startStack = read('../code/start-stack.js');
const composeUp = read('../code/compose-up.js');
const nginx = read('../code/nginx.conf');
const packageJson = JSON.parse(read('../package.json'));

// 1. The example template must be trackable while every other .env path stays ignored.
assert.match(gitignore, /^\.env$/m, '.env is no longer ignored');
assert.match(gitignore, /^\.env\.\*$/m, '.env.* is no longer ignored');
assert.match(gitignore, /^\.env\.\*\n!\.env\.example$/m, '!.env.example must follow .env.*');
assert.deepEqual(
  gitignore.split('\n').filter((line) => line.startsWith('!')),
  ['!.env.example'],
  'unexpected negation in .gitignore',
);

// 2. Template completeness: every Settings field plus every deploy-only name.
const settingsNames = [...config.matchAll(/^    ([A-Z][A-Z0-9_]*):/gm)].map((match) => match[1]);
assert.ok(settingsNames.length >= 25, 'expected at least 25 Settings names in config.py');
for (const name of settingsNames) {
  assert.match(template, new RegExp(`^# ${name}=`, 'm'), `template missing Settings name ${name}`);
}

const deployOnlyNames = [
  'TS_AUTHKEY',
  'TS_CERT_DOMAIN',
  'TS_DATA_DIR',
  'TS_STATE_DIR',
  'TS_EXTRA_ARGS',
  'TS_SERVE_CONFIG',
  'WEB_PORT',
  'DOCKER_GID',
  'CODEBASE_ROOT',
  'METADATARR_INITIAL_API_KEY',
];
for (const name of deployOnlyNames) {
  assert.match(template, new RegExp(`^# ${name}=`, 'm'), `template missing deploy-only name ${name}`);
}
for (const prefix of ['REQUEST_LOG_', 'RATE_LIMIT_', 'CACHE_REFRESH_']) {
  assert.ok(
    settingsNames.some((name) => name.startsWith(prefix)),
    `config.py has no ${prefix} names`,
  );
  for (const name of settingsNames.filter((entry) => entry.startsWith(prefix))) {
    assert.match(template, new RegExp(`^# ${name}=`, 'm'), `template missing ${name}`);
  }
}
assert.match(template, /placeholder-only|PLACEHOLDER|EXAMPLES/i, 'template must explain placeholder values');
assert.match(template, /ignored `code\/\.env`/, 'template must direct real keys to a local ignored .env');
assert.match(template, /deprecated deploy alias of `INITIAL_API_KEY`/i, 'deprecated alias not documented');

// Placeholders only: no active assignments and no value that resembles a live credential.
for (const line of template.split('\n')) {
  const trimmed = line.trim();
  if (trimmed.startsWith('#') || trimmed === '') continue;
  assert.ok(!/^[A-Z][A-Z0-9_]*\s*=/.test(trimmed), `active assignment in template: ${trimmed}`);
}
const liveSecretPatterns = [
  /tskey-[A-Za-z0-9_-]{8,}/,
  /\bsk-[A-Za-z0-9]{16,}\b/,
  /\bghp_[A-Za-z0-9]{16,}\b/,
  /\bAKIA[A-Z0-9]{12,}\b/,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /\bBearer\s+[A-Za-z0-9._-]{12,}/,
  /(?<![\w])[A-Fa-f0-9]{32,}(?![\w])/,
  /(?<![\w+/])[A-Za-z0-9+/]{40,}={0,2}(?![\w+/=])/,
];
for (const [name, text] of [['.env.example', template], ['docker-compose.yml', compose]]) {
  for (const pattern of liveSecretPatterns) {
    assert.ok(!pattern.test(text), `${name} contains a value resembling a live secret: ${pattern}`);
  }
}

// 3. Compose interpolates secrets; it never carries a literal secret value.
assert.match(compose, /TS_AUTHKEY=\$\{TS_AUTHKEY:-\}/, 'TS_AUTHKEY must be interpolated');
assert.match(
  compose,
  /INITIAL_API_KEY=\$\{METADATARR_INITIAL_API_KEY:-\}/,
  'INITIAL_API_KEY must interpolate the deprecated alias',
);
assert.ok(!/(?:^|\s)(?:INITIAL_API_KEY|TS_AUTHKEY)=(?!\$\{)/m.test(compose), 'literal secret in compose');

// 4. Startup never writes the seeded plaintext key to logs or stdout.
assert.ok(!/logger\.info\([^\n]*settings\.INITIAL_API_KEY/.test(main), 'plaintext key logged at startup');
assert.ok(!/print\([^\n]*settings\.INITIAL_API_KEY/.test(main), 'plaintext key printed at startup');
assert.match(main, /logger\.info\("Initial API key generated during startup\."\)/, 'fixed log message missing');
assert.match(main, /print\("MetaDatarr initial API key was seeded during startup\."\)/, 'fixed print message missing');

// 5. Container create failures log status only, never the raw response body.
const createErrorLines = startStack
  .split('\n')
  .filter((line) => line.includes('Failed to create container'));
assert.equal(createErrorLines.length, 1, 'expected one container-create error log');
assert.ok(createErrorLines[0].includes('res.status'), 'create error must log status');
assert.ok(!/res\.body|JSON\.stringify/.test(createErrorLines[0]), 'create error logs the raw body');

// 6. Access logs must not include a request line (which can carry a query secret).
const logFormat = nginx.match(/log_format main[\s\S]*?;\n/)?.[0] ?? '';
assert.ok(logFormat, 'log_format main missing');
assert.ok(!logFormat.includes('$request'), 'log_format main still logs $request');
assert.ok(logFormat.includes('$uri'), 'log_format main must log $uri only');

// 7. Compose child gets an explicit allowlist, never the entire host environment.
assert.ok(!/\.\.\.\s*process\.env/.test(composeUp), 'compose-up.js spreads process.env');
assert.match(composeUp, /^const COMPOSE_ENV_ALLOWLIST = \[/m, 'compose env allowlist missing');
for (const name of [
  'PATH',
  'HOME',
  'DOCKER_HOST',
  'TS_AUTHKEY',
  'TS_DATA_DIR',
  'TS_EXTRA_ARGS',
  'TS_CERT_DOMAIN',
  'WEB_PORT',
  'METADATARR_INITIAL_API_KEY',
  'INITIAL_API_KEY',
  'DOCKER_GID',
  'CODEBASE_ROOT',
  'COMPOSE_PROFILES',
  'COMPOSE_FILE',
  'CORS_ALLOWED_ORIGINS',
  'RATE_LIMIT_PER_KEY_ENABLED',
  'RATE_LIMIT_PER_KEY_MAX_REQUESTS',
  'RATE_LIMIT_PER_KEY_WINDOW_SECONDS',
]) {
  assert.match(composeUp, new RegExp(`'${name}'`), `compose env allowlist missing ${name}`);
}
assert.match(composeUp, /env: composeEnv/, 'compose child does not use the allowlist');
assert.match(composeUp, /composeEnv\.DOCKER_HOST = 'unix:\/\/\/var\/run\/docker\.sock'/, 'docker host override changed');

// Active docs must use the real Settings names and the canonical DB default.
const docPaths = [
  '../code/README.md',
  '../code/DOCKER.md',
  '../.project_documents/TECHNICAL.md',
  '../.project_documents/DESIGN.md',
];
const staleDocNames = [
  ['METADATARR_KEY', /\bMETADATARR_KEY\b/],
  ['TMDB_API_KEY', /\bTMDB_API_KEY\b/],
  ['PORT', /\bPORT\b/],
  ['UI_PORT', /\bUI_PORT\b/],
  ['LOG_LEVEL', /\bLOG_LEVEL\b/],
  ['IMAGE_CACHE_ENABLED', /\bIMAGE_CACHE_ENABLED\b/],
  ['CACHE_TTL_*', /CACHE_TTL_[A-Z]+/],
];
for (const docPath of docPaths) {
  const doc = read(docPath);
  for (const [name, pattern] of staleDocNames) {
    assert.ok(!pattern.test(doc), `${docPath} still documents retired name ${name}`);
  }
  assert.ok(doc.includes('INITIAL_API_KEY'), `${docPath} missing canonical INITIAL_API_KEY`);
  assert.ok(
    doc.includes('METADATARR_INITIAL_API_KEY'),
    `${docPath} missing deprecated alias explanation`,
  );
  assert.ok(
    doc.includes('sqlite+aiosqlite:////data/metadatarr.db'),
    `${docPath} missing canonical DATABASE_URL default`,
  );
}

// Test registration.
assert.equal(packageJson.scripts['test:env-secrets'], 'node scripts/test-env-secrets.js', 'focused script missing');
assert.ok(packageJson.scripts.test.includes('npm run test:env-secrets'), 'root test chain missing focused script');

console.log('env secrets contract ok');
