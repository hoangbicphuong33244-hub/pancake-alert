@echo off
REM === Dien 3 khoa cua ban vao day (giu nguyen dau ngoac kep) ===
set "PANCAKE_USER_TOKEN=DAN_TOKEN_PANCAKE_VAO_DAY"
set "TELEGRAM_BOT_TOKEN=DAN_TOKEN_BOT_VAO_DAY"
set "TELEGRAM_CHAT_ID=DAN_CHAT_ID_VAO_DAY"
set "LOOKBACK_MIN=20"
cd /d "%~dp0.."
python pancake_alert.py >> "%~dp0log.txt" 2>&1
