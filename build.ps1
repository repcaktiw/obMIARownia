param([string]$PythonPath, [switch]$OneDir)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Get-BuildPythonInfo([string]$Executable) {
    try {
        $probe = "import json, sys, struct; print(json.dumps(dict(major=sys.version_info.major,minor=sys.version_info.minor,bits=struct.calcsize('P')*8,executable=sys.executable)))"
        $info = & $Executable -c $probe 2>$null
        if ($LASTEXITCODE -eq 0) {
            $parsed = $info | ConvertFrom-Json
            if ($parsed.major -eq 3 -and $parsed.minor -ge 11 -and $parsed.minor -le 13 -and $parsed.bits -eq 64) {
                return $parsed
            }
        }
    } catch { } # Missing/broken candidates are skipped; explicit paths fail below.
    return $null
}

if ($PythonPath) {
    $pythonInfo = Get-BuildPythonInfo $PythonPath
    if (-not $pythonInfo) {
        throw 'Wskazany interpreter jest niedostępny lub nieobsługiwany. Wymagany jest Python 3.11-3.13 (64-bit). Podaj właściwy plik python.exe przez -PythonPath.'
    }
} else {
    # Prefer the tested project environment, independent of the activated venv.
    $candidates = @((Join-Path $PSScriptRoot '.venv-obmiarownia/Scripts/python.exe'),
                    (Join-Path $PSScriptRoot '.venv313/Scripts/python.exe'), 'python',
                    (Join-Path $PSScriptRoot '.venv/Scripts/python.exe'))
    $pyenvVersions = Join-Path $env:USERPROFILE '.pyenv/pyenv-win/versions'
    if (Test-Path -LiteralPath $pyenvVersions) {
        $candidates += Get-ChildItem -LiteralPath $pyenvVersions -Directory |
            Where-Object { $_.Name -match '^3\.(11|12|13)\.\d+$' } |
            Sort-Object { [version]$_.Name } -Descending |
            ForEach-Object { Join-Path $_.FullName 'python.exe' }
    }
    $pythonInfo = $null
    foreach ($candidate in $candidates) {
        $pythonInfo = Get-BuildPythonInfo $candidate
        if ($pythonInfo) { break }
    }
    if (-not $pythonInfo -and (Get-Command py -ErrorAction SilentlyContinue)) {
        foreach ($version in @('-3.13', '-3.12', '-3.11')) {
            try {
                $launcherPath = & py $version -c 'import sys; print(sys.executable)' 2>$null
                if ($LASTEXITCODE -eq 0) {
                    $pythonInfo = Get-BuildPythonInfo $launcherPath
                    if ($pythonInfo) { break }
                }
            } catch { }
        }
    }
    if (-not $pythonInfo) {
        throw 'Nie znaleziono Pythona 3.11-3.13 (64-bit). Zainstaluj obsługiwaną wersję i uruchom build.ps1 -PythonPath <ścieżka do python.exe>.'
    }
}
$PythonPath = $pythonInfo.executable
# Keep incompatible old build environments intact and separate by Python version.
$buildVenv = Join-Path $PSScriptRoot ".venv-build-$($pythonInfo.major).$($pythonInfo.minor)"
Write-Host "Python do budowania: $PythonPath (3.$($pythonInfo.minor), 64-bit)"
& $PythonPath -m venv $buildVenv
if ($LASTEXITCODE -ne 0) { throw 'Nie udało się utworzyć środowiska. Wskaż Python 3.11-3.13 przez -PythonPath.' }
$buildPython = Join-Path $buildVenv 'Scripts/python.exe'
& $buildPython -m pip install --only-binary=:all: -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Instalacja zależności nie powiodła się.' }
$testTemp = Join-Path $buildVenv ('pytest-temp-' + [guid]::NewGuid().ToString('N'))
$testCache = Join-Path $buildVenv 'pytest-cache'
& $buildPython -m pytest -q --basetemp $testTemp -o "cache_dir=$testCache"
if ($LASTEXITCODE -ne 0) { throw 'Testy nie przeszły. Przerwano budowanie.' }
if ($OneDir) { $env:OBMIAROWNIA_ONEDIR = '1' } else { $env:OBMIAROWNIA_ONEDIR = '0' }
& $buildPython -m PyInstaller --noconfirm --workpath (Join-Path $buildVenv 'pyinstaller') obMIARownia.spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller zakończył się błędem.' }
Write-Host 'Gotowe: dist/obMIARownia.exe (lub dist/obMIARownia/obMIARownia.exe dla -OneDir).'
