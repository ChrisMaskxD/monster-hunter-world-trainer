@echo off
if exist "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" (
    start "" "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" "%~dp0gui.py"
) else (
    start "" pyw -3 "%~dp0gui.py"
)
