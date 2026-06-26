# Architecture

This service is a thin backend between a Custom GPT and the FatSecret Platform API. The GPT handles image interpretation and portion estimation; the backend handles authentication, deterministic matching, and diary writes.

## Goals

- Keep the GPT Action payload small and easy to inspect.
- Avoid exposing FatSecret credentials to the GPT instructions or browser.
- Provide a preview mode before writing to the diary.
- Make serving selection predictable enough to test.
- Deploy on a free tier without extra infrastructure.

## Non-goals

- Multi-user OAuth account linking.
- Long-term meal history storage.
- Nutrition advice or medical recommendations.
- Replacing FatSecret as the source of record.

## Request flow

```text
1. User uploads photo or describes food
2. Custom GPT estimates structured meal items
3. GPT Action sends JSON to /preview-meal or /log-meal
4. FastAPI validates X-Action-Key
5. Backend searches FatSecret foods
6. Backend chooses a serving and number_of_units
7. /preview-meal returns matches only
8. /log-meal writes food entries to FatSecret
```

## Trust boundaries

| Boundary | What crosses it | Control |
| --- | --- | --- |
| User → GPT | Food photo or description | User consent in ChatGPT |
| GPT → Backend | Structured meal JSON | `X-Action-Key` |
| Backend → FatSecret | OAuth 1.0 signed API calls | FatSecret credentials in environment variables |
| Render → Logs | Operational request metadata/errors | Keep payloads minimal; do not log secrets |

## Serving selection

Serving selection lives in `choose_serving` inside `app/fatsecret_client.py`.

The current strategy is intentionally simple:

1. Prefer generic foods unless the request suggests a brand or restaurant.
2. If grams are supplied for a generic food, scale from FatSecret metric servings.
3. If a portion hint matches a serving by whole normalized words, prefer it.
4. Fall back to FatSecret’s default serving, then the first returned serving.

This behavior is covered by unit tests for gram scaling and portion-word matching.

## Custom-food mode

The request model also supports `log_mode: "custom_food"`. In this mode, the backend creates one FatSecret profile food per logged item, then logs that newly created food as one serving.

This avoids trying to bend an existing database food to fit a photo estimate, but it has important tradeoffs:

- FatSecret food creation is a Premier/profile API capability.
- Each item must include estimated calories, fat, carbohydrate, and protein.
- Overuse can clutter the FatSecret account with one-off custom foods.
- Macro estimates from photos are inherently approximate.

For normal recognizable foods, `log_mode: "database"` remains the safer default.

## Single-user design

The deployed version is configured with one FatSecret access token and secret. That makes it appropriate for a personal GPT, but not for a public GPT used by many people.

To support public usage, the architecture should change to:

- authenticate each user separately;
- perform FatSecret OAuth linking per user;
- store encrypted per-user tokens;
- add rate limiting and abuse monitoring;
- provide account deletion and data export paths.

## Operational notes

- `/health` is used by Render health checks.
- The service does not store meal records in its own database.
- FatSecret remains the source of truth for logged food entries.
- Free Render instances can sleep, which may make the first request slow.
