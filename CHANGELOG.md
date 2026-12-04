# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Release notes for every published build are also on https://apidly.com/changelog.

## [Unreleased]

- CI now runs Ruff and `mypy --strict` on every pull request; removed quoted forward references flagged by Ruff.

## [0.1.60] - 2026-12-04

- Clearer description of virtual-machine servers.

## [0.1.59] - 2026-12-04

- Product name in package descriptions and docs is now plain "Apidly"
- Documentation: contributing guide (bug reports, proposing changes, coding style, test policy), status note and CodeQL / OpenSSF Scorecard badges in the README.

## [0.1.58]

- Clearer wording in the type documentation.

## [0.1.56]

- text answers with invalid UTF-8 no longer raise (bad bytes are replaced), wording fixes in docstrings, refreshed OpenAPI snapshot.

## [0.1.55]

- `apidly.function`, deploy, remote and spawn, `verify_standard_webhook` and `verify_webhook_request`, Idempotency-Key on creating requests, public plans `min_vram` filter, refreshed OpenAPI snapshot.

## [0.1.53]

- Initial public release of the source in this repository (Apidly Python SDK), licensed under the Apache License 2.0.
- Continuous integration, issue and pull request templates, and weekly dependency updates.
