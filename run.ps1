param(
    [ValidateSet('cli','gui','test','demo','verify','server','client')][string]$Task = 'gui',
    [string]$Python = '',
    [string]$ServerHost = '127.0.0.1',
    [int]$Port = 8765,
    [ValidateSet('black','white')][string]$Seat = 'black',
    [ValidateSet('cli','gui')][string]$ClientUi = 'gui'
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
Push-Location $PSScriptRoot
try {
if (-not $Python) {
    $candidates = @()
    $pathPython = Get-Command python -ErrorAction SilentlyContinue
    if ($pathPython) { $candidates += $pathPython.Source }
    $candidates += @(
        (Join-Path $env:USERPROFILE 'miniconda3\python.exe'),
        'D:\Soft\MiniConda\python.exe',
        (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
    )
    $needsGui = $Task -eq 'gui' -or ($Task -eq 'client' -and $ClientUi -eq 'gui')
    foreach ($candidate in $candidates) {
        if (-not (Test-Path -LiteralPath $candidate)) { continue }
        try {
            $probeCode = 'import sys; assert sys.version_info >= (3,9); import chess_platform, sqlite3'
            if ($needsGui) { $probeCode += '; import tkinter as t; r=t.Tk(); r.withdraw(); r.destroy()' }
            $probe = & $candidate -B -c $probeCode 2>&1
            if ($LASTEXITCODE -ne 0) { continue }
        } catch { continue }
        $Python = $candidate
        break
    }
    if (-not $Python) { throw 'Python 3.9+ with SQLite not found. GUI requires working Tk. Use -Python <path>.' }
}
    switch ($Task) {
        'cli' { & $Python -B main.py --ui cli }
        'gui' { & $Python -B main.py --ui gui }
        'test' { & $Python -B -m unittest discover -s tests -v }
        'demo' { & $Python -B main.py --script samples/demo_commands.txt --data-dir local_saves/demo_accounts --ai-seed 24 }
        'verify' { & $Python -B tools/verify_submission.py }
        'server' { & $Python -B main.py --server --host $ServerHost --port $Port }
        'client' { & $Python -B main.py --connect ('{0}:{1}' -f $ServerHost,$Port) --seat $Seat --ui $ClientUi }
    }
    if ($LASTEXITCODE -ne 0) { throw 'Program exited with an error.' }
} finally { Pop-Location }
