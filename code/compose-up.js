#!/usr/bin/env node
/**
 * Docker Compose runner via Docker Engine API.
 * Reads docker-compose.yml and uses docker compose CLI via exec.
 */
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const projectDir = '/codebase/MetaDatarr/code';
const composePath = path.join(projectDir, 'docker-compose.yml');

console.log(`[*] Running docker compose up from ${projectDir}`);
console.log(`[*] Compose file: ${composePath}`);

// Only forward the host variables compose interpolation actually needs. Passing
// the entire host environment would expose unrelated secrets to compose and to
// any container that interpolates them.
const COMPOSE_ENV_ALLOWLIST = [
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
];

const composeEnv = {};
for (const name of COMPOSE_ENV_ALLOWLIST) {
  if (process.env[name] !== undefined) {
    composeEnv[name] = process.env[name];
  }
}
composeEnv.DOCKER_HOST = 'unix:///var/run/docker.sock';

// Use docker compose via the host daemon
const proc = spawn('docker', ['compose', '-f', composePath, 'up', '-d'], {
  stdio: 'inherit',
  cwd: projectDir,
  env: composeEnv,
});

proc.on('exit', (code) => {
  if (code === 0) {
    console.log('\n[✓] Compose up completed successfully');
    process.exit(0);
  } else {
    console.error(`\n[!] Compose up failed with code ${code}`);
    process.exit(code);
  }
});

proc.on('error', (err) => {
  console.error(`[!] Error: ${err.message}`);
  process.exit(1);
});
