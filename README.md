# ChatGPT → FatSecret Fully Automated Logger

This starter gives you a tiny HTTPS backend for a Custom GPT Action.

Flow:

1. You take/upload a food photo in your custom GPT.
2. The GPT estimates items and portions.
3. The GPT calls this backend.
4. The backend matches items to FatSecret food/serving IDs.
5. The backend logs entries to your FatSecret diary.

## 1) Get FatSecret developer credentials

Create a FatSecret Platform developer app and get:

- Consumer Key
- Consumer Secret

Diary-writing uses FatSecret OAuth 1.0 delegated/profile access, so you also need an access token and access secret linked to your FatSecret account.

## 2) Local setup

```bash
cd fatsecret-gpt-logger-starter
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill these first in `.env`:

```bash
FATSECRET_CONSUMER_KEY=...
FATSECRET_CONSUMER_SECRET=...
ACTION_API_KEY=make_this_long_and_random
```

## 3) Link your FatSecret account

```bash
python scripts/fatsecret_oauth1_cli.py
```

Open the printed FatSecret authorization URL, approve, paste the verifier PIN back into Terminal, then copy the printed token/secret into `.env`:

```bash
FATSECRET_ACCESS_TOKEN=...
FATSECRET_ACCESS_SECRET=...
```

## 4) Run locally

```bash
uvicorn app.main:app --reload --port 8000
```

Test:

```bash
curl -X POST http://127.0.0.1:8000/preview-meal \
  -H "Content-Type: application/json" \
  -H "X-Action-Key: YOUR_ACTION_API_KEY" \
  -d '{
    "meal":"lunch",
    "eaten_on":"2026-06-25",
    "confidence":78,
    "items":[
      {"name":"grilled chicken breast","grams":150,"portion":"one palm-sized piece"},
      {"name":"white rice","grams":180,"portion":"about 1 cup"}
    ]
  }'
```

## 5) Deploy to Render's free tier

This repository includes `render.yaml`. Push it to GitHub, then create a
Render Blueprint from the repository. Render will prompt for the five secret
values from `.env`; never commit `.env`.

The free service sleeps after periods of inactivity, so its first request may
take around a minute. After deployment, update the server URL in
`openapi-gpt-action.yaml`.

## 6) Create the Custom GPT Action

In ChatGPT:

1. Explore GPTs → Create.
2. Add the text from `gpt-instructions.txt` to Instructions.
3. Enable image capability.
4. Actions → Create new action.
5. Import/paste `openapi-gpt-action.yaml`.
6. Replace `https://YOUR-DEPLOYED-BACKEND-DOMAIN` with your backend URL.
7. Authentication: API key.
8. Header name: `X-Action-Key`.
9. Value: your `ACTION_API_KEY`.
10. Test with a prompt like: `Log this as lunch` and upload a food photo.

## Notes

- Photo macro estimates are approximate. Hidden oil/sauce is the biggest source of error.
- FatSecret may choose a different database item than you expect. Use `/preview-meal` when testing.
- Brand foods often cannot be scaled by grams the same way generic foods can; this starter logs brand servings as one unit when FatSecret requires it.
