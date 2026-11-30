# Contributing

Keep changes focused, tested, and documented.

## Issues

Search existing issues before opening a new one.

For bugs, include:

- Version or commit.
- Affected component.
- Reproduction steps.
- Expected and actual behavior.
- Logs with secrets removed.

For feature requests, describe the use case and scope. Keep vulnerability details out of public issues. See [SECURITY.md](SECURITY.md).

## Pull requests

- Keep one concern per pull request.
- Link the related issue.
- Describe changes and test evidence.
- Keep commits focused.
- Update docs when behavior or configuration changes.
- Expect review feedback and address it.

## Local setup

Use [README.md Setup](README.md#setup) and [code/README.md](code/README.md) as the source of truth.

From the repository root:

```sh
cp code/.env.example code/.env
openssl rand -hex 32
```

Set `INITIAL_API_KEY` and the deprecated alias `METADATARR_INITIAL_API_KEY` to the same value. Also set `TS_AUTHKEY`, absolute `TS_DATA_DIR`, `WEB_PORT`, and explicit `CORS_ALLOWED_ORIGINS` in `code/.env`.

From `code/`, run:

```sh
docker compose up -d
```

Open `http://localhost:${WEB_PORT}` or the Tailscale hostname configured in `code/tailscale-serve.example.json`.

## Code style

- Match existing Markdown style.
- Use short sections.
- Fence commands.
- Use relative links.
- Prefer concise imperative wording.
- Keep secrets and internal hosts out of docs.

## Tests

From the repository root:

```sh
node scripts/test-plan-links.js
python3 -m pytest code/backend/tests -v
python3 -m pytest code/backend/tests/test_runtime_*.py -v
npm --prefix code/frontend test
npm test
```

Focused root scripts: `npm run test:plan-links`, `npm run test:backend-contract`, `npm run test:backend-runtime`, `npm run test:frontend-dom`, `npm run test:dependency-audit`, and `npm run test:ci-workflow`.

Full `npm test` is the final gate. Backend dev requirements live in [requirements-dev.txt](code/backend/requirements-dev.txt).

## Versioning and releases

Root `package.json` is the authoritative version source. Versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) and tags use the form
`vX.Y.Z`. Releases update [CHANGELOG.md](CHANGELOG.md) and run
`npm run test:versioning`. See [docs/VERSIONING.md](docs/VERSIONING.md) for the
full policy.

## Security reporting

Report vulnerabilities privately through the GitHub Security tab. See [SECURITY.md](SECURITY.md). Keep vulnerability details out of public issues.
