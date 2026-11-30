#!/usr/bin/env node
/**
 * Start MetaDatarr stack using Docker Engine API directly.
 * Creates network, starts Tailscale sidecar, then starts MetaDatarr.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');

const SOCK = '/var/run/docker.sock';
const ENV_FILE = '/codebase/MetaDatarr/code/.env';

// Parse .env file
function parseEnv(envFile) {
  const env = {};
  if (fs.existsSync(envFile)) {
    const lines = fs.readFileSync(envFile, 'utf8').split('\n');
    for (const line of lines) {
      const match = line.match(/^([^=]+)=(.*)$/);
      if (match) {
        env[match[1].trim()] = match[2].trim();
      }
    }
  }
  return env;
}

const env = parseEnv(ENV_FILE);

function dockerRequest(method, path, body = null) {
  return new Promise((resolve, reject) => {
    const options = {
      method,
      socketPath: SOCK,
      path: `/v1.43${path}`, // Use API version 1.43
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
          resolve({ status: res.statusCode, body: json, headers: res.headers });
        } catch (e) {
          resolve({ status: res.statusCode, body: data, headers: res.headers });
        }
      });
    });
    
    req.on('error', reject);
    if (body) req.write(JSON.stringify(body));
    req.end();
  });
}

async function createNetwork(name) {
  console.log(`[*] Creating network: ${name}`);
  try {
    const res = await dockerRequest('POST', '/networks/create', {
      Name: name,
      Driver: 'bridge',
      CheckDuplicate: true,
    });
    if (res.status === 201) {
      console.log(`[✓] Network ${name} created: ${res.body.Id}`);
      return res.body.Id;
    } else if (res.status === 409) {
      console.log(`[✓] Network ${name} already exists`);
      // Get existing network
      const networks = await dockerRequest('GET', '/networks');
      for (const net of networks.body) {
        if (net.Name === name) {
          console.log(`[✓] Network ID: ${net.Id}`);
          return net.Id;
        }
      }
    }
    console.log(`[!] Unexpected status: ${res.status}`);
    return null;
  } catch (err) {
    console.error(`[!] Error creating network: ${err.message}`);
    return null;
  }
}

async function createContainer(networkId, name, config) {
  const { image, hostname, environment, volumes, cap_add, ports, healthcheck } = config;
  
  console.log(`[*] Creating container: ${name}`);
  
  const envVars = [];
  for (const [k, v] of Object.entries(environment)) {
    envVars.push(`${k}=${v}`);
  }
  
  const hostConfig = {
    Binds: volumes.map(v => typeof v === 'string' ? v : `${v[0]}:${v[1]}`),
    CapAdd: cap_add || [],
    PortBindings: {},
  };
  
  // Map ports
  if (ports) {
    for (const p of ports) {
      const [hostPort, containerPort] = p.split(':');
      hostConfig.PortBindings[`${containerPort}/tcp`] = [{ HostPort: hostPort }];
    }
  }
  
  const body = {
    Image: image,
    Name: name,
    Hostname: hostname,
    Env: envVars,
    HostConfig: hostConfig,
    Healthcheck: healthcheck,
    Tty: false,
    OpenStdin: false,
    StdinOnce: false,
    Labels: {
      'com.meta.datarr.service': name,
    },
  };
  
  const res = await dockerRequest('POST', '/containers/create', body);
  if (res.status === 201 || res.status === 204) {
    const containerId = res.body.Id;
    console.log(`[✓] Container created: ${name} (${containerId.slice(0, 12)})`);
    
    // Start the container
    const startRes = await dockerRequest('POST', `/containers/${containerId}/start`, {});
    if (startRes.status === 204) {
      console.log(`[✓] Container started: ${name}`);
      return containerId;
    } else {
      console.error(`[!] Failed to start container ${name}: ${startRes.status}`);
      return null;
    }
  } else {
    console.error(`[!] Failed to create container ${name}: ${res.status} - Docker rejected the container configuration`);
    return null;
  }
}

async function connectToNetwork(containerId, networkId) {
  const res = await dockerRequest('POST', `/networks/${networkId}/connect`, {
    Container: containerId,
  });
  if (res.status === 200 || res.status === 204) {
    console.log(`[✓] Connected to network: ${networkId}`);
    return true;
  } else {
    console.error(`[!] Failed to connect to network: ${res.status}`);
    return false;
  }
}

async function main() {
  console.log('Starting MetaDatarr stack...\n');
  
  // 1. Create network
  const networkId = await createNetwork('metadatarr');
  if (!networkId) {
    console.error('[!] Could not create network');
    process.exit(1);
  }
  
  // 2. Start Tailscale sidecar
  const tsContainerId = await createContainer(networkId, 'ts-metadatarr', {
    image: 'tailscale/tailscale:latest',
    hostname: 'metadatarr',
    environment: {
      TS_AUTHKEY: env.TS_AUTHKEY || '',
      TS_STATE_DIR: '/var/lib/tailscale',
      TS_ACCEPT_DNS: 'true',
      TS_SERVE_CONFIG: '/var/lib/tailscale/serve.json',
    },
    volumes: [
      ['/codebase/MetaDatarr/tailscale-data', '/var/lib/tailscale'],
      ['/dev/net/tun', '/dev/net/tun'],
    ],
    cap_add: ['net_admin', 'sys_module'],
    healthcheck: {
      Test: ['CMD', 'curl', '-f', 'http://127.0.0.1:8080/machine-key'],
      Interval: 30000000000, // 30s in nanoseconds
      Timeout: 10000000000,
      Retries: 3,
      StartPeriod: 5000000000,
    },
  });
  
  if (!tsContainerId) {
    console.error('[!] Could not start Tailscale container');
    process.exit(1);
  }
  
  console.log(`[*] Waiting for Tailscale to connect...`);
  
  // Wait for Tailscale to connect (simple wait, could poll health)
  await new Promise(r => setTimeout(r, 5000));
  
  // 3. Start MetaDatarr backend
  const metaContainerId = await createContainer(networkId, 'metadatarr', {
    image: 'metadatarr:latest',
    environment: {
      DATABASE_URL: 'sqlite+aiosqlite:////data/db/metadatarr.db',
      IMAGE_CACHE_DIR: '/data/image_cache',
      INITIAL_API_KEY: env.METADATARR_INITIAL_API_KEY || '',
      LOG_LEVEL: 'info',
      RATE_LIMIT_PER_KEY_ENABLED: env.RATE_LIMIT_PER_KEY_ENABLED ?? 'true',
      RATE_LIMIT_PER_KEY_MAX_REQUESTS: env.RATE_LIMIT_PER_KEY_MAX_REQUESTS ?? '300',
      RATE_LIMIT_PER_KEY_WINDOW_SECONDS: env.RATE_LIMIT_PER_KEY_WINDOW_SECONDS ?? '60',
    },
    volumes: [['metadatarr_data', '/data']],
    healthcheck: {
      Test: ['CMD', 'curl', '-f', 'http://127.0.0.1:5252/health'],
      Interval: 30000000000,
      Timeout: 10000000000,
      Retries: 3,
      StartPeriod: 10000000000,
    },
  });
  
  if (!metaContainerId) {
    console.error('[!] Could not start MetaDatarr container');
    process.exit(1);
  }
  
  console.log('\n[✓] Stack started successfully!');
  console.log(`    Tailscale: ${tsContainerId.slice(0, 12)}`);
  console.log(`    MetaDatarr: ${metaContainerId.slice(0, 12)}`);
  console.log('\nTo get your Tailscale URL, run:');
  console.log('  docker exec ts-metadatarr tailscale status');
}

main().catch(err => {
  console.error('[!] Fatal error:', err);
  process.exit(1);
});
