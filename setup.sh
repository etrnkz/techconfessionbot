#!/bin/bash

# Tech Confession Bot - Setup Script
# This script helps you set up the project quickly

set -e

echo "💻 Tech Confession Bot - Setup"
echo "=============================="
echo ""

# Check prerequisites
echo "Checking prerequisites..."

command -v python3 >/dev/null 2>&1 || { echo "❌ Python 3 is required but not installed."; exit 1; }
command -v psql >/dev/null 2>&1 || { echo "❌ PostgreSQL is required but not installed."; exit 1; }
command -v node >/dev/null 2>&1 || { echo "❌ Node.js is required but not installed."; exit 1; }

echo "✅ All prerequisites found"
echo ""

# Database setup
echo "Setting up database..."
read -p "Enter PostgreSQL username (default: postgres): " PG_USER
PG_USER=${PG_USER:-postgres}

read -p "Enter database name (default: tech_confession_db): " DB_NAME
DB_NAME=${DB_NAME:-tech_confession_db}

echo "Creating database..."
createdb -U $PG_USER $DB_NAME 2>/dev/null || echo "Database already exists"

echo "Running schema..."
psql -U $PG_USER -d $DB_NAME -f database/schema.sql

echo "✅ Database setup complete"
echo ""

# Backend setup
echo "Setting up backend..."
cd backend

if [ ! -f .env ]; then
    cp .env.example .env
    echo "⚠️  Please edit backend/.env with your configuration:"
    echo "   - TELEGRAM_BOT_TOKEN"
    echo "   - TELEGRAM_CHANNEL_ID"
    echo "   - TELEGRAM_ADMIN_IDS"
    echo "   - DATABASE_URL"
    echo ""
    read -p "Press Enter when done..."
fi

echo "Installing Python dependencies..."
pip install -r requirements.txt

echo "✅ Backend setup complete"
cd ..
echo ""

# Web App setup
echo "Setting up Web App..."
cd webapp

if [ ! -f .env ]; then
    cp .env.example .env
    echo "Created webapp/.env"
fi

echo "Installing Node dependencies..."
npm install

echo "✅ Web App setup complete"
cd ..
echo ""

# Create start script
echo "Creating start script..."
cat > start.sh << 'EOF'
#!/bin/bash

# Start all services

echo "Starting Tech Confession Bot..."

# Start API
cd backend
python main.py &
API_PID=$!
cd ..

# Start Bot
cd bot
python bot.py &
BOT_PID=$!
cd ..

# Start Web App
cd webapp
npm run dev &
WEBAPP_PID=$!
cd ..

echo "✅ All services started!"
echo ""
echo "API: http://localhost:8000"
echo "Web App: http://localhost:3000"
echo ""
echo "Press Ctrl+C to stop all services"

# Wait for Ctrl+C
trap "kill $API_PID $BOT_PID $WEBAPP_PID; exit" INT
wait
EOF

chmod +x start.sh

echo "✅ Setup complete!"
echo ""
echo "Next steps:"
echo "1. Configure your Telegram bot token in backend/.env"
echo "2. Add your tech channel ID in backend/.env"
echo "3. Add admin Telegram IDs in backend/.env"
echo "4. Run ./start.sh to start all services"
echo ""
echo "For detailed instructions, see QUICKSTART.md"
echo "💻 Happy coding with Tech Confessions!"
