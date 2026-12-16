import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

const dockerfile = read('../code/Dockerfile');
const entrypoint = read('../code/docker-entrypoint.sh');
const nginx = read('../code/nginx.conf');
const compose = read('../code/docker-compose.yml');
const readme = read('../code/README.md');
const dockerDoc = read('../code/DOCKER.md');
const config = read('../code/backend/app/core/config.py');
const images = read('../code/backend/app/api/v1/images.py');
const packageJson = JSON.parse(read('../package.json'));

const composeBlock = (name) => {
  const lines = compose.split('\n');
  const start = lines.findIndex((line) => line === `  ${name}:`);
  assert.notEqual(start, -1, `compose service ${name} missing`);
  const end = lines.findIndex(
    (line, index) => index > start && /^  [A-Za-z0-9_-]+:$/.test(line),
  );
  return lines.slice(start, end === -1 ? lines.length : end).join('\n');
};

const app = composeBlock('metadatarr');
const tailscale = composeBlock('tailscale');
const doctor = composeBlock('doctor');

// Dockerfile: deterministic non-root runtime, no bytecode, minimal writable paths.
assert.match(dockerfile, /^ARG METADATARR_UID=10001$/m, 'missing deterministic UID');
assert.match(dockerfile, /^ARG METADATARR_GID=10001$/m, 'missing deterministic GID');
assert.match(dockerfile, /groupadd[^\n]*\$\{METADATARR_GID\}/, 'missing deterministic group');
assert.match(
  dockerfile,
  /useradd[^\n]*\$\{METADATARR_UID\}[^\n]*\$\{METADATARR_GID\}[^\n]*nologin/,
  'missing deterministic user',
);
assert.ok(!/useradd[^\n]*nginx/.test(dockerfile), 'root-only nginx user fallback remains');
for (const copy of [
  'COPY --chown=${METADATARR_UID}:${METADATARR_GID} backend/app ./app',
  'COPY --chown=${METADATARR_UID}:${METADATARR_GID} --from=frontend-build /frontend/dist /var/www/html',
  'COPY --chown=${METADATARR_UID}:${METADATARR_GID} docker-entrypoint.sh /docker-entrypoint.sh',
]) {
  assert.ok(dockerfile.includes(copy), `missing chown copy: ${copy}`);
}
assert.match(dockerfile, /^ENV PYTHONDONTWRITEBYTECODE=1$/m, 'bytecode not disabled');
assert.match(dockerfile, /^ENV PYTHONUNBUFFERED=1$/m, 'unbuffered Python not set');
assert.ok(!dockerfile.includes('/var/log/metadatarr'), '/var/log/metadatarr remains');
assert.match(dockerfile, /^USER \$\{METADATARR_UID\}:\$\{METADATARR_GID\}$/m, 'non-root USER missing');
assert.ok(
  dockerfile.indexOf('USER ${METADATARR_UID}:${METADATARR_GID}') >
    dockerfile.indexOf('pip install'),
  'USER switch happens before install work',
);
assert.ok(
  dockerfile.indexOf('USER ${METADATARR_UID}:${METADATARR_GID}') >
    dockerfile.indexOf('chmod +x /docker-entrypoint.sh'),
  'USER switch happens before chmod work',
);
const mkdirStart = dockerfile.indexOf('mkdir -p');
const mkdirBlock = dockerfile.slice(mkdirStart, dockerfile.indexOf('chown -R', mkdirStart));
assert.ok(mkdirStart >= 0, 'no writable dirs created');
for (const dir of [
  '/data/db',
  '/data/image_cache',
  '/tmp',
  '/var/cache/nginx/client_temp',
  '/var/cache/nginx/proxy_temp',
  '/var/cache/nginx/fastcgi_temp',
  '/var/cache/nginx/uwsgi_temp',
  '/var/cache/nginx/scgi_temp',
]) {
  assert.ok(mkdirBlock.includes(dir), `missing writable dir ${dir}`);
}
assert.ok(!mkdirBlock.includes('/var/log'), 'image creates a log directory');
assert.match(
  dockerfile,
  /chown -R \$\{METADATARR_UID\}:\$\{METADATARR_GID\} \/data \/tmp \/var\/cache\/nginx/,
  'writable dirs not owned by runtime user',
);
assert.match(dockerfile, /^EXPOSE 5252 5253$/m, 'EXPOSE changed');
assert.match(dockerfile, /curl -f http:\/\/127\.0\.0\.1:5252\/health/, 'healthcheck changed');

// Entrypoint: rootless nginx, no runtime writes outside intended roots.
assert.ok(entrypoint.startsWith('#!/bin/sh\n'), 'entrypoint must use POSIX sh');
assert.match(entrypoint, /^set -eu$/m, 'entrypoint must use set -eu');
for (const dir of [
  '/data/db',
  '/data/image_cache',
  '/var/cache/nginx/client_temp',
  '/var/cache/nginx/proxy_temp',
  '/var/cache/nginx/fastcgi_temp',
  '/var/cache/nginx/uwsgi_temp',
  '/var/cache/nginx/scgi_temp',
]) {
  assert.ok(entrypoint.includes(dir), `entrypoint missing dir ${dir}`);
}
assert.match(entrypoint, /nginx -g 'daemon off;' &/, 'nginx not started rootless');
assert.match(entrypoint, /^cd \/app$/m, 'entrypoint does not enter /app');
assert.match(
  entrypoint,
  /^exec uvicorn app\.main:app --host 127\.0\.0\.1 --port 8000$/m,
  'uvicorn not execed',
);
assert.ok(!entrypoint.includes('chown'), 'entrypoint runs chown');
assert.ok(!/\/(var\/log|var\/run)/.test(entrypoint), 'entrypoint writes root-owned runtime path');
assert.ok(!/(touch|mkdir)[^\n]*\/app/.test(entrypoint), 'entrypoint writes /app');

// nginx: rootless temp/pid/log locations, unchanged listeners and proxy targets.
assert.ok(!/^\s*user\s/m.test(nginx), 'nginx still has a user directive');
assert.ok(!nginx.includes('/var/log/nginx'), 'nginx still logs to /var/log/nginx');
assert.ok(!nginx.includes('/var/run/nginx.pid'), 'nginx pid still under /var/run');
assert.match(nginx, /^pid \/tmp\/nginx\.pid;$/m, 'nginx pid not in tmpfs');
assert.match(nginx, /^error_log \/dev\/stderr warn;$/m, 'nginx error log not stderr');
assert.match(nginx, /^\s*access_log \/dev\/stdout main;$/m, 'nginx access log not stdout');
for (const path of [
  'client_body_temp_path /var/cache/nginx/client_temp;',
  'proxy_temp_path /var/cache/nginx/proxy_temp;',
  'fastcgi_temp_path /var/cache/nginx/fastcgi_temp;',
  'uwsgi_temp_path /var/cache/nginx/uwsgi_temp;',
  'scgi_temp_path /var/cache/nginx/scgi_temp;',
]) {
  assert.ok(nginx.includes(path), `nginx missing temp path: ${path}`);
}
assert.match(nginx, /^\s*listen 5252;$/m, 'API listener changed');
assert.match(nginx, /^\s*listen 5253;$/m, 'UI listener changed');
assert.ok(nginx.includes('proxy_pass http://127.0.0.1:8000'), 'backend proxy changed');
assert.ok(nginx.includes('proxy_pass http://127.0.0.1:5252/'), 'API proxy changed');

// UI auth is a real credential checked by the app, not a proxy trust marker.
assert.ok(
  !nginx.includes('X-Metadatarr-UI'),
  'nginx still carries a trust-marker header',
);
assert.match(
  nginx,
  /map \$http_x_forwarded_proto \$forwarded_proto/,
  'nginx drops the original request scheme',
);
assert.ok(
  nginx.includes('proxy_set_header X-Forwarded-Proto $forwarded_proto;'),
  'nginx overwrites X-Forwarded-Proto with the internal scheme',
);
for (const name of [
  'AUTH_DISABLED',
  'ADMIN_USERNAME',
  'ADMIN_PASSWORD_HASH',
  'SESSION_SECRET',
  'LOGIN_MAX_ATTEMPTS',
  'LOGIN_LOCKOUT_WINDOW_SECONDS',
]) {
  assert.ok(
    app.includes(`${name}=\${${name}:-`),
    `${name} is not forwarded to the container`,
  );
}

// Compose: read-only app container with only intended tmpfs; sidecars unchanged.
assert.match(app, /^    read_only: true$/m, 'metadatarr is not read-only');
assert.ok(
  app.includes('/tmp:size=64m,mode=1777,uid=10001,gid=10001'),
  'missing /tmp tmpfs',
);
assert.ok(
  app.includes('/var/cache/nginx:size=64m,mode=700,uid=10001,gid=10001'),
  'missing nginx cache tmpfs',
);
assert.ok(app.includes('metadatarr_data:/data'), 'named data volume changed');
assert.ok(app.includes('network_mode: "service:tailscale"'), 'network mode changed');
assert.ok(tailscale.includes('arr_network:'), 'tailscale missing arr_network attachment');
assert.ok(tailscale.includes('- metadatarr'), 'tailscale missing metadatarr network alias');
assert.match(compose, /^networks:\n  arr_network:\n    external: true$/m, 'arr_network must be external');
assert.ok(dockerDoc.includes('arr_network'), 'DOCKER.md missing arr_network note');
assert.ok(readme.includes('arr_network'), 'README missing arr_network note');
assert.equal(packageJson.scripts['test:docker-runtime'], 'node scripts/test-docker-runtime.js', 'runtime script not registered');
assert.ok(packageJson.scripts.test.includes('npm run test:docker-runtime'), 'root test chain missing docker runtime script');
assert.ok(app.includes('["CMD", "curl", "-f", "http://127.0.0.1:5252/health"]'), 'healthcheck changed');
assert.ok(app.includes('interval: 30s'), 'healthcheck interval changed');
assert.ok(app.includes('timeout: 10s'), 'healthcheck timeout changed');
assert.ok(app.includes('retries: 3'), 'healthcheck retries changed');
assert.ok(app.includes('start_period: 10s'), 'healthcheck start period changed');
assert.ok(!/^\s*ports:/m.test(app), 'app ports published');
assert.ok(tailscale.includes('/dev/net/tun:/dev/net/tun'), 'tailscale TUN mount changed');
assert.ok(/net_admin/i.test(tailscale), 'tailscale NET_ADMIN cap changed');
assert.ok(/sys_module/i.test(tailscale), 'tailscale SYS_MODULE cap changed');
assert.ok(tailscale.includes('TS_AUTHKEY'), 'tailscale auth env changed');
assert.ok(tailscale.includes('5443:443'), 'tailscale HTTPS port changed');
assert.ok(doctor.includes('/var/run/docker.sock:/var/run/docker.sock'), 'doctor socket mount changed');
assert.ok(doctor.includes('${CODEBASE_ROOT:-./}:/codebase:rw'), 'doctor codebase mount changed');

// Docs must describe the hardened runtime and upgrade migration.
for (const [name, doc] of [
  ['code/README.md', readme],
  ['code/DOCKER.md', dockerDoc],
]) {
  assert.ok(doc.includes('10001:10001'), `${name} missing runtime user`);
  assert.match(doc, /read[- ]only/i, `${name} missing read-only rootfs`);
  assert.ok(doc.includes('/data'), `${name} missing writable /data`);
  assert.ok(doc.includes('/tmp'), `${name} missing /tmp tmpfs`);
  assert.ok(doc.includes('/var/cache/nginx'), `${name} missing nginx tmpfs`);
  assert.match(doc, /stdout\/stderr/i, `${name} missing nginx log behavior`);
  assert.ok(
    doc.includes('chown -R 10001:10001 /data && chmod -R u+rwX /data'),
    `${name} missing volume migration`,
  );
  assert.ok(doc.includes('Tailscale'), `${name} missing Tailscale note`);
  assert.ok(doc.includes('doctor'), `${name} missing doctor note`);
  assert.match(doc, /no app ports published/i, `${name} missing no-ports note`);
}

// Backend writes stay under /data.
assert.ok(config.includes('sqlite+aiosqlite:////data'), 'database path outside /data');
assert.match(config, /IMAGE_CACHE_DIR[^\n]*\/data\/image_cache/, 'image cache path outside /data');
assert.ok(compose.includes('sqlite+aiosqlite:////data/db/metadatarr.db'), 'compose DB path outside /data');
assert.ok(compose.includes('IMAGE_CACHE_DIR=/data/image_cache'), 'compose cache path outside /data');
assert.ok(images.includes('FilePath(settings.IMAGE_CACHE_DIR)'), 'image writes not rooted in settings');
assert.ok(images.includes('cache_dir.mkdir(parents=True, exist_ok=True)'), 'image cache dir not created');

// Test registration.
assert.equal(
  packageJson.scripts['test:docker-hardening'],
  'node scripts/test-docker-hardening.js',
  'focused script not registered',
);
assert.ok(packageJson.scripts.test.includes('npm run test:docker-hardening'), 'root test chain missing focused script');
assert.ok(
  packageJson.scripts.test.indexOf('npm run test:docker-hardening') <
    packageJson.scripts.test.indexOf('npm run test:https'),
  'focused script should run before the HTTPS config check',
);

console.log('docker hardening contract ok');
