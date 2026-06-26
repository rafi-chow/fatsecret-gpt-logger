# FatSecret GPT Food Logger

![CI](https://github.com/rafi-chow/fatsecret-gpt-logger/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.13-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)
![License](https://img.shields.io/badge/license-MIT-green)

A lightweight FastAPI service that lets a Custom GPT estimate meals from photos or text and log them to a FatSecret food diary through a secure GPT Action.

This project is intentionally small: it focuses on a clean API boundary, OAuth 1.0 request signing, deterministic serving selection, and deployability on a free hosting tier.

## What it does

1. A user uploads a food photo or describes a meal in a Custom GPT.
2. The GPT estimates foods, portions, grams, and confidence.
3. The GPT Action calls this backend with a structured meal payload.
4. The backend searches FatSecret, selects likely food/serving IDs, and either previews or logs the meal.
5. The user gets a concise summary of what was logged and where uncertainty remains.

## Why this is useful

Food logging usually breaks down at the same point: manually searching and choosing serving sizes. This service gives the language model the fuzzy front end while keeping the actual diary write behind a narrow, auditable backend.

## Features

- Custom GPT Action schema with API-key authentication
- FatSecret OAuth 1.0 request signing
- Preview endpoint for non-destructive food matching
- Log endpoint for creating FatSecret food diary entries
- Optional custom-food logging when exact macros are provided
- Serving-size selection that prefers grams when available
- Render free-tier deployment configuration
- Unit tests for serving-matching edge cases
- CI workflow for pull requests and main-branch pushes

## Architecture

```text
Food photo / text
      |
      v
Custom GPT
      |
      | HTTPS + X-Action-Key
      v
FastAPI backend
      |
      | OAuth 1.0 signed requests
      v
FatSecret Platform API
```

For more detail, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## API

| Endpoint | Method | Purpose | Writes to FatSecret |
| --- | --- | --- | --- |
| `/health` | `GET` | Render health check | No |
| `/preview-meal` | `POST` | Match foods and servings without logging | No |
| `/log-meal` | `POST` | Match foods, or create custom foods, and create diary entries | Yes |

Both meal endpoints require:

```http
X-Action-Key: <ACTION_API_KEY>
```

Example preview request:

```bash
curl -X POST http://127.0.0.1:8000/preview-meal \
  -H "Content-Type: application/json" \
  -H "X-Action-Key: YOUR_ACTION_API_KEY" \
  -d '{
    "meal": "lunch",
    "eaten_on": "2026-06-25",
    "confidence": 78,
    "items": [
      {
        "name": "grilled chicken breast",
        "grams": 150,
        "portion": "one palm-sized piece"
      },
      {
        "name": "white rice",
        "grams": 180,
        "portion": "about 1 cup"
      }
    ]
  }'
```

## Local setup

### 1. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 2. Add FatSecret developer credentials

Create a FatSecret Platform app and add these values to `.env`:

```bash
FATSECRET_CONSUMER_KEY=...
FATSECRET_CONSUMER_SECRET=...
ACTION_API_KEY=make_this_long_and_random
```

### 3. Link your FatSecret account

Diary-writing uses FatSecret delegated OAuth 1.0 access. Generate an access token and secret:

```bash
python scripts/fatsecret_oauth1_cli.py
```

Open the authorization URL, approve the app, paste the verifier PIN into the terminal, then copy the printed values into `.env`:

```bash
FATSECRET_ACCESS_TOKEN=...
FATSECRET_ACCESS_SECRET=...
```

### 4. Run the service

```bash
uvicorn app.main:app --reload --port 8000
```

Open the generated API docs at:

```text
http://127.0.0.1:8000/docs
```

## Testing

```bash
python -m unittest discover -s tests -v
```

The tests currently focus on serving-selection behavior, especially gram scaling and avoiding unsafe substring matches in portion hints.

## Deployment

This repository includes [render.yaml](render.yaml) for Render’s free tier.

1. Push this repository to GitHub.
2. In Render, create a Blueprint from the repository.
3. Add the secret environment variables from `.env` when prompted.
4. Wait for the service to deploy.
5. Update [openapi-gpt-action.yaml](openapi-gpt-action.yaml) with the deployed backend URL.

Render free services may sleep after inactivity, so the first request after a pause can take roughly a minute.

## Custom GPT setup

In ChatGPT:

1. Explore GPTs → Create.
2. Paste [gpt-instructions.txt](gpt-instructions.txt) into the GPT instructions.
3. Enable image capability.
4. Actions → Create new action.
5. Import or paste [openapi-gpt-action.yaml](openapi-gpt-action.yaml).
6. Configure authentication as an API key.
7. Use header name `X-Action-Key`.
8. Use the same value as `ACTION_API_KEY`.
9. Test with a prompt such as: `Log this as lunch`, then upload a food photo.

## Security and privacy notes

- Do not commit `.env` or any FatSecret tokens.
- Rotate credentials if they are pasted into chat, logs, screenshots, or commits.
- This backend is single-user by default because it uses one FatSecret access token from environment variables.
- Do not make the GPT public unless the backend is redesigned for per-user authorization.
- The API key protects the backend from casual misuse, but it is not a full multi-tenant auth system.
- Custom-food creation may require FatSecret Premier API access and can clutter the FatSecret account if overused.

See [SECURITY.md](SECURITY.md) for responsible handling guidance and [docs/PRIVACY_POLICY.md](docs/PRIVACY_POLICY.md) for a privacy-policy template.

## Limitations

- Photo-based nutrition estimates are approximate.
- Hidden oil, sauces, toppings, and drinks can materially change calories.
- FatSecret search results can vary by region and database coverage.
- Brand and restaurant foods may not scale cleanly by grams.
- Custom-food logging requires calories, fat, carbohydrate, and protein for each item.
- This is designed as a personal logging assistant, not a medical or dietary decision system.

## Repository layout

```text
.
├── app/
│   ├── main.py              # FastAPI routes and request/response models
│   └── fatsecret_client.py  # FatSecret OAuth client and serving selection
├── docs/
│   ├── ARCHITECTURE.md      # System design notes
│   └── PRIVACY_POLICY.md    # Privacy-policy template for GPT configuration
├── scripts/
│   └── fatsecret_oauth1_cli.py
├── tests/
│   └── test_fatsecret_client.py
├── openapi-gpt-action.yaml  # Custom GPT Action schema
├── render.yaml              # Render deployment blueprint
└── requirements.txt
```

## License

MIT. See [LICENSE](LICENSE).
