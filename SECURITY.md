# Security Policy

## Supported use

This project is intended for personal food logging with a single FatSecret account. It is not currently designed as a public, multi-user service.

## Secrets

Never commit or share:

- `FATSECRET_CONSUMER_KEY`
- `FATSECRET_CONSUMER_SECRET`
- `FATSECRET_ACCESS_TOKEN`
- `FATSECRET_ACCESS_SECRET`
- `ACTION_API_KEY`

Store these values in `.env` locally and in your deployment provider’s secret environment variable store in production.

If a secret is exposed in chat, screenshots, logs, commits, or issue text, rotate it immediately.

## Public sharing warning

The default deployment uses one FatSecret access token. If you share a GPT that uses this backend, other users may be able to log meals into the configured FatSecret account.

Before making this public, add per-user authentication and per-user FatSecret OAuth token storage.

## Reporting a vulnerability

If you find a vulnerability, please open a private report with the repository owner instead of filing a public issue containing exploit details or credentials.

Include:

- a concise description;
- steps to reproduce;
- expected impact;
- whether any credentials may have been exposed.
