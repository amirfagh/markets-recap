# Markets in 30 Seconds - copy the daily videos to the Desktop folder.
#
# Fetches the `videos` branch of github.com/amirfagh/markets-recap (last 7 days) and copies every
# day that is not already on this PC into:
#   <Dest>\english\<date>\   <Dest>\arabic\<date>\   <Dest>\hebrew\<date>\
# Existing day folders are never overwritten or deleted. Safe to run as often as you like.
# Requires Git for Windows (https://git-scm.com/download/win). The first run opens a browser
# window to sign in to GitHub once; after that it is silent.

param(
    [string]$Dest = "C:\Users\Amir\Desktop\intsa30sec"
)

$ErrorActionPreference = "Stop"
$Repo  = "https://github.com/amirfagh/markets-recap.git"
$Cache = Join-Path $env:LOCALAPPDATA "markets30\videos"
$Log   = Join-Path $env:LOCALAPPDATA "markets30\download.log"
New-Item -ItemType Directory -Force -Path (Split-Path $Log) | Out-Null

function Log($msg) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Add-Content -Path $Log -Value $line
    Write-Host $line
}

try {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        throw "Git is not installed. Install Git for Windows from https://git-scm.com/download/win"
    }
    if (-not (Test-Path (Join-Path $Cache ".git"))) {
        New-Item -ItemType Directory -Force -Path (Split-Path $Cache) | Out-Null
        git clone --quiet --depth 1 --branch videos $Repo $Cache
    } else {
        git -C $Cache fetch --quiet --depth 1 origin videos
        git -C $Cache reset --quiet --hard origin/videos
    }

    $langs = @("english", "arabic", "hebrew")
    $new = 0
    Get-ChildItem -Path $Cache -Directory | Where-Object { $_.Name -match '^\d{4}-\d{2}-\d{2}$' } |
        Sort-Object Name | ForEach-Object {
            $day = $_.Name
            foreach ($lang in $langs) {
                $src = Join-Path $_.FullName $lang
                $dst = Join-Path (Join-Path $Dest $lang) $day
                if ((Test-Path $src) -and -not (Test-Path $dst)) {
                    New-Item -ItemType Directory -Force -Path $dst | Out-Null
                    Copy-Item -Path (Join-Path $src "*") -Destination $dst -Recurse
                    $new++
                    Log "copied $lang\$day"
                }
            }
        }
    if ($new -eq 0) { Log "up to date (nothing new)" }
}
catch {
    Log "ERROR: $($_.Exception.Message)"
    exit 1
}
