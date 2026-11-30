# Versioning and releases

MetaDatarr follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
(SemVer) and keeps a [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
history in [CHANGELOG.md](../CHANGELOG.md).

## Authoritative version source

The `version` field in the root [package.json](../package.json) is the single
authoritative version. Every other version reference must match it:

- `code/frontend/package.json`
- `code/frontend/package-lock.json` (top-level `version` and `packages[""].version`)
- `CHANGELOG.md` release headings
- Release tags

Do not add a separate `VERSION` file. If one ever appears, it must repeat the
root `package.json` value exactly.

## Format

Versions use `MAJOR.MINOR.PATCH` and carry no leading `v` in metadata. Release
tags use the form `vX.Y.Z`, for example `v1.2.3`.

The project is now at `1.0.0`, so the stable rules below apply.

## Bump rules

- **MAJOR** — breaking API or schema changes.
- **MINOR** — new endpoints, providers, or user-facing features that remain
  backward compatible.
- **PATCH** — backward-compatible fixes.

### Pre-1.0 rules

While a project is on `0.y.z`, MINOR releases may include breaking changes and
PATCH releases are reserved for fixes. MetaDatarr used that convention up to
`0.1.0` and has now moved to `1.0.0`. From `1.0.0` onward, the stable rules
above apply.

## Bump procedure

1. Update the `version` field in root `package.json`.
2. Update `code/frontend/package.json` and the frontend `package-lock.json` to
   the same value.
3. Move the `Unreleased` changelog entries into a new dated version section and
   add fresh empty `Unreleased` subsections.
4. Run `npm run test:versioning`.
5. Commit the change.
6. Only when releasing, create and push the annotated tag `vX.Y.Z`.

Do not create, move, or delete a tag as part of a normal change. A tag is a
release action.

## Docker image tags

A push of a tag matching `v*` publishes the exact ref tag plus `latest`, as
configured in `.github/workflows/docker-publish.yml`. There are no floating
major or minor aliases such as `v1` or `v1.2`, and no `type=semver` rules.

The historical `v1.0` tag is the legacy one-component spelling of `1.0.0`. It
maps to `1.0.0`, stays published unchanged, and must not be created, moved, or
deleted.

Pin a `vX.Y.Z` image tag for reproducible deployments. `latest` tracks the
newest release.

## Changelog

The changelog is Keep a Changelog. New entries land under `## [Unreleased]`
until a release moves them into a dated `## [X.Y.Z]` section. Keep the
link-reference definitions at the bottom current.

## Runtime version reporting

The backend health payload and the FastAPI app do not report a version today.
Root `package.json` remains the only source. Any future runtime reporting must
read and expose that same value rather than introduce a second source.

## Enforcement

`npm run test:versioning` checks that the root, frontend, and lockfile versions
agree, that the changelog has `Unreleased` and current-version headings, and
that the Docker publish policy still uses exact ref tags plus `latest`. The root
`npm test` chain runs it.
