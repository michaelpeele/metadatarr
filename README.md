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

## Security

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).