# Voice A/B with `speech talk` on a WAVE file: haru speaks first while hearing a prompt, same seed for every voice.
#   .\ab-talk.ps1 -HaruType q8_0     -> samples\ab-q8_0\*.wav
#   .\ab-talk.ps1 -HaruType f16
param([string] $HaruType = 'q8_0', [int] $Seed = 7, [string[]] $Voices = @('none','wav-orig','wav-clean','vf-orig','vf-clean'))
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$speech = Join-Path $env:LOCALAPPDATA 'Programs\speech.cpp\current\speech.exe'
$card = Get-Content -LiteralPath (Join-Path $root 'character-card.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$v = Join-Path $root 'voice'
$files = @{
    'wav-orig'  = "$v\jarvis-ref.wav"
    'wav-clean' = "$v\jarvis-ref-24k.wav"
    'vf-orig'   = "$v\jarvis-orig.haru.voice.gguf"
    'vf-clean'  = "$v\jarvis-clean.haru.voice.gguf"
}
$out = Join-Path $root "samples\ab-$HaruType"
New-Item -ItemType Directory -Force $out | Out-Null

# What haru hears: 12 s of silence at 24 kHz (it speaks first, so it greets and goes on).
$heard = Join-Path $out '_heard-silence.wav'
if (-not (Test-Path $heard)) {
    $n = 24000 * 12; $w = New-Object IO.BinaryWriter ([IO.File]::Create($heard))
    $w.Write([Text.Encoding]::ASCII.GetBytes('RIFF')); $w.Write([int](36 + 2 * $n)); $w.Write([Text.Encoding]::ASCII.GetBytes('WAVEfmt '))
    $w.Write([int]16); $w.Write([int16]1); $w.Write([int16]1); $w.Write([int]24000); $w.Write([int]48000); $w.Write([int16]2); $w.Write([int16]16)
    $w.Write([Text.Encoding]::ASCII.GetBytes('data')); $w.Write([int](2 * $n)); $w.Write((New-Object byte[] (2 * $n))); $w.Close()
}

foreach ($name in $Voices) {
    $argv = @('talk', "haru-4b:$HaruType", '--language', $card.language,
        '--name', $card.name, '--gender', $card.gender, '--backchannel', $card.backchannel,
        '--other-name', $card.other_name, '--relationship', $card.relationship,
        '--situation', $card.situation, '--persona', ($card.persona -join ''),
        '--seed', $Seed, '--speak-first', '--max-seconds', 60)
    if ($name -ne 'none') { $argv += @('--add-voice', "$name=$($files[$name])", '--voice', $name) }
    $argv += @('-o', (Join-Path $out "haru-$HaruType-$name.wav"), $heard)
    Write-Host "== $name"
    & $speech @argv
}
