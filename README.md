# techconfessionbot

Anonymous tech confession system with a FastAPI backend, Telegram bot, PostgreSQL schema, and React/Vite web app.

[Setup](./docs/setup.md) · [Architecture](./docs/architecture.md) · [API](./docs/api.md)

## Features

- **Anonymous Submissions**: Text, code snippets, and screenshots submitted via Telegram bot.
- **Admin Moderation**: Approve/reject workflow with instant notifications before posting to the channel.
- **Sequential Numbering**: Auto-numbered confession posts linked to the web app.
- **Nested Comments & Mentions**: Infinite threaded comments with `@uuid` mentions and instant bot alerts.
- **Tech Reactions**: React with 🚀 💻 🐛 🔥 😅 ⚡.
- **Stats & Broadcasts**: Developer activity stats, admin panel, and broadcast messaging.
