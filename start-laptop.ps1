$ErrorActionPreference = 'Stop'
$watchoutRoot = $PSScriptRoot
$watchoutPython = Join-Path $watchoutRoot '.venv\Scripts\python.exe'
$watchoutLogs = Join-Path $watchoutRoot '.runtime'
$watchoutVite = Join-Path $watchoutRoot 'frontend\node_modules\vite\bin\vite.js'
if (-not (Test-Path -LiteralPath $watchoutPython)) { throw 'Python environment missing: create .venv first.' }
if (-not (Test-Path -LiteralPath $watchoutVite)) { throw 'Frontend dependencies missing: run npm install in frontend.' }
New-Item -ItemType Directory -Path $watchoutLogs -Force | Out-Null

function Test-WatchoutUrl($Url) {
    try { return (Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 }
    catch { return $false }
}

if (-not (Test-WatchoutUrl 'http://127.0.0.1:11434/api/tags')) {
    throw 'Start Ollama first, then download the model: ollama pull qwen3-vl:2b-instruct'
}
$watchoutModels = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 5
if (@($watchoutModels.models | Where-Object { $_.name -eq 'qwen3-vl:2b-instruct' }).Count -eq 0) {
    throw 'Model missing: ollama pull qwen3-vl:2b-instruct'
}
if (-not (Test-WatchoutUrl 'http://127.0.0.1:8000/health')) {
    Start-Process -FilePath $watchoutPython -ArgumentList @('-X', 'utf8', '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000') `
        -WorkingDirectory (Join-Path $watchoutRoot 'backend') -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $watchoutLogs 'backend.out.log') `
        -RedirectStandardError (Join-Path $watchoutLogs 'backend.err.log') | Out-Null
}
if (-not (Test-WatchoutUrl 'http://127.0.0.1:5173')) {
    $watchoutNode = (Get-Command node -ErrorAction Stop).Source
    Start-Process -FilePath $watchoutNode -ArgumentList @(('"' + $watchoutVite + '"'), '--host', '127.0.0.1', '--port', '5173', '--strictPort') `
        -WorkingDirectory (Join-Path $watchoutRoot 'frontend') -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $watchoutLogs 'frontend.out.log') `
        -RedirectStandardError (Join-Path $watchoutLogs 'frontend.err.log') | Out-Null
}
$watchoutReady = $false
for ($watchoutAttempt = 0; $watchoutAttempt -lt 30; $watchoutAttempt++) {
    if ((Test-WatchoutUrl 'http://127.0.0.1:8000/health') -and (Test-WatchoutUrl 'http://127.0.0.1:5173')) {
        $watchoutReady = $true
        break
    }
    Start-Sleep -Seconds 1
}
if (-not $watchoutReady) { throw 'Server startup failed. Check .runtime/*.log.' }
Write-Output 'WatchOut ready: http://localhost:5173'
