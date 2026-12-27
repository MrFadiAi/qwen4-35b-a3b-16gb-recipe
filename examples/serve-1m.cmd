@echo off
rem 1M-context + vision launcher for Qwen4-35B-A3B STQ pack on one 16 GB card.
rem Flags per docs in README.md; replace <your-hostname> with the hostname you
rem reach the server through (or drop --allowed-host entirely for localhost use).
rem IMPORTANT: --vision needs a VALUE on Basalt-RTX40 v0.3.18+ (bare --vision errors).
set PATH=%USERPROFILE%\AppData\Roaming\Python\Python312\site-packages\nvidia\cu13\bin\x86_64;%PATH%

rem Safety: clear any running engine off the GPU first, then let VRAM settle.
taskkill /F /IM basalt.exe >nul 2>&1
ping -n 11 127.0.0.1 >nul

cd /d C:\basalt-rtx40\basalt-rtx40-v0.3.19-windows-x64
bin\basalt.exe serve C:\models\Qwen4-35B-A3B-STQ-3.000bpw-16GB.basalt ^
  --kv nvfp4 --max-context 1048576 --kv-resident 20480 --ple-io direct --drafter dflash2 ^
  --vision dynamic --allowed-host <your-hostname> --allowed-host <your-hostname>:8443 ^
  --port 8080 --reasoning-effort xhigh --alias "Swift-Qwen4-35B-A3B" >> swift_1m.log 2>&1
echo [%date% %time%] basalt exited with code %ERRORLEVEL% >> swift_1m.log
