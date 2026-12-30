# Architecture

```
Telegram Bot (bot/)  <──>  FastAPI Backend (backend/)  <──>  PostgreSQL (database/)
                                   ^
                                   │
                           React/Vite WebApp (webapp/)
```

- `backend/` — FastAPI REST API, SQLAlchemy models, Pydantic schemas, Telegram notification sender.
- `bot/` — Telegram bot handlers (submission, moderation, stats, broadcasts).
- `database/` — PostgreSQL schema (`schema.sql`) and migrations (`migrations/`).
- `webapp/` — React + Vite dark-theme comment & reaction web interface (Cloudflare Pages ready via `wrangler.toml`).
