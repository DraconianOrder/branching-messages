@echo off
rem Double-click to start the conversation app. Close this window to stop it.
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo uv isn't installed. See "Setting up" in README.md.
  pause
  exit /b 1
)
uv run convotree
pause
