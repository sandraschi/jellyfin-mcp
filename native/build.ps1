$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$RepoName = "jellyfin-mcp"
$Triple = "x86_64-pc-windows-msvc"
$ResourceDir = "$PSScriptRoot\resources"
$DevDir = "$PSScriptRoot\binaries"
New-Item -ItemType Directory -Force -Path $ResourceDir, $DevDir | Out-Null

Write-Host "=== ${RepoName} Tauri Release Build ===" -ForegroundColor Cyan

# The installed app has its own port (row jellyfin-mcp-native in WEBAPP_PORTS.md), so it
# runs next to the dev server. backend.rs is the one place that defines it.
$portMatch = [regex]::Match((Get-Content "$PSScriptRoot\src\backend.rs" -Raw), 'BACKEND_PORT: u16 = (\d+);')
if (-not $portMatch.Success) { throw "BACKEND_PORT not found in native/src/backend.rs" }
$BackendPort = $portMatch.Groups[1].Value
$cuaPort = (Get-Content "$Root\scripts\cua-nsis-config.json" -Raw | ConvertFrom-Json).backend_port
if ("$cuaPort" -ne $BackendPort) { throw "cua-nsis-config.json has port $cuaPort, backend.rs has $BackendPort" }
$ApiBase = "http://127.0.0.1:$BackendPort"

# Step 1: TypeScript gate + static export (webapp/frontend/out)
Write-Host "-> [1/4] Building frontend..." -ForegroundColor Yellow
$frontend = Join-Path $Root "webapp\frontend"
Push-Location $frontend
npm ci --silent
if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
npx tsc --noEmit
if ($LASTEXITCODE -ne 0) { throw "TypeScript errors - fix them before building the installer" }
Remove-Item "$frontend\out", "$frontend\.next" -Recurse -Force -ErrorAction SilentlyContinue
$oldApiBase = $env:NEXT_PUBLIC_API_BASE
$env:NEXT_PUBLIC_API_BASE = $ApiBase   # also switches next.config.js to the static export
npm run build
$buildExit = $LASTEXITCODE
$env:NEXT_PUBLIC_API_BASE = $oldApiBase
if ($buildExit -ne 0) { throw "Frontend build failed" }
Pop-Location
$js = Get-ChildItem "$frontend\out\_next\static" -Recurse -Filter *.js -ErrorAction SilentlyContinue
if (-not ($js | Select-String -SimpleMatch $ApiBase -Quiet)) {
    throw "The frontend build does not contain $ApiBase"
}

# Step 2: PyInstaller backend (onefile)
Write-Host "-> [2/4] PyInstaller backend..." -ForegroundColor Yellow
# From the project venv, not `uv run pyinstaller`: that can pick the global tool, which does
# not see the project packages. TAURI_PRODUCTION_PITFALLS.md sec 13 #12-13.
$pyiExe = "$Root\.venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $pyiExe)) { throw "No $pyiExe - run: uv sync" }
$src = "$Root\dist\${RepoName}-backend.exe"
Remove-Item $src -Force -ErrorAction SilentlyContinue
Push-Location $Root
& $pyiExe "$Root\${RepoName}-backend.spec" --clean --noconfirm
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
Pop-Location

# Step 3: size gate, smoke test, embed
Write-Host "-> [3/4] Checking and embedding backend..." -ForegroundColor Yellow
if (-not (Test-Path $src)) { throw "Backend exe not found at $src - PyInstaller step failed" }
$sizeMB = [math]::Round((Get-Item $src).Length / 1MB, 1)
if ($sizeMB -lt 5) { throw "Backend exe is only $sizeMB MB - PyInstaller produced a broken binary" }
Write-Host "  Backend exe: $sizeMB MB"

# .env.example only, never .env: that one has personal keys.
if (-not (Test-Path "$Root\.env.example")) { throw ".env.example not found at the repo root" }
Copy-Item "$Root\.env.example" "$ResourceDir\.env.example" -Force

# A free port and real answers over HTTP; "still running" proves nothing.
$probe = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
$probe.Start(); $testPort = $probe.LocalEndpoint.Port; $probe.Stop()
$crashLog = "$Root\dist\pyi-crash.log"
# No Jellyfin address that exists: the check must not talk to a real server.
$oldJellyfin = $env:JELLYFIN_URL
$env:JELLYFIN_URL = "http://127.0.0.1:9"
$testProc = Start-Process -FilePath $src -ArgumentList "--http", "--port", "$testPort" -NoNewWindow -PassThru `
    -RedirectStandardError $crashLog -RedirectStandardOutput "$Root\dist\pyi-out.log"
$env:JELLYFIN_URL = $oldJellyfin
$healthy = $false
$feature = $false
for ($i = 0; $i -lt 90 -and -not $testProc.HasExited; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $r = Invoke-WebRequest "http://127.0.0.1:$testPort/health" -UseBasicParsing -TimeoutSec 10
        if ($r.StatusCode -eq 200) { $healthy = $true; break }
    } catch { }
}
if ($healthy) {
    try {
        $tools = Invoke-RestMethod "http://127.0.0.1:$testPort/api/help/tools" -TimeoutSec 15
        for ($i = 0; $i -lt 60 -and -not $feature; $i++) {
            $mcp = Invoke-RestMethod "http://127.0.0.1:$testPort/mcp/status" -TimeoutSec 15
            $feature = $tools.data.tools.Count -gt 0 -and $mcp.loaded
            if (-not $feature) { Start-Sleep -Seconds 1 }
        }
    } catch { Write-Host "  API check: $_" -ForegroundColor Red }
}
$exited = $testProc.HasExited
if (-not $exited) { & taskkill.exe /F /T /PID $testProc.Id 2>&1 | Out-Null }  # /T: the onefile child too
if (-not ($healthy -and $feature)) {
    Start-Sleep -Seconds 1
    $crash = Get-Content $crashLog -Raw -ErrorAction SilentlyContinue
    throw "Frozen backend failed the check on port $testPort (health=$healthy, api=$feature, exited=$exited):`n$crash"
}
Write-Host "  Frozen backend answers /health and /api/help/tools and serves MCP (port $testPort)" -ForegroundColor Green

Copy-Item $src "$ResourceDir\${RepoName}-backend.exe" -Force
Copy-Item $src "$DevDir\${RepoName}-backend-$Triple.exe" -Force

# Step 4: NSIS installer
Write-Host "-> [4/4] Tauri NSIS bundle..." -ForegroundColor Yellow
$version = (Get-Content "$PSScriptRoot\tauri.conf.json" -Raw | ConvertFrom-Json).version
$nsisDir = "$PSScriptRoot\target\release\bundle\nsis"
Remove-Item "$nsisDir\*-setup.exe" -Force -ErrorAction SilentlyContinue
Push-Location $PSScriptRoot
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
npx --yes "@tauri-apps/cli@^2" build --bundles nsis
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed with exit code $LASTEXITCODE" }
Pop-Location
$shell = "$PSScriptRoot\target\release\$RepoName-native.exe"
if ([Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($shell)).Contains("VCRUNTIME140.dll")) {
    throw "$shell needs VCRUNTIME140.dll and would not start on a clean PC (see .cargo/config.toml)"
}

$built = @(Get-ChildItem "$nsisDir\*_${version}_x64-setup.exe")
if ($built.Count -ne 1) { throw "Expected one installer for $version in $nsisDir, found $($built.Count)" }
$ship = "$Root\dist\${RepoName}-${version}-setup.exe"
Copy-Item $built[0].FullName $ship -Force
Remove-Item "$PSScriptRoot\target\release\${RepoName}-backend.exe" -Force -ErrorAction SilentlyContinue

Write-Host "=== Build complete ===" -ForegroundColor Green
Write-Host "Ship: $ship ($([math]::Round((Get-Item $ship).Length / 1MB, 1)) MB)"
