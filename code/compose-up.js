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

// Use docker compose via the host daemon
const proc = spawn('docker', ['compose', '-f', composePath, 'up', '-d'], {
  stdio: 'inherit',
  cwd: projectDir,
  env: {
    ...process.env,
    DOCKER_HOST: 'unix:///var/run/docker.sock',
  },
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
