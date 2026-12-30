# Setup

## Prerequisites

- Python 3.9+
- Node.js 16+
- PostgreSQL 12+ (or Docker)
- Telegram bot token and API credentials

## Docker Compose

```bash
cp backend/.env.example backend/.env
cp webapp/.env.example webapp/.env
docker compose up --build
```

## Manual

### 1. Database

```bash
psql -U postgres -c "CREATE DATABASE tech_confession_db;"
psql -U postgres -d tech_confession_db -f database/schema.sql
psql -U postgres -d tech_confession_db -f database/migrations/001_add_advanced_features.sql
```

### 2. Backend

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
python main.py
```

### 3. Bot

```bash
cd bot
python bot.py
```

### 4. Web App

```bash
cd webapp
npm install
cp .env.example .env
npm run dev
```
