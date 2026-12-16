# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Release notes for every published build are also on https://apidly.com/changelog.

## [Unreleased]

- Neutral hosting tiers: `hosting` is now `enhanced` or `standard`. The previous values are still accepted as aliases, so existing scripts and templates keep working. Synced with the current Apidly API (OpenAPI snapshot refreshed).
- New `get_spend_status()`: the key's scope and limits, the member's limit, the organization's monthly budget and the wallet balance in one call. A part the key may not read is reported as unknown, never as unlimited.
- Webhook event type `api_key.limit_reached` added to the types.
- A refused launch because of a spending limit is now easy to recognise: `is_limit_error` and `limit_kind` (key, member, budget, spending or balance) on the error, and a message that says which limit was reached and where to raise it. Limit errors are never retried.
- `GET /me` types document the key's and member's own spending limit and use.
- Wording: host instead of machine in descriptions.
- OpenAPI snapshot refreshed (endpoint monthly cap description).

- CI now runs Ruff and `mypy --strict` on every pull request; removed quoted forward references flagged by Ruff.
- `get_spend_status()` reports the monthly budget as unknown (`known: false`) when the API leaves `budgetMicros` out; only an explicit null means no budget. OpenAPI snapshot refreshed (`review` on the 202 launch answer).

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
