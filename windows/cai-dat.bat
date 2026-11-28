@echo off
REM Cai dat: pip + lich chay moi 15 phut trong Task Scheduler
python -m pip install requests
schtasks /Create /F /SC MINUTE /MO 15 /TN "PancakeAlert" /TR "\"%~dp0run.bat\""
echo.
echo Da cai xong. Lich "PancakeAlert" se chay moi 15 phut.
pause
