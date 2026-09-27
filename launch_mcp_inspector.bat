@echo off
REM launch_mcp_inspector.bat
REM Launches the MCP Inspector for manual interactive testing of CausalDebug tools.

echo =========================================================================
echo               CausalDebug - Model Context Protocol Inspector            
echo =========================================================================
echo Starting MCP Inspector...
echo.

set "PYTHON_EXE=C:\Users\HP\Desktop\Mega Project\causaldebug\.venv\Scripts\python.exe"
set "MCP_SERVER=C:\Users\HP\Desktop\Mega Project\causaldebug\causaldebug\mcp_server.py"

echo Python:     %PYTHON_EXE%
echo MCP Server: %MCP_SERVER%
echo.

npx -y @modelcontextprotocol/inspector "%PYTHON_EXE%" "%MCP_SERVER%"

pause
