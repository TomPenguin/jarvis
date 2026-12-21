# Home Jarvis - agent launcher
# Starts the patched `speech serve` (haru-4b + haas-ja-v1.5 + silero-vad), llama-server (the brain) and the
# orchestrator (agent/). Talk WITH HEADPHONES. Ctrl+C stops everything this script started.
#
#   .\start-agent.ps1                        # everything
#   .\start-agent.ps1 -BrainGpuLayers 99     # the whole brain on the GPU, if VRAM allows
#   .\start-agent.ps1 -NoBrainServer         # llama-server is already running elsewhere
param(
    [string] $HaruType = 'q8_0',
    [int]    $Port = 8080,
    [int]    $BrainPort = 8081,
    [string] $Speech = '',
    [string] $LlamaServer = '',
    [string] $BrainModel = '',
    [string] $BrainHf = 'unsloth/Qwen3.5-9B-GGUF:Q4_K_M',
    [int]    $BrainGpuLayers = 24,
    [int]    $BrainContext = 8192,
    [switch] $NoBrainServer
)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot

# --- the patched speech.cpp (GitHub Actions "build-speech" artifact, unzipped to bin\speech-jarvis)
if (-not $Speech) { $Speech = Join-Path $here 'bin\speech-jarvis\speech.exe' }
if (-not (Test-Path -LiteralPath $Speech)) {
    throw "patched speech.exe not found at $Speech. Download the build-speech artifact (see README.md)."
}

# --- llama-server
if (-not $NoBrainServer) {
    if (-not $LlamaServer) {
        $local = Join-Path $here 'bin\llama\llama-server.exe'
        if (Test-Path -LiteralPath $local) { $LlamaServer = $local }
        else {
            $cmd = Get-Command llama-server -ErrorAction SilentlyContinue
            if (-not $cmd) { throw 'llama-server not found: put llama.cpp (Vulkan build) in bin\llama. See README.md.' }
            $LlamaServer = $cmd.Source
        }
    }
    if (-not $BrainModel) {
        $file = Get-ChildItem -Path (Join-Path $here 'models') -Filter 'Qwen3.5-9B*.gguf' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($file) { $BrainModel = $file.FullName }
    }
}

# --- the orchestrator's Python environment
$py = Join-Path $here 'agent\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
    Write-Host 'Setting up agent\.venv ...'
    # py (the Python launcher) or, without it, python 3.11 or later on the PATH
    if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv (Join-Path $here 'agent\.venv') }
    elseif (Get-Command python -ErrorAction SilentlyContinue) { & python -m venv (Join-Path $here 'agent\.venv') }
    else { throw 'Python 3.11 or later not found: winget install Python.Python.3.12' }
    if ($LASTEXITCODE -ne 0) { throw 'could not make agent\.venv' }
    & $py -m pip install -q -e (Join-Path $here 'agent')
    if ($LASTEXITCODE -ne 0) { throw 'could not install the agent into agent\.venv' }
}

$speechArgs = @(
    'serve', "haru-4b:$HaruType", 'haas-ja-v1.5', 'silero-vad',
    '--port', $Port,
    '--language', 'ja',
    # The conversation's length goes in the orchestrator's start message (max_seconds in agent\config.toml):
    # serve 0.20.0 takes no talk. options.
    # haas streams in 160 ms chunks and writes what was meant, without fillers
    '--asr.chunk-size-ms', '160',
    '--asr.transcript-mode', 'intended'
)
# The voice goes to Haru by name in the orchestrator's start message (voice = "jarvis" in agent\config.toml).
$wav = Join-Path $here 'voice\jarvis-ref-24k.wav'
if (-not (Test-Path -LiteralPath $wav)) { $wav = Join-Path $here 'voice\jarvis-ref.wav' }
if (Test-Path -LiteralPath $wav) { $speechArgs += @('--add-voice', "jarvis=$wav") }
else { Write-Warning 'voice\jarvis-ref-24k.wav not found; set voice = "" in agent\config.toml to use the model''s own voice.' }

function Wait-Http([string] $url, [string] $what, [int] $seconds = 900) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2 | Out-Null; return } catch { Start-Sleep -Seconds 2 }
    }
    throw "$what did not come up at $url"
}

$started = @()
try {
    Write-Host "speech serve haru-4b:$HaruType haas-ja-v1.5 silero-vad (port $Port)"
    $started += Start-Process -FilePath $Speech -ArgumentList $speechArgs -PassThru
    if (-not $NoBrainServer) {
        $brainArgs = @('--port', $BrainPort, '--jinja', '-c', $BrainContext, '-ngl', $BrainGpuLayers, '--alias', 'qwen3.5-9b', '--no-mmproj')
        if ($BrainModel) { $brainArgs = @('-m', $BrainModel) + $brainArgs } else { $brainArgs = @('-hf', $BrainHf) + $brainArgs }
        Write-Host "llama-server $($brainArgs[0..1] -join ' ') (port $BrainPort, $BrainGpuLayers layers on the GPU)"
        $started += Start-Process -FilePath $LlamaServer -ArgumentList $brainArgs -PassThru
        Wait-Http "http://127.0.0.1:$BrainPort/health" 'llama-server'
    }
    Wait-Http "http://127.0.0.1:$Port/v1/models" 'speech serve' 3600
    Write-Host 'Ready. Talk with headphones on. Ctrl+C to stop.'
    Push-Location (Join-Path $here 'agent')
    try { & $py -m jarvis_agent --config (Join-Path $here 'agent\config.toml') } finally { Pop-Location }
} finally {
    foreach ($p in $started) { if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
}
