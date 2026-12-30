@echo off
REM Tech Confession Bot - Setup Script for Windows

echo ========================================
echo Tech Confession Bot - Setup
echo ========================================
echo.

REM Check prerequisites
echo Checking prerequisites...

where python >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python is required but not installed.
    exit /b 1
)

where psql >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] PostgreSQL is required but not installed.
    exit /b 1
)

where node >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Node.js is required but not installed.
    exit /b 1
)

echo [OK] All prerequisites found
echo.

REM Database setup
echo Setting up database...
set /p PG_USER="Enter PostgreSQL username (default: postgres): "
if "%PG_USER%"=="" set PG_USER=postgres

set /p DB_NAME="Enter database name (default: tech_confession_db): "
if "%DB_NAME%"=="" set DB_NAME=tech_confession_db

echo Creating database...
createdb -U %PG_USER% %DB_NAME% 2>nul
if %ERRORLEVEL% NEQ 0 echo Database already exists

echo Running schema...
psql -U %PG_USER% -d %DB_NAME% -f database\schema.sql

echo [OK] Database setup complete
echo.

REM Backend setup
echo Setting up backend...
cd backend

if not exist .env (
    copy .env.example .env
    echo [WARNING] Please edit backend\.env with your configuration:
    echo    - TELEGRAM_BOT_TOKEN
    echo    - TELEGRAM_CHANNEL_ID
    echo    - TELEGRAM_ADMIN_IDS
    echo    - DATABASE_URL
    echo.
    pause
)

echo Installing Python dependencies...
pip install -r requirements.txt

echo [OK] Backend setup complete
cd ..
echo.

REM Web App setup
echo Setting up Web App...
cd webapp

if not exist .env (
    copy .env.example .env
    echo Created webapp\.env
)

echo Installing Node dependencies...
call npm install

echo [OK] Web App setup complete
cd ..
echo.

REM Create start script
echo Creating start script...
(
echo @echo off
echo echo Starting Tech Confession Bot...
echo echo.
echo start "API Server" cmd /k "cd backend && python main.py"
echo timeout /t 2 /nobreak ^>nul
echo start "Telegram Bot" cmd /k "cd bot && python bot.py"
echo timeout /t 2 /nobreak ^>nul
echo start "Web App" cmd /k "cd webapp && npm run dev"
echo echo.
echo echo [OK] All services started!
echo echo.
echo echo API: http://localhost:8000
echo echo Web App: http://localhost:3000
echo echo.
echo echo Close the terminal windows to stop services
) > start.bat

echo [OK] Setup complete!
echo.
echo Next steps:
echo 1. Configure your Telegram bot token in backend\.env
echo 2. Add your tech channel ID in backend\.env
echo 3. Add admin Telegram IDs in backend\.env
echo 4. Run start.bat to start all services
echo.
echo For detailed instructions, see QUICKSTART.md
echo 💻 Happy coding with Tech Confessions!
echo.
pause
