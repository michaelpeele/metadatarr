#!/usr/bin/env node
/**
 * Start MetaDatarr containers using Docker Engine API.
 */
const http = require('http');
const fs = require('fs');

const SOCK = '/var/run/docker.sock';
const NETWORK_ID = 'f6ec76bbe66f918b988d78f81cb10a49a79b8ab26adcff7b624772c19c7f51a2';

function dockerRequest(method, path, body = null) {
  return new Promise((resolve, reject) => {
    const options = {
      method,
      socketPath: SOCK,
      path: `/v1.43${path}`,
      headers: {
        'Content-Type': 'application/json',
      },
    };
    
    const req = http.request(options, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        try {
          const json = data ? JSON.parse(data) : {};
          resolve({ status: res.statusCode, body: json });
        } catch (e) {
          resolve({ status: res.statusCode, body: data });
        }
      });
    });
    
    req.on('error', reject);
    if (body) req.write(JSON.stringify(body));
    req.end();
  });
}

async function createAndStartContainer(name, config) {
  const { image, hostname, environment, volumes, cap_add, network_mode, expose } = config;
  
  console.log(`[*] Creating container: ${name}`);
  
  // Prepare environment array
  const envVars = [];
  for (const [k, v] of Object.entries(environment || {})) {
    if (v) envVars.push(`${k}=${v}`);
  }
  
  // Prepare binds
  const binds = [];
  for (const v of volumes || []) {
    if (typeof v === 'string') {
      binds.push(v);
    } else if (Array.isArray(v)) {
      binds.push(`${v[0]}:${v[1]}`);
    }
  }
  
  // Prepare port bindings
  const portBindings = {};
  for (const p of expose || []) {
    portBindings[p] = [];
  }
  
  const hostConfig = {
    Binds: binds,
    CapAdd: cap_add || [],
    PortBindings: portBindings,
    NetworkMode: network_mode || 'metadatarr',
  };
  
  const body = {
    Image: image,
    Name: name,
    Hostname: hostname,
    Env: envVars,
    HostConfig: hostConfig,
    Tty: false,
    OpenStdin: false,
    StdinOnce: false,
    Labels: {
      'com.meta.datarr.service': name,
    },
  };
  
  const createRes = await dockerRequest('POST', '/containers/create', body);
  if (createRes.status !== 201 && createRes.status !== 204) {
    console.error(`[!] Failed to create container ${name}: ${createRes.status}`);
    console.error(`    ${JSON.stringify(createRes.body)}`);
    return null;
  }
  
  const containerId = createRes.body.Id;
  console.log(`[✓] Container created: ${name} (${containerId.slice(0, 12)})`);
  
  // Connect to network if needed
  if (network_mode !== 'metadatarr') {
    const connectRes = await dockerRequest('POST', `/networks/${NETWORK_ID}/connect`, {
      Container: containerId,
    });
    if (connectRes.status === 200 || connectRes.status === 204) {
      console.log(`[✓] Connected to network`);
    }
  }
  
  // Start container
  const startRes = await dockerRequest('POST', `/containers/${containerId}/start`, {});
  if (startRes.status === 204) {
    console.log(`[✓] Container started: ${name}`);
    return containerId;
  } else {
    console.error(`[!] Failed to start ${name}: ${startRes.status}`);
    return null;
  }
}

async function main() {
  console.log('Starting MetaDatarr stack...\n');
  
  // 1. Start Tailscale sidecar
  const tsContainerId = await createAndStartContainer('ts-metadatarr', {
    image: 'tailscale/tailscale:latest',
    hostname: 'metadatarr',
    environment: {
      TS_AUTHKEY: '',
      TS_STATE_DIR: '/var/lib/tailscale',
      TS_ACCEPT_DNS: 'true',
      TS_SERVE_CONFIG: '/var/lib/tailscale/serve.json',
    },
    volumes: [
      ['/codebase/MetaDatarr/tailscale-data', '/var/lib/tailscale'],
      ['/dev/net/tun', '/dev/net/tun'],
    ],
    cap_add: ['net_admin', 'sys_module'],
    expose: ['80', '443'],
  });
  
  if (!tsContainerId) {
    console.error('[!] Failed to start Tailscale container');
    return;
  }
  
  console.log(`\n[*] Waiting for Tailscale to initialize...`);
  await new Promise(r => setTimeout(r, 3000));
  
  // 2. Start MetaDatarr backend
  const metaContainerId = await createAndStartContainer('metadatarr', {
    image: 'metadatarr:latest',
    environment: {
      DATABASE_URL: 'sqlite+aiosqlite:////data/db/metadatarr.db',
      IMAGE_CACHE_DIR: '/data/image_cache',
      INITIAL_API_KEY: 'metadatarr-test-key-12345',
      LOG_LEVEL: 'info',
    },
    volumes: [['metadatarr_data', '/data']],
    network_mode: `container:${tsContainerId}`,
  });
  
  if (!metaContainerId) {
    console.error('[!] Failed to start MetaDatarr container');
    return;
  }
  
  console.log('\n[✓] Stack started successfully!');
  console.log(`    Tailscale: ${tsContainerId.slice(0, 12)}`);
  console.log(`    MetaDatarr: ${metaContainerId.slice(0, 12)}`);
}

main().catch(err => {
  console.error('[!] Fatal error:', err);
  process.exit(1);
});
