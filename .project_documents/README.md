# MetaDatarr

> Local metadata cache and library manager — a self-hosted SkyHook replacement for locally-developed *arr apps.

## Status

**Phase:** Alpha — backend and frontend implemented; contract cleanup and verification in progress.

## Documentation

| Document | Description |
|----------|-------------|
| [DESIGN.md](DESIGN.md) | Architecture, API design, schema, frontend pages, security model |
| [TECHNICAL.md](TECHNICAL.md) | Stack details, configuration reference |
| [ROADMAP.md](ROADMAP.md) | Phased implementation plan + future extensibility |
| [PROGRESS.md](PROGRESS.md) | Session-by-session implementation progress |
| [PENDING_TESTS.md](PENDING_TESTS.md) | Test plan and known gaps |
| [CHECKPOINT.md](CHECKPOINT.md) | Latest session context for continuation |
| [plan.md](../plan.md) | Self-management checklist and sprint index |
| [PROMPT-sandbox-first.md](PROMPT-sandbox-first.md) | Standing sandbox-first workflow |
| [PROMPT-develop-tests.md](PROMPT-develop-tests.md) | Standing test suite directive |

## Quick Summary

MetaDatarr proxies metadata requests from locally-developed apps (Curatarr, Splitarr) to
external providers (TMDB first), caching every response locally so identical requests never
hit the upstream API again.

It also provides a web UI for managing API keys, configuring providers, and matching
local folders to metadata entries via a poster grid view.
