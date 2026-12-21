# Runs the lines of cards\conversation-lines.json past haru with several setups and writes what it answered
# to samples\ab-script\results.md (plus one WAV per take).
#   .\ab-script.ps1                                   # default setups below
#   .\ab-script.ps1 -Setups 'v2|cards\v2-no-examples.json|q8_0|0.5'
# A setup is NAME|CARD|TYPE|TEMPERATURE (TEMPERATURE empty = model default 0.7).
param(
    [string[]] $Setups = @(
        'current|character-card.json|q8_0|',
        'v2|cards\v2-no-examples.json|q8_0|',
        'v2-t0.5|cards\v2-no-examples.json|q8_0|0.5',
        'v2-f16|cards\v2-no-examples.json|f16|'
    ),
    [int] $Seed = 7
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$root = Split-Path $PSScriptRoot
$speech = Join-Path $env:LOCALAPPDATA 'Programs\speech.cpp\current\speech.exe'
$ff = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter ffmpeg.exe | Select-Object -First 1).FullName
$voice = Join-Path $root 'voice\jarvis-ref-24k.wav'
$out = Join-Path $root 'samples\ab-script'
$prompts = Join-Path $out 'prompts'
New-Item -ItemType Directory -Force $prompts | Out-Null
$lines = Get-Content -LiteralPath (Join-Path $root 'cards\conversation-lines.json') -Raw -Encoding UTF8 | ConvertFrom-Json

function Invoke-Speech([string[]] $a) {
    $ErrorActionPreference = 'Continue'
    $r = & $speech @a 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "speech failed: $($r -join ' ')" }
    $r
}

# 1. What haru hears: the line spoken by Irodori (its own voice), 1 s silence before, 8 s after.
foreach ($l in $lines) {
    $heard = Join-Path $prompts "$($l.id).wav"
    if (Test-Path $heard) { continue }
    $raw = Join-Path $prompts "$($l.id)-raw.wav"
    Invoke-Speech @('tts', 'irodori-tts-v5-mf', '--voice', 'none', '--seed', '3', '-o', $raw, $l.text) | Out-Null
    & $ff -hide_banner -loglevel error -y -f lavfi -t 1 -i 'anullsrc=r=24000:cl=mono' -i $raw -f lavfi -t 8 -i 'anullsrc=r=24000:cl=mono' `
        -filter_complex '[1:a]aresample=24000[q];[0:a][q][2:a]concat=n=3:v=0:a=1' -ar 24000 -ac 1 -c:a pcm_s16le $heard
    Remove-Item $raw
}

# 2. Each setup answers each line.
$results = [ordered]@{}
foreach ($s in $Setups) {
    $name, $cardFile, $type, $temp = $s -split '\|'
    $card = Get-Content -LiteralPath (Join-Path $root $cardFile) -Raw -Encoding UTF8 | ConvertFrom-Json
    $cardArgs = @()
    foreach ($f in 'name','gender','backchannel','relationship','situation') { if ($card.$f) { $cardArgs += @("--$f", $card.$f) } }
    if ($card.other_name) { $cardArgs += @('--other-name', $card.other_name) }
    if ($card.persona) { $cardArgs += @('--persona', ($card.persona -join '')) }
    foreach ($l in $lines) {
        $a = @('talk', "haru-4b:$type", '--language', 'ja', '--seed', $Seed, '--max-seconds', 60,
               '--add-voice', "jarvis=$voice", '--voice', 'jarvis') + $cardArgs
        if ($temp) { $a += @('--temperature', $temp) }
        $a += @('-o', (Join-Path $out "$($l.id)-$name.wav"), (Join-Path $prompts "$($l.id).wav"))
        $r = Invoke-Speech $a
        $text = (($r | Where-Object { $_ -notmatch '^(✓|♪|↓)|Loaded|Fetch|━|\.wav' }) -join ' ').Trim()
        $results["$($l.id)|$name"] = $text
        Write-Host ("{0,-12} {1,-8} {2}" -f $l.id, $name, $text)
    }
}

# 3. results.md: one row per line, one column per setup.
$names = $Setups | ForEach-Object { ($_ -split '\|')[0] }
$md = @('# haru 応答比較（seed ' + $Seed + '）', '', ('| セリフ | ' + ($names -join ' | ') + ' |'), ('|---|' + (($names | ForEach-Object { '---' }) -join '|') + '|'))
foreach ($l in $lines) {
    $row = '| ' + $l.text + ' | ' + (($names | ForEach-Object { ($results["$($l.id)|$_"] -replace '\|', '/') }) -join ' | ') + ' |'
    $md += $row
}
[IO.File]::WriteAllLines((Join-Path $out 'results.md'), $md, (New-Object Text.UTF8Encoding $false))
Write-Host "Wrote $out\results.md"
