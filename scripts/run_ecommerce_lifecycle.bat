@echo off
REM scripts/run_ecommerce_lifecycle.bat
REM Runs the OpenCode + CausalDebug Dual-Session Lifecycle on the new project.
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
echo =========================================================================
echo  Launching CausalDebug + OpenCode Dual-Session Lifecycle on ecommerce_inventory
echo =========================================================================
.venv\Scripts\python.exe -u projects\ecommerce_inventory\run_opencode_lifecycle.py
pause
