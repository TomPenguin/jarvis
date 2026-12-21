# Makes haru-only voice files from the reference recordings (works with every type of haru-4b).
$ErrorActionPreference = 'Stop'
$speech = Join-Path $env:LOCALAPPDATA 'Programs\speech.cpp\current\speech.exe'
$v = Join-Path (Split-Path $PSScriptRoot) 'voice'
& $speech voice haru-4b:q8_0 (Join-Path $v 'jarvis-ref.wav')     (Join-Path $v 'jarvis-orig.haru.voice.gguf')
& $speech voice haru-4b:q8_0 (Join-Path $v 'jarvis-ref-24k.wav') (Join-Path $v 'jarvis-clean.haru.voice.gguf')
Get-ChildItem $v -Filter *.haru.voice.gguf | Select-Object Name, Length
