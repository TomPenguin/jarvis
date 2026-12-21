# Card A/B: haru hears a spoken question (samples\prompts\*.wav) and answers; prints what it said.
#   .\ab-card.ps1 [-HaruType q8_0] [-Cards full,short,none] [-Temperature 0.7]
param([string] $HaruType = 'q8_0', [string[]] $Cards = @('full','short','none'), [double] $Temperature = -1, [int] $Seed = 7)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$speech = Join-Path $env:LOCALAPPDATA 'Programs\speech.cpp\current\speech.exe'
$ff = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter ffmpeg.exe | Select-Object -First 1).FullName
$card = Get-Content -LiteralPath (Join-Path $root 'character-card.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$voice = Join-Path $root 'voice\jarvis-ref-24k.wav'
$out = Join-Path $root "samples\ab-card-$HaruType"
New-Item -ItemType Directory -Force $out | Out-Null

$variants = @{
    'full'  = @('--name', $card.name, '--gender', $card.gender, '--backchannel', $card.backchannel,
                '--other-name', $card.other_name, '--relationship', $card.relationship,
                '--situation', $card.situation, '--persona', ($card.persona -join ''))
    'short' = @('--name', $card.name, '--gender', $card.gender, '--other-name', $card.other_name,
                '--persona', 'ジャービスは家に住む執事のAIで、丁寧語で落ち着いて話す。')
    'none'  = @()
}

foreach ($q in Get-ChildItem (Join-Path $root 'samples\prompts') -Filter 'q*.wav') {
    # 1 s silence, the question, 8 s silence, at 24 kHz mono.
    $heard = Join-Path $out ('_heard-' + $q.Name)
    & $ff -hide_banner -loglevel error -y -f lavfi -t 1 -i anullsrc=r=24000:cl=mono -i $q.FullName -f lavfi -t 8 -i anullsrc=r=24000:cl=mono `
        -filter_complex '[1:a]aresample=24000,pan=mono|c0=c0[q];[0:a][q][2:a]concat=n=3:v=0:a=1' -ar 24000 -ac 1 -c:a pcm_s16le $heard
    foreach ($c in $Cards) {
        $argv = @('talk', "haru-4b:$HaruType", '--language', 'ja', '--seed', $Seed, '--max-seconds', 60,
                  '--add-voice', "jarvis=$voice", '--voice', 'jarvis') + $variants[$c]
        if ($Temperature -ge 0) { $argv += @('--temperature', $Temperature) }
        $argv += @('-o', (Join-Path $out ("{0}-{1}.wav" -f $q.BaseName, $c)), $heard)
        Write-Host ("== {0} / {1}" -f $q.BaseName, $c)
        & $speech @argv
    }
}
