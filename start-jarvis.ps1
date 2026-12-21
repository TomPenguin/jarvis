# Home Jarvis - Phase 0 launcher
# Starts `speech serve` with haru-4b (dialogue) + irodori-tts-v5-mf (TTS), the Jarvis voice and the character card.
# Open http://127.0.0.1:8080 and use the Talk tab WITH HEADPHONES (no AEC yet).
#
#   .\start-jarvis.ps1                 # haru-4b Q8_0 (6.62 GB), as in DESIGN.md
#   .\start-jarvis.ps1 -HaruType q4_k  # lighter, if live conversation falls behind
#   .\start-jarvis.ps1 -NoVoice        # model's own voice (before jarvis-ref.wav is copied over)
param(
    [string] $HaruType = 'q8_0',
    [string] $TtsModel = 'irodori-tts-v5-mf',
    [int]    $Port = 8080,
    [switch] $NoVoice,
    [switch] $NoOpen
)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot

$speech = Join-Path $env:LOCALAPPDATA 'Programs\speech.cpp\current\speech.exe'
if (-not (Test-Path -LiteralPath $speech)) {
    $cmd = Get-Command speech -ErrorAction SilentlyContinue
    if (-not $cmd) { throw 'speech.cpp is not installed. See README.md.' }
    $speech = $cmd.Source
}

# Character card (UTF-8 JSON). Persona lines are joined into one paragraph.
$card = Get-Content -LiteralPath (Join-Path $here 'character-card.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$persona = ($card.persona -join '')

$argv = @(
    'serve', "haru-4b:$HaruType", $TtsModel,
    '--port', $Port,
    '--language', $card.language,
    # speech.cpp 0.20.0 has no `talk.` prefix: card fields go unprefixed and only the dialogue model takes them.
    '--name', $card.name,
    '--gender', $card.gender,
    '--backchannel', $card.backchannel,
    '--other-name', $card.other_name,
    '--relationship', $card.relationship,
    '--situation', $card.situation,
    '--persona', $persona
)

# Voice: a WAVE file works for both Haru and Irodori. A .voice.gguf is model-specific
# (another model's voice file is refused), so jarvis.voice.gguf made for one model cannot be shared.
# jarvis-ref-24k.wav (mono 24 kHz, long pauses trimmed, loudness evened) is the chosen reference (2026-12-21):
# with the raw 48 kHz stereo recording, haru Q8_0 drifted high and sounded falsetto.
if (-not $NoVoice) {
    $wav = Join-Path $here 'voice\jarvis-ref-24k.wav'
    if (-not (Test-Path -LiteralPath $wav)) { $wav = Join-Path $here 'voice\jarvis-ref.wav' }
    if (Test-Path -LiteralPath $wav) {
        $argv += @('--add-voice', "jarvis=$wav", '--voice', 'jarvis')
    } else {
        Write-Warning "voice\jarvis-ref.wav not found; starting with the models' own voices. Copy it from the Mac (~/workspace/home-jarvis/voice/jarvis-ref.wav)."
    }
}
if (-not $NoOpen) { $argv += '--open' }

Write-Host "speech $($argv[0..2] -join ' ') ... (port $Port)"
& $speech @argv
