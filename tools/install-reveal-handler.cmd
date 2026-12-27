@echo off
setlocal
rem Registers the `notepad-reveal:` URL protocol for the current user, so double
rem clicking an attachment in the notepad opens Explorer with that file selected.
rem Writes to HKCU only — no administrator rights needed. Run it again if the
rem notepad folder ever moves.

set "HELPER=%~dp0reveal.wsf"
if not exist "%HELPER%" (
  echo Could not find reveal.wsf next to this installer.
  echo Keep both files together in the notepad's tools folder.
  echo.
  pause
  exit /b 1
)

set "KEY=HKCU\Software\Classes\notepad-reveal"

reg add "%KEY%" /ve /t REG_SZ /d "URL:Notepad reveal in Explorer" /f >nul || goto :failed
reg add "%KEY%" /v "URL Protocol" /t REG_SZ /d "" /f >nul || goto :failed
reg add "%KEY%\DefaultIcon" /ve /t REG_SZ /d "%SystemRoot%\explorer.exe,0" /f >nul || goto :failed
reg add "%KEY%\shell\open\command" /ve /t REG_SZ /d "\"%SystemRoot%\System32\wscript.exe\" \"%HELPER%\" \"%%1\"" /f >nul || goto :failed

echo Registered notepad-reveal: for %USERNAME%.
echo   helper: %HELPER%
echo.
echo Double-clicking an attachment now opens its folder in Explorer with the
echo file selected. Chrome asks permission before opening it - choose "Allow".
echo.
echo The notepad also needs the real path of your storage folder: it asks once,
echo and you can correct it later by right-clicking the folder button.
echo.
pause
exit /b 0

:failed
echo Registration failed. Nothing was changed.
echo.
pause
exit /b 1
