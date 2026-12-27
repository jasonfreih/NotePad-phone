@echo off
setlocal
rem Removes the `notepad-reveal:` URL protocol registered by
rem install-reveal-handler.cmd. Attachments then simply stop opening Explorer;
rem double-clicking them still offers "Open in new tab" and "Download".

reg query "HKCU\Software\Classes\notepad-reveal" >nul 2>&1
if errorlevel 1 (
  echo notepad-reveal: is not registered for %USERNAME% - nothing to do.
  echo.
  pause
  exit /b 0
)

reg delete "HKCU\Software\Classes\notepad-reveal" /f >nul || goto :failed
echo Removed notepad-reveal: for %USERNAME%.
echo.
pause
exit /b 0

:failed
echo Could not remove the registry key.
echo.
pause
exit /b 1
