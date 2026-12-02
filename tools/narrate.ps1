param([string]$VoiceDirectory = '')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $VoiceDirectory) { $VoiceDirectory = Join-Path $projectRoot 'docs\build\voices' }
New-Item -ItemType Directory -Path $VoiceDirectory -Force | Out-Null
$chapters = Get-Content -LiteralPath (Join-Path $projectRoot 'media\demo_chapters.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$voice = New-Object -ComObject SAPI.SpVoice
$selected = $voice.GetVoices() | Where-Object { $_.GetDescription() -like '*Huihui*' } | Select-Object -First 1
if (-not $selected) { throw 'Microsoft Huihui offline voice not found.' }
$voice.Voice = $selected
for ($i = 0; $i -lt $chapters.Count; $i++) {
    $stream = New-Object -ComObject SAPI.SpFileStream
    $stream.Open((Join-Path $VoiceDirectory ('chapter_{0}.wav' -f ($i+1))), 3, $false)
    $voice.AudioOutputStream = $stream
    [void]$voice.Speak($chapters[$i].speech)
    $stream.Close()
}
Write-Output $VoiceDirectory
