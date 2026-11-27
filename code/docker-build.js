#!/usr/bin/env node
/**
 * Direct Docker Engine API build caller via unix socket.
 * Builds a Docker image from a tarball context.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');

const SOCK = '/var/run/docker.sock';
const CONTEXT_TAR = '/tmp/metadatarr-build-context.tar.gz';
const IMAGE_TAG = 'metadatarr:latest';
const DOCKERFILE = 'Dockerfile';

// Read the tarball
const contextData = fs.readFileSync(CONTEXT_TAR);

// Build API request
const buildPath = `/build?t=${encodeURIComponent(IMAGE_TAG)}&dockerfile=${encodeURIComponent(DOCKERFILE)}`;

console.log(`[*] Building ${IMAGE_TAG} from ${CONTEXT_TAR}`);
console.log(`[*] Docker socket: ${SOCK}`);
console.log(`[*] API path: ${buildPath}`);

const req = http.request(
  {
    method: 'POST',
    socketPath: SOCK,
    path: buildPath,
    headers: {
      Host: 'docker',
      'Content-Type': 'application/x-tar',
      'Content-Length': contextData.length,
    },
  },
  (res) => {
    console.log(`[*] Response status: ${res.statusCode}`);
    if (res.statusCode >= 400) {
      console.error(`[!] Build failed with status ${res.statusCode}`);
    }
    
    // Stream response (build output)
    res.on('data', (chunk) => {
      process.stdout.write(chunk.toString());
    });
    
    res.on('end', () => {
      console.log('\n[*] Build complete.');
      process.exit(res.statusCode >= 400 ? 1 : 0);
    });
  }
);

req.on('error', (err) => {
  console.error(`[!] Error: ${err.message}`);
  process.exit(1);
});

req.write(contextData);
req.end();
