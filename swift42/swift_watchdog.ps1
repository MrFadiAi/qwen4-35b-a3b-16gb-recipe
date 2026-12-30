# Swift production watchdog.
# Runs every 5 minutes as scheduled task "SwiftWatchdog" (current user, no admin needed).
# If http://127.0.0.1:8080 is not serving, relaunches the documented restore script.
#
# Safety: before relaunching it checks that neither basalt.exe nor the wrapper python
# (serve.server) is already running, so it never double-launches while the model is loading.
#
# NOTE: restore_swift.cmd kills tundra-glimmer.exe first (frees VRAM for Swift). If you are
# running Muse experiments and Swift dies, this watchdog will stop Muse's runner to make room.
# Swift production being up is the priority. Remove the watchdog with:
#   schtasks /delete /tn SwiftWatchdog /f
# Log: C:\AI\_work\swift_watchdog.log

$ErrorActionPreference = 'SilentlyContinue'

# 1) Is the server already answering?
$ok = $false
try {
    $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/v1/models' -TimeoutSec 10 -UseBasicParsing
    if ($r.StatusCode -eq 200) { $ok = $true }
} catch {}

if ($ok) { exit 0 }

# 2) Is the engine or wrapper already loading/running? If so, do not double-launch.
$eng = Get-Process -Name 'basalt' -ErrorAction SilentlyContinue
if ($eng) { exit 0 }

$wrap = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -match 'serve\.server' }
if ($wrap) { exit 0 }

# 3) Truly down: log and relaunch, detached.
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Add-Content -Path 'C:\AI\_work\swift_watchdog.log' -Value "[$stamp] Swift DOWN (8080 no answer, no engine/wrapper process) - relaunching restore_swift.cmd"
Start-Process -FilePath 'D:\SynologyDrive\Ai\This_PC\thinkingless\restore_swift.cmd' -WindowStyle Minimized
