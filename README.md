# MetaDatarr

[![Docker Publish](https://github.com/michaelpeele/metadatarr/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/michaelpeele/metadatarr/actions/workflows/docker-publish.yml)

MetaDatarr is a centralized metadata cache service for the *arr ecosystem. It
caches and serves TMDB poster images, title/year data, and manual match
management behind a single authenticated API, with a web UI for registering
source folders and curating matches.

## Quickstart

See [code/README.md](code/README.md) for setup, configuration, and Docker
instructions.

## Docker image

Multiarch image (`linux/amd64`, `linux/arm64`) published to GHCR:

```
docker pull ghcr.io/michaelpeele/metadatarr:v1.0
```

Package: [ghcr.io/michaelpeele/metadatarr](https://github.com/michaelpeele/metadatarr/pkgs/container/metadatarr)

## Dependency audit

Run the dependency audit gate from the repository root:

```
npm audit --prefix code/frontend --audit-level=high
pip-audit -r code/backend/requirements.txt
pip-audit -r code/backend/requirements-dev.txt
npm run test:dependency-audit
```

`npm run test:dependency-audit` runs all three scanners and is part of `npm test`.
High or critical advisories block unless reviewed as dev-only and excluded from the
shipped image. Low and medium advisories are non-blocking unless reachable in the
shipped image. Missing tools, offline scanners, or unreadable results fail the gate.

Accepted dev-only exceptions: `GHSA-68fv-2mgg-jv7q` (source-map-js),
`GHSA-587h-7wmj-h5pm` (vite), `GHSA-5gmw-xhrv-c9v3` and
`GHSA-85c8-ppgw-ccpr` (tinypool), `GHSA-5xrq-8626-4rwp` (vitest). Reviewed
low/medium non-blocking advisories: `GHSA-67mh-4wv8-2f99`,
`GHSA-rj75-hqrm-r3gf`, `GHSA-4w7w-66w2-5vf9`, `GHSA-v6wh-96g9-6wx3`,
`GHSA-698v-4r3x-3vcv`, `GHSA-r825-w8mm-5pxw`, `GHSA-9jrq-w75r-8gcw`,
`GHSA-rq7h-c2jc-7f22`, `GHSA-fx2h-pf6j-xcff`. See [SECURITY.md](SECURITY.md).

## Security

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).