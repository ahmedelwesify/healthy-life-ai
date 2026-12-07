# Wiring this into Healthy Life

This service is deliberately standalone. Nothing here assumes the ASP.NET backend has
any particular endpoint, and no code in this repo calls the backend.

## Two ways to connect, when the team is ready

**1. Proxy from the backend (recommended).** The ASP.NET API gets three proxy endpoints
(`/api/food/analyze`, `/api/water/target`, `/api/chat`) that forward to this service and
keep the API key server-side. The mobile app keeps talking only to the backend, so the
AI service is never exposed to the internet and can stay on a private network.

**2. Direct from the app.** Faster to wire for a demo: point the app at this service's
URL. Then CORS (`HLAI_CORS_ORIGINS`) and auth have to be handled here, and the service
must sit behind HTTPS. Not for production.

## Contract notes for the frontend

- `/food/predict` and `/water/predict` keep the old field names, so the existing
  screens keep working unchanged. New fields are additive.
- The food response has a `status` field. Branch on it: `unsure`, `ambiguous` and
  `not_food` mean "show the top-3 picker" rather than "show this result".
- Every nutrition number comes with `provenance`, and every water number with
  `references`. Show the source under the number; it is the honest presentation and it
  looks good in a demo.
- `portion.method` tells the UI what to say: "you weighed this" vs "estimated from the
  plate" vs "typical portion".
- The chat endpoint takes an optional `profile`; without it, water questions fall back
  to general reference values instead of a personal number.

## Deployment shape that fits a graduation project

- One container for this service (`Dockerfile`, `docker-compose.yml`).
- 1 vCPU / 2 GB is enough: CLIP ViT-B/32 runs on CPU at roughly 200 ms per image after
  the first load. The first request downloads ~600 MB of weights, so bake them into the
  image or mount a cache volume (`docker-compose.yml` already does the latter).
- SQLite for the log is fine for a demo. Swap `app/tracking/store.py` for Postgres if the
  team wants multi-user data; the interface is small on purpose.
- No API key is required. If the team wants freer chatbot answers, set `HLAI_LLM_*` to
  any OpenAI-compatible endpoint.
