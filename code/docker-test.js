const http = require('http');

const SOCKET_PATH = '/var/run/docker.sock';
const API_VERSION = 'v1.45';

function api(method, path, body = null) {
  return new Promise((resolve, reject) => {
    const data = body ? JSON.stringify(body) : null;
    const req = http.request({
      socketPath: SOCKET_PATH,
      path: '/' + API_VERSION + path,
      method,
      headers: data ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(data) } : {}
    }, (res) => {
      let resBody = '';
      res.on('data', chunk => resBody += chunk);
      res.on('end', () => {
        try { resolve({ status: res.statusCode, data: resBody ? JSON.parse(resBody) : null }); }
        catch (e) { resolve({ status: res.statusCode, data: resBody }); }
      });
    });
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}

async function buildImage() {
  console.log('Building MetaDatarr image...');
  const res = await api('POST', '/build?dockerfile=Dockerfile&tag=metadatarr:latest', {
    path: '/codebase/MetaDatarr/code',
    dockerfile: 'Dockerfile'
  });
  console.log('Build response status:', res.status);
  if (res.status !== 200) {
    console.log('Build failed:', res.data);
    return false;
  }
  console.log('Image built successfully');
  return true;
}

async function createContainer() {
  console.log('\nCreating MetaDatarr container...');
  const res = await api('POST', '/containers/create?name=metadatarr-test', {
    Image: 'metadatarr:latest',
    HostConfig: {
      Binds: [
        '/codebase/MetaDatarr/code:/codebase/MetaDatarr/code',
        '/self-config:/self-config'
      ]
    },
    Env: [
      'DATABASE_URL=sqlite+aiosqlite:////data/db/metadatarr.db',
      'IMAGE_CACHE_DIR=/data/image_cache',
      'INITIAL_API_KEY=test-key-12345',
      'LOG_LEVEL=debug'
    ],
    ExposedPorts: { '5252/tcp': {}, '5253/tcp': {} },
    PortBindings: {
      '5252/tcp': [{ 'HostPort': '5252' }],
      '5253/tcp': [{ 'HostPort': '5253' }]
    },
    HostConfig: {
      Binds: [
        '/codebase/MetaDatarr/code/data:/data',
        '/codebase/MetaDatarr/code/tailscale-data:/var/lib/tailscale:ro'
      ],
      NetworkMode: 'host'
    }
  });
  console.log('Create response status:', res.status);
  if (res.status !== 201) {
    console.log('Container creation failed:', res.data);
    return false;
  }
  console.log('Container created:', res.data.Id?.substring(0, 12));
  return res.data.Id;
}

async function startContainer(containerId) {
  console.log('\nStarting container...');
  const res = await api('POST', `/containers/${containerId}/start`);
  console.log('Start response status:', res.status);
  return res.status === 204;
}

async function getLogs(containerId) {
  console.log('\nGetting container logs...');
  const res = await api('GET', `/containers/${containerId}/logs?stdout=1&stderr=1&tail=50`);
  console.log('Logs response status:', res.status);
  if (res.status === 200 && res.data) {
    // Docker logs are multiplexed, need to parse
    console.log('Container logs (last 50 lines):');
    console.log(res.data.substring(0, 2000));
  }
  return res;
}

async function checkHealth() {
  console.log('\nChecking health endpoint...');
  try {
    const res = await api('GET', '/containers/json?filters={"status":["running"]}&limit=10');
    if (res.status === 200 && res.data) {
      const container = res.data.find(c => c.Names.some(n => n.includes('metadatarr')));
      if (container) {
        console.log('Container running:', container.Names[0]);
        // Try to access health endpoint via host
        const healthRes = await new Promise((resolve) => {
          http.get('http://127.0.0.1:5252/health', (res) => {
            let data = '';
            res.on('data', chunk => data += chunk);
            res.on('end', () => resolve({ status: res.statusCode, data }));
          }).on('error', (e) => resolve({ status: 0, error: e.message }));
        });
        console.log('Health check:', healthRes);
      } else {
        console.log('MetaDatarr container not found');
      }
    }
  } catch (e) {
    console.log('Health check error:', e.message);
  }
}

async function main() {
  try {
    // Check if image exists
    const images = await api('GET', '/images/json?limit=1');
    const hasImage = images.data?.some(img => img.RepoTags?.includes('metadatarr:latest'));
    
    if (!hasImage) {
      const built = await buildImage();
      if (!built) return;
    } else {
      console.log('Image already exists, skipping build');
    }

    // Check if container exists
    const containers = await api('GET', '/containers/json?all=1');
    const existing = containers.data?.find(c => c.Names.some(n => n.includes('metadatarr-test')));
    
    if (existing) {
      console.log('\nRemoving existing container...');
      await api('POST', `/containers/${existing.Id}/stop?t=5`);
      await api('DELETE', `/containers/${existing.Id}?v=1&force=1`);
    }

    const containerId = await createContainer();
    if (!containerId) return;

    const started = await startContainer(containerId);
    if (!started) return;

    // Wait for startup
    console.log('\nWaiting 10 seconds for startup...');
    await new Promise(r => setTimeout(r, 10000));

    await checkHealth();
    await getLogs(containerId);

  } catch (e) {
    console.error('Error:', e);
  }
}

main();