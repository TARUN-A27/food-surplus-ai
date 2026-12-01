<#
.SYNOPSIS
  Runs the whole of sur+ on this computer: the app, its SQLite database, the photo model (CLIP),
  the voice model (Whisper) and the text model (Ollama). Nothing leaves the computer.

.DESCRIPTION
  The offline demo: no sign-in, a role menu, synthetic sample data. Close the window to stop it.

.PARAMETER Phone
  Also serve over https on this computer's Wi-Fi address, so a driver's phone can share its GPS
  (a browser gives a location only to https pages and to localhost). The certificate is made here
  and signed by nobody, so a phone shows a warning once: accept it.

.PARAMETER Rebuild
  Replace data\app.db with fresh sample data first.

.PARAMETER Port
  The port to serve on. Default 8501.

.EXAMPLE
  .\run-local.ps1
  .\run-local.ps1 -Phone
#>
param(
    [switch]$Phone,
    [switch]$Rebuild,
    [int]$Port = 8501
)

Set-Location -LiteralPath $PSScriptRoot

function Say([string]$Text) { Write-Host "[sur+] $Text" -ForegroundColor Cyan }
function Warn([string]$Text) { Write-Host "[sur+] $Text" -ForegroundColor Yellow }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is not installed. Install it first: winget install astral-sh.uv'
}
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    throw "Port $Port is busy. Is sur+ already running? Close that window, or use -Port 8502."
}

# Local means local: the database is a file here, the models run here, and nobody signs in.
foreach ($name in 'FOOD_DB', 'FOOD_AUTH', 'FOOD_MODEL_URL', 'FOOD_MODEL_TOKEN') {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}

# 1. The database: data\app.db, made on the first run and kept after that.
if ($Rebuild -or -not (Test-Path 'data\app.db')) {
    Say 'Making data\app.db with the sample data...'
    uv run --frozen python -m store.db | Out-Null
} else {
    uv run --frozen python -m store.db --upgrade | Out-Null  # keeps its rows; nothing to do if current
    if ($LASTEXITCODE -ne 0) {
        Warn 'data\app.db is too old to upgrade. Start again with -Rebuild (it replaces the sample data).'
    }
}

# 2. The text model, on Ollama: the one the app was built for, else any that is installed.
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollama) {
    $installed = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (Test-Path $installed) { $ollama = $installed }
}
function Get-OllamaModels {
    try {
        # The comma keeps a list of one model a list: PowerShell would otherwise hand back a string.
        return , @((Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3).models | ForEach-Object { $_.name })
    } catch {
        return $null
    }
}
$models = Get-OllamaModels
if ($null -eq $models -and $ollama) {
    Say 'Starting Ollama...'
    Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden
    for ($i = 0; $i -lt 20 -and $null -eq $models; $i++) {
        Start-Sleep -Seconds 1
        $models = Get-OllamaModels
    }
}
$wanted = 'qwen3:4b-instruct-2507-q4_K_M'
if ($models -contains $wanted) {
    $env:FOOD_TEXT_MODEL = $wanted
} elseif ($models -and $models.Count -gt 0) {
    $env:FOOD_TEXT_MODEL = $models[0]
    Say "The text model $wanted is not installed; using $($models[0])."
} else {
    $env:FOOD_TEXT_MODEL = 'off'
    Warn 'No Ollama model found: typed messages are read by the word rules alone.'
}

# Put the text model in memory now and keep it there for half an hour: the first message or
# spoken list otherwise waits for it to load, and may give up.
if ($env:FOOD_TEXT_MODEL -ne 'off') {
    Start-Job -ScriptBlock {
        $body = @{ model = $using:env:FOOD_TEXT_MODEL; prompt = ''; keep_alive = '30m' } | ConvertTo-Json
        try { Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/generate' -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 180 | Out-Null } catch { }
    } | Out-Null
}

# 3. https for a phone's GPS: a certificate made here for localhost and this computer's address.
$scheme = 'http'
$serve = @()
$addresses = @()
if ($Phone) {
    $scheme = 'https'
    $addresses = @(
        Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object {
                $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and
                $_.InterfaceAlias -notmatch 'vEthernet|WSL|Hyper-V|Loopback|VirtualBox|VMware'
            } | ForEach-Object { $_.IPAddress }
    )
    $openssl = (Get-Command openssl -ErrorAction SilentlyContinue).Source
    if (-not $openssl -and (Test-Path 'C:\Program Files\Git\usr\bin\openssl.exe')) {
        $openssl = 'C:\Program Files\Git\usr\bin\openssl.exe'
    }
    if (-not $openssl) { throw 'openssl was not found. It comes with Git for Windows.' }
    $folder = Join-Path $env:USERPROFILE '.sur-plus-https'
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $cert = Join-Path $folder 'cert.pem'
    $key = Join-Path $folder 'key.pem'
    $stale = -not ((Test-Path $cert) -and (Test-Path $key))
    if (-not $stale) {
        $known = (& $openssl x509 -in $cert -noout -ext subjectAltName) -join ' '
        foreach ($address in $addresses) {
            if ($known -notmatch [regex]::Escape($address)) { $stale = $true }
        }
    }
    if ($stale) {
        Say "Making the https certificate for localhost and $($addresses -join ', ')..."
        $names = (@('DNS:localhost', 'IP:127.0.0.1') + ($addresses | ForEach-Object { "IP:$_" })) -join ','
        & $openssl req -x509 -newkey rsa:2048 -nodes -keyout $key -out $cert -days 365 `
            -subj '/CN=sur-plus-local' -addext "subjectAltName=$names" 2>$null
        if (-not (Test-Path $cert)) { throw 'The certificate could not be made.' }
    }
    $serve = @('--server.address', '0.0.0.0', '--server.sslCertFile', $cert, '--server.sslKeyFile', $key)
}

# 4. Go. The models load in the background as the first page opens.
Say "sur+ is starting: $scheme`://localhost:$Port"
foreach ($address in $addresses) {
    Say "A phone on the same Wi-Fi: $scheme`://${address}:$Port (accept the certificate warning once)"
}
if ($Phone) {
    Warn 'If Windows asks about the firewall, allow Python on private networks, or a phone cannot connect.'
    Warn 'There is no sign-in here: anyone on this Wi-Fi can open sur+ and act as anyone. Use a network you trust.'
}
Say 'The photo and voice models are loading in the background; the first photo or recording is quick after about two minutes.'
Say 'Close this window to stop sur+.'
$env:FOOD_WARM_MODELS = '1'
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = 'false'
Start-Job -ScriptBlock { Start-Sleep -Seconds 6; Start-Process "$using:scheme`://localhost:$using:Port" } | Out-Null
uv run --frozen --extra photo --extra voice streamlit run app.py --server.port $Port --server.headless true @serve
