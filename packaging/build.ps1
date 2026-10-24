# Builds dist\MingoSetup.exe on a Windows machine.
# Requirements: Python 3.12 (64-bit) and Inno Setup 6 installed.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pytest -q

# llama.cpp CPU engine (llama-server.exe + DLLs) from the official releases.
$bin = Join-Path $root "build\bin"
if (-not (Test-Path (Join-Path $bin "llama-server.exe"))) {
    New-Item -ItemType Directory -Force $bin | Out-Null
    $headers = @{ "User-Agent" = "mingo-build" }
    if ($env:GITHUB_TOKEN) { $headers["Authorization"] = "Bearer $env:GITHUB_TOKEN" }
    $release = Invoke-RestMethod "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest" -Headers $headers
    $asset = $release.assets | Where-Object { $_.name -match "bin-win-cpu-x64\.zip$" } | Select-Object -First 1
    if (-not $asset) { $asset = $release.assets | Where-Object { $_.name -match "bin-win-avx2-x64\.zip$" } | Select-Object -First 1 }
    if (-not $asset) { throw "llama.cpp Windows CPU build not found in release $($release.tag_name)" }
    $zip = Join-Path $env:TEMP $asset.name
    Invoke-WebRequest $asset.browser_download_url -OutFile $zip
    $tmp = Join-Path $env:TEMP "llama-extract"
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
    Expand-Archive $zip $tmp
    Get-ChildItem $tmp -Recurse -Include "llama-server.exe", "*.dll" | Copy-Item -Destination $bin
    Set-Content (Join-Path $bin "LLAMA_CPP_VERSION.txt") $release.tag_name
}

python -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging\mingo.spec

$version = (python -c "import mingo; print(mingo.__version__)").Trim()
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found: install it from https://jrsoftware.org/isdl.php" }
& $iscc "/DAppVersion=$version" packaging\mingo.iss
Write-Host "Done: dist\MingoSetup.exe"
