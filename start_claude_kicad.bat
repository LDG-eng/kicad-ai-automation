@echo off
setlocal
title KiCad AI Unified Launcher (Claude Desktop + MCP + FreeRouting)
rem ---------------------------------------------------------------------------
rem  Unified launcher replacing start_claude_kicad.bat, autoroute.bat,
rem  mcp_dashboard.bat, and check_env.bat.
rem
rem  Usage:
rem    Double-click                      : Interactive menu (auto-starts [1] Claude in 3s)
rem    Drop *.kicad_pcb                  : Auto-route board(s) -> *_routed.kicad_pcb + DRC
rem    Drop folder / *.kicad_pro         : Launch Claude Desktop with that active project
rem    start_claude_kicad.bat --claude    [project_dir]
rem    start_claude_kicad.bat --autoroute [board.kicad_pcb ...] [--min-width 0.25] [--passes 80]
rem    start_claude_kicad.bat --dashboard [project_dir]
rem    start_claude_kicad.bat --check
rem    start_claude_kicad.bat --sync-only [project_dir]
rem ---------------------------------------------------------------------------

set "WS=%~dp0"
if "%WS:~-1%"=="\" set "WS=%WS:~0,-1%"
set "PROJ=%WS%"

set "KICAD_PY=C:\Program Files\KiCad\10.0\bin\python.exe"
set "PY=%KICAD_PY%"
if not exist "%PY%" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"

set "CLI=C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
set "UVX=%USERPROFILE%\.local\bin\uvx.exe"
set "JAVA=%WS%\tools\jre25\bin\java.exe"
set "JAR=%WS%\tools\freerouting-2.5.0.jar"
set "PORT=3334"
set "TMPDIR=%LOCALAPPDATA%\Temp"

if "%~1"=="" goto :MENU

rem --- CLI mode flags ---
if /I "%~1"=="--help"      goto :HELP
if /I "%~1"=="-h"          goto :HELP
if /I "%~1"=="/?"          goto :HELP

if /I "%~1"=="--claude"    goto :ARG_CLAUDE
if /I "%~1"=="/claude"     goto :ARG_CLAUDE
if /I "%~1"=="claude"      goto :ARG_CLAUDE

if /I "%~1"=="--sync-only" goto :ARG_SYNC
if /I "%~1"=="/sync-only"  goto :ARG_SYNC
if /I "%~1"=="sync"        goto :ARG_SYNC

if /I "%~1"=="--autoroute" goto :ARG_AUTOROUTE
if /I "%~1"=="/autoroute"  goto :ARG_AUTOROUTE
if /I "%~1"=="autoroute"   goto :ARG_AUTOROUTE

if /I "%~1"=="--dashboard" goto :ARG_DASHBOARD
if /I "%~1"=="/dashboard"  goto :ARG_DASHBOARD
if /I "%~1"=="dashboard"   goto :ARG_DASHBOARD

if /I "%~1"=="--check"     goto :CHECK_ENV
if /I "%~1"=="/check"      goto :CHECK_ENV
if /I "%~1"=="check"       goto :CHECK_ENV
if /I "%~1"=="--check-nopause" goto :CHECK_ENV_NOPAUSE

rem --- Drag & drop smart routing ---
if /I "%~x1"==".kicad_pcb" goto :AUTOROUTE_DIRECT

call :SET_PROJECT "%~1"
goto :LAUNCH_CLAUDE

rem ===========================================================================
:MENU
cls
echo ===========================================================================
echo   KiCad AI Unified Launcher  (Claude Desktop + MCP + FreeRouting 2.5.0)
echo ===========================================================================
echo   Workspace : %WS%
echo   Project   : %PROJ%
echo.
echo   [1] Start Claude Desktop  (kicad-mcp-pro + AGENTS.md Autoroute MCP)
echo   [2] Auto-Route PCB        (Select .kicad_pcb -^> *_routed.kicad_pcb + DRC)
echo   [3] Start Web Dashboard   (http://127.0.0.1:%PORT%/)
echo   [4] Check Environment     (kicad-cli, pcbnew, uvx, JRE 25, FreeRouting)
echo.
echo   Tip: Drag ^& drop a .kicad_pcb file onto this .bat to auto-route directly,
echo        or drop a project folder / .kicad_pro to open Claude in that project.
echo ===========================================================================
echo.
<nul set /p "=Select [1-4] (auto-starting [1] Claude Desktop in 3 seconds): "
choice /C 1234 /N /T 3 /D 1
set "SEL=%ERRORLEVEL%"
echo %SEL%
echo.
if "%SEL%"=="1" goto :LAUNCH_CLAUDE
if "%SEL%"=="2" goto :AUTOROUTE_MENU
if "%SEL%"=="3" goto :DASHBOARD
if "%SEL%"=="4" goto :CHECK_ENV
exit /b 1

rem ===========================================================================
:SET_PROJECT
if "%~1"=="" goto :EOF
if exist "%~1\" (
    set "PROJ=%~f1"
) else if exist "%~1" (
    set "PROJ=%~dp1"
)
if "%PROJ:~-1%"=="\" set "PROJ=%PROJ:~0,-1%"
if not exist "%PROJ%" set "PROJ=%WS%"
goto :EOF

:ARG_CLAUDE
call :SET_PROJECT "%~2"
goto :LAUNCH_CLAUDE

:ARG_SYNC
call :SET_PROJECT "%~2"
goto :SYNC_ONLY

:ARG_DASHBOARD
call :SET_PROJECT "%~2"
goto :DASHBOARD

:ARG_AUTOROUTE
set "AR_ARGS="
:COLLECT_AR_ARGS
shift
if "%~1"=="" goto :AUTOROUTE_WITH_ARGS
set "AR_ARGS=%AR_ARGS% "%~1""
goto :COLLECT_AR_ARGS

rem ===========================================================================
:SYNC_ONLY
if not exist "%PY%" (
    echo [ERROR] Python not found: %PY%
    exit /b 1
)
echo Syncing MCP configs (active project: %PROJ%)...
"%PY%" "%WS%\scripts\autoroute_mcp.py" --sync-config --project "%PROJ%"
exit /b %ERRORLEVEL%

rem ===========================================================================
:LAUNCH_CLAUDE
title Launch Claude Desktop with KiCad MCP Pro + Autoroute MCP
if not exist "%PY%" (
    echo [ERROR] Python not found: %PY%
    pause
    exit /b 1
)

echo [1/3] Closing background Claude Desktop processes (if running)...
taskkill /IM Claude.exe /F >nul 2>&1
timeout /t 2 /nobreak >nul

echo [2/3] Updating MCP configs (kicad + kicad-autoroute, project: %PROJ%)...
"%PY%" "%WS%\scripts\autoroute_mcp.py" --sync-config --project "%PROJ%"
if errorlevel 1 (
    echo [ERROR] Failed to write MCP configuration.
    pause
    exit /b 1
)

echo [3/3] Starting Claude Desktop...
if exist "%LOCALAPPDATA%\Claude-Data" (
    start "" explorer.exe "shell:AppsFolder\Claude_pzs8sxrjxfjjc!Claude"
) else if exist "%LOCALAPPDATA%\AnthropicClaude\claude.exe" (
    start "" "%LOCALAPPDATA%\AnthropicClaude\claude.exe"
) else (
    start "" explorer.exe "shell:AppsFolder\Claude_pzs8sxrjxfjjc!Claude"
)
echo.
echo ==^> Claude Desktop is starting with KiCad MCP Pro + AGENTS.md Autoroute MCP!
timeout /t 3 >nul
exit /b 0

rem ===========================================================================
:AUTOROUTE_MENU
title KiCad Auto-Route (FreeRouting 2.5.0)
if not exist "%KICAD_PY%" (
    echo [ERROR] KiCad bundled Python not found: %KICAD_PY%
    pause
    exit /b 1
)
"%KICAD_PY%" "%WS%\scripts\autoroute.py"
goto :AUTOROUTE_POST

:AUTOROUTE_WITH_ARGS
title KiCad Auto-Route (FreeRouting 2.5.0)
if not exist "%KICAD_PY%" (
    echo [ERROR] KiCad bundled Python not found: %KICAD_PY%
    pause
    exit /b 1
)
"%KICAD_PY%" "%WS%\scripts\autoroute.py"%AR_ARGS%
goto :AUTOROUTE_POST

:AUTOROUTE_DIRECT
title KiCad Auto-Route (FreeRouting 2.5.0)
if not exist "%KICAD_PY%" (
    echo [ERROR] KiCad bundled Python not found: %KICAD_PY%
    pause
    exit /b 1
)
"%KICAD_PY%" "%WS%\scripts\autoroute.py" %*
goto :AUTOROUTE_POST

:AUTOROUTE_POST
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
    echo ==^> DONE: routed and DRC clean.
) else if "%RC%"=="2" (
    echo ==^> ROUTED, but DRC reported issues. Check the *_routed.drc.json report.
) else (
    echo ==^> FAILED. Read the messages above.
)
echo.
pause
exit /b %RC%

rem ===========================================================================
:DASHBOARD
title KiCad MCP Pro Dashboard (http://127.0.0.1:%PORT%)
set "KICAD_MCP_KICAD_CLI=%CLI%"
set "KICAD_CLI_PATH=%CLI%"
set "KICAD_MCP_WORKSPACE_ROOT=%WS%"
echo ;%PROJ%\ | findstr /I /C:";%WS%\\" >nul
if errorlevel 1 set "KICAD_MCP_WORKSPACE_ROOT=%PROJ%"
set "KICAD_MCP_PROJECT_DIR=%PROJ%"
set "KICAD_MCP_FREEROUTING_JAR=%JAR%"
set "KICAD_MCP_JAVA_EXECUTABLE=%JAVA%"
set "TMPDIR=%LOCALAPPDATA%\Temp"

if not exist "%UVX%" (
    echo [ERROR] uvx not found: %UVX%
    pause
    exit /b 1
)

netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
    echo Port %PORT% is already in use - the dashboard is probably already running.
    echo Opening http://127.0.0.1:%PORT%/ ...
    start "" "http://127.0.0.1:%PORT%/"
    timeout /t 3 >nul
    exit /b 0
)

echo Workspace : %WS%
echo Project   : %PROJ%
echo Dashboard : http://127.0.0.1:%PORT%/
echo MCP (HTTP): http://127.0.0.1:%PORT%/mcp
echo.
echo Starting... (first start can take a minute while uv prepares Python 3.13)
echo Close this window or press Ctrl+C to stop.
echo.
cd /d "%WS%"
"%UVX%" --python 3.13 kicad-mcp-pro dashboard --mode write --port %PORT% --open
echo.
echo Server stopped (exit %ERRORLEVEL%).
pause
exit /b 0

rem ===========================================================================
:CHECK_ENV
title KiCad AI Environment Check
call :RUN_CHECK_ENV
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%

:CHECK_ENV_NOPAUSE
call :RUN_CHECK_ENV
exit /b %ERRORLEVEL%

:RUN_CHECK_ENV
cd /d "%WS%"
if not exist "%KICAD_PY%" goto :RUN_CHECK_ENV_FALLBACK
"%KICAD_PY%" "%WS%\scripts\autoroute_mcp.py" --check-env
exit /b %ERRORLEVEL%

:RUN_CHECK_ENV_FALLBACK
set "FAIL=0"
echo [1/5] kicad-cli
if exist "%CLI%" ("%CLI%" --version) else (echo    MISSING: %CLI% & set "FAIL=1")
echo [2/5] KiCad Python + pcbnew
echo    MISSING: %KICAD_PY%
set "FAIL=1"
echo [3/5] uvx + kicad-mcp-pro
if exist "%UVX%" (echo    OK: %UVX%) else (echo    MISSING: %UVX% & set "FAIL=1")
echo [4/5] Portable Java 25
if exist "%JAVA%" ("%JAVA%" -version 2>&1 | findstr /C:"version") else (echo    MISSING: %JAVA% & set "FAIL=1")
echo [5/5] FreeRouting JAR
if exist "%JAR%" (echo    OK: %JAR%) else (echo    MISSING: %JAR% & set "FAIL=1")
exit /b %FAIL%

rem ===========================================================================
:HELP
echo Usage:
echo   start_claude_kicad.bat                                 Interactive menu (3s auto-start Claude)
echo   start_claude_kicad.bat ^<board.kicad_pcb^> [options]     Auto-route PCB board(s) directly
echo   start_claude_kicad.bat ^<project_dir_or_.kicad_pro^>     Start Claude Desktop for that project
echo   start_claude_kicad.bat --claude [project_dir]          Start Claude Desktop immediately
echo   start_claude_kicad.bat --autoroute [board ...]         Run headless FreeRouting pipeline
echo   start_claude_kicad.bat --dashboard [project_dir]       Start kicad-mcp-pro dashboard (:3334)
echo   start_claude_kicad.bat --check                         Run 5-component environment check
echo   start_claude_kicad.bat --sync-only [project_dir]       Update MCP configs without restarting Claude
exit /b 0
