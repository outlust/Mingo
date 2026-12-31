# Builds dist\MingoSetup.exe on a Windows machine.
# Requirements: Python 3.12 (64-bit) and Inno Setup 6 installed.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed ($LASTEXITCODE)" }
python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "dependency installation failed ($LASTEXITCODE)" }
python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "tests failed ($LASTEXITCODE): installer will not be built" }

# llama.cpp CPU engine (llama-server.exe + DLLs) from the official releases.
$bin = Join-Path $root "build\bin"
if (-not (Test-Path (Join-Path $bin "llama-server.exe"))) {
    New-Item -ItemType Directory -Force $bin | Out-Null
    $headers = @{ "User-Agent" = "mingo-build" }
    if ($env:GITHUB_TOKEN) { $headers["Authorization"] = "Bearer $env:GITHUB_TOKEN" }
    # Binary builds are published as pre-releases, which /releases/latest skips: scan the recent ones.
    $releases = Invoke-RestMethod "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=30" -Headers $headers
    $release = $null; $asset = $null
    foreach ($r in $releases) {
        $asset = $r.assets | Where-Object { $_.name -match "-bin-win-cpu-x64\.zip$" } | Select-Object -First 1
        if ($asset) { $release = $r; break }
    }
    if (-not $asset) { throw "llama.cpp Windows CPU build not found in the last 30 releases" }
    Write-Host "Using llama.cpp $($release.tag_name): $($asset.name)"
    $zip = Join-Path $env:TEMP $asset.name
    Invoke-WebRequest $asset.browser_download_url -OutFile $zip
    $tmp = Join-Path $env:TEMP "llama-extract"
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
    Expand-Archive $zip $tmp
    Get-ChildItem $tmp -Recurse -Include "llama-server.exe", "*.dll" | Copy-Item -Destination $bin
    Set-Content (Join-Path $bin "LLAMA_CPP_VERSION.txt") $release.tag_name
}

# whisper.cpp engine (whisper-server.exe) for offline voice, kept in its own folder.
$whisperBin = Join-Path $bin "whisper"
if (-not (Test-Path (Join-Path $whisperBin "whisper-server.exe"))) {
    New-Item -ItemType Directory -Force $whisperBin | Out-Null
    $headers = @{ "User-Agent" = "mingo-build" }
    if ($env:GITHUB_TOKEN) { $headers["Authorization"] = "Bearer $env:GITHUB_TOKEN" }
    $releases = Invoke-RestMethod "https://api.github.com/repos/ggml-org/whisper.cpp/releases?per_page=30" -Headers $headers
    $wrelease = $null; $wasset = $null
    foreach ($r in $releases) {
        $wasset = $r.assets | Where-Object { $_.name -eq "whisper-bin-x64.zip" } | Select-Object -First 1
        if ($wasset) { $wrelease = $r; break }
    }
    if (-not $wasset) { throw "whisper.cpp Windows build not found in the last 30 releases" }
    Write-Host "Using whisper.cpp $($wrelease.tag_name): $($wasset.name)"
    $wzip = Join-Path $env:TEMP $wasset.name
    Invoke-WebRequest $wasset.browser_download_url -OutFile $wzip
    $wtmp = Join-Path $env:TEMP "whisper-extract"
    Remove-Item -Recurse -Force $wtmp -ErrorAction SilentlyContinue
    Expand-Archive $wzip $wtmp
    $server = Get-ChildItem $wtmp -Recurse -Filter "whisper-server.exe" | Select-Object -First 1
    if (-not $server) { throw "whisper-server.exe missing from $($wasset.name)" }
    Get-ChildItem $server.DirectoryName -Filter "*.dll" | Copy-Item -Destination $whisperBin
    Copy-Item $server.FullName $whisperBin
    Set-Content (Join-Path $whisperBin "WHISPER_CPP_VERSION.txt") $wrelease.tag_name
}

# eSpeak NG: from the written words to their sounds, for the voice that reads replies aloud (the voice itself is
# downloaded by Mingo). It is GPL-3: a program of its own, with its licences and the address of its source beside it.
$espeakBin = Join-Path $bin "espeak"
if (-not (Test-Path (Join-Path $espeakBin "espeak-ng.exe"))) {
    $msi = Join-Path $env:TEMP "espeak-ng-1.52.0.msi"
    Invoke-WebRequest "https://github.com/espeak-ng/espeak-ng/releases/download/1.52.0/espeak-ng.msi" -OutFile $msi
    if ((Get-FileHash $msi -Algorithm SHA256).Hash -ne "7f673c709ea5dd579d3b5ebb98688cc575328a6ab7438d2bc405b88cedaeafb9") {
        throw "espeak-ng.msi is not the one chosen for Mingo"
    }
    $etmp = Join-Path $env:TEMP "espeak-extract"
    Remove-Item -Recurse -Force $etmp -ErrorAction SilentlyContinue
    # /a unpacks it, nothing is installed
    $unpack = Start-Process msiexec.exe -ArgumentList "/a `"$msi`" /qn TARGETDIR=`"$etmp`"" -Wait -PassThru
    if ($unpack.ExitCode -ne 0) { throw "espeak-ng.msi could not be unpacked ($($unpack.ExitCode))" }
    $espeakData = Join-Path $espeakBin "espeak-ng-data"
    New-Item -ItemType Directory -Force $espeakData | Out-Null
    foreach ($name in "COPYING", "COPYING.APACHE", "COPYING.BSD2", "COPYING.UCD") {
        Invoke-WebRequest "https://raw.githubusercontent.com/espeak-ng/espeak-ng/1.52.0/$name" -OutFile (Join-Path $espeakBin $name)
    }
    Set-Content (Join-Path $espeakBin "SOURCE.txt") "eSpeak NG 1.52.0, GPL-3.0-or-later (COPYING). Its source code: https://github.com/espeak-ng/espeak-ng/tree/1.52.0"
    # Italian, and English for the words that it takes for English ("Google"): 2 MB instead of 25
    foreach ($name in "phondata", "phonindex", "phontab", "intonations", "it_dict", "en_dict", "lang", "voices") {
        Copy-Item (Join-Path $etmp "eSpeak NG\espeak-ng-data\$name") $espeakData -Recurse
    }
    Copy-Item (Join-Path $etmp "eSpeak NG\libespeak-ng.dll") $espeakBin
    Copy-Item (Join-Path $etmp "eSpeak NG\espeak-ng.exe") $espeakBin
}

# The Visual C++ runtime beside each engine: on a PC that never had it (a new Windows) they do not start without.
foreach ($folder in $bin, $whisperBin, $espeakBin) {
    foreach ($name in "msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll") {
        Copy-Item (Join-Path $env:WINDIR "System32\$name") $folder -Force
    }
}

# Google OAuth client (Desktop app) from the GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET repository secrets.
$clientFile = Join-Path $root "mingo\google_client.json"
if ($env:GOOGLE_CLIENT_ID) {
    @{ client_id = $env:GOOGLE_CLIENT_ID; client_secret = $env:GOOGLE_CLIENT_SECRET } | ConvertTo-Json | Set-Content -Encoding utf8 $clientFile
    Write-Host "Google Drive: enabled"
} else {
    Write-Host "Google Drive: no GOOGLE_CLIENT_ID secret, building without Drive"
}
# Microsoft app (public client: only its id) from the MICROSOFT_CLIENT_ID repository secret: the Outlook calendar.
$msFile = Join-Path $root "mingo\microsoft_client.json"
if ($env:MICROSOFT_CLIENT_ID) {
    @{ client_id = $env:MICROSOFT_CLIENT_ID } | ConvertTo-Json | Set-Content -Encoding utf8 $msFile
    Write-Host "Outlook calendar: enabled"
} else {
    Write-Host "Outlook calendar: no MICROSOFT_CLIENT_ID secret, building without it"
}

# PyInstaller's own launcher, compiled here instead of the prebuilt one: antivirus programs know the prebuilt
# launcher from other programs and often flag anything built with it ("Wacatac"); one compiled for Mingo is new
# to them. If the compiler is missing, the prebuilt launcher is kept (Mingo still works).
$pyiVersion = (python -c "import PyInstaller; print(PyInstaller.__version__)").Trim()
if ($LASTEXITCODE -ne 0) { throw "could not read PyInstaller version" }
$env:PYINSTALLER_COMPILE_BOOTLOADER = "1"
python -m pip install --force-reinstall --no-deps --no-binary pyinstaller "pyinstaller==$pyiVersion"
if ($LASTEXITCODE -ne 0) {
    Write-Warning "own PyInstaller launcher not compiled: using the prebuilt one"
    python -m pip install --force-reinstall --no-deps "pyinstaller==$pyiVersion"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller installation failed ($LASTEXITCODE)" }
} else {
    Write-Host "PyInstaller $pyiVersion with a launcher compiled for Mingo"
}
Remove-Item Env:PYINSTALLER_COMPILE_BOOTLOADER

python -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging\mingo.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed ($LASTEXITCODE)" }

$version = (python -c "import mingo; print(mingo.__version__)").Trim()
if ($LASTEXITCODE -ne 0) { throw "could not read Mingo version" }
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found: install it from https://jrsoftware.org/isdl.php" }
& $iscc "/DAppVersion=$version" packaging\mingo.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed ($LASTEXITCODE)" }
if (-not (Test-Path "dist\MingoSetup.exe")) { throw "MingoSetup.exe was not created" }
Write-Host "Done: dist\MingoSetup.exe"
