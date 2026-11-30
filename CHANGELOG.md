# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

### Changed

### Fixed

## [1.0.0]

First tagged release. The existing `v1.0` image tag and git tag correspond to
version `1.0.0`.

### Added

- FastAPI backend with a SQLite metadata cache.
- TMDB, TVDB, and OMDb provider adapters behind a shared provider seam.
- Metadata search, detail, and image proxy endpoints.
- Manual match management: list matches, search candidates, create and delete matches.
- API-key authentication and per-key rate limiting.
- Request logging and usage statistics.
- React, Vite, and Tailwind frontend for sources, matches, settings, and API keys.
- Multiarch (`linux/amd64`, `linux/arm64`) Docker image published to GHCR.
- Security hardening, CI workflows, dependency scanning, and project documentation.

### Changed

- Standardized version metadata on SemVer with root `package.json` as the single source.

### Fixed

- Documented the legacy one-component `v1.0` tag as the `1.0.0` release.

[Unreleased]: https://github.com/michaelpeele/metadatarr/compare/v1.0...HEAD
[1.0.0]: https://github.com/michaelpeele/metadatarr/releases/tag/v1.0
