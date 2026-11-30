# Markets in 30 Seconds - download today's videos to this PC.
#
# Pulls the "daily-videos" branch of amirfagh/markets-recap (replaced every evening with that
# day's videos) and copies each language into its folder. Waits up to 90 minutes for today's
# videos if they are not published yet. Sundays are skipped (no videos).
#
# One-time setup: see docs/WINDOWS_DOWNLOAD.md in the repo.

# ---- settings: edit the folder names to match yours -------------------------------------
$Dest    = "C:\Users\Amir\Desktop\intsa30sec"
$Folders = @{ en = "en"; ar = "ar"; he = "he" }   # language -> folder name inside $Dest
$Repo    = "https://github.com/amirfagh/markets-recap.git"
$WaitMinutes = 90
# ------------------------------------------------------------------------------------------

$ErrorActionPreference = "Stop"
$Sync  = Join-Path $Dest ".sync"
$Log   = Join-Path $Dest "download-log.txt"
$Today = (Get-Date).ToString("yyyy-MM-dd")
function Log($msg) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $msg" | Tee-Object -FilePath $Log -Append }

New-Item -ItemType Directory -Force -Path $Dest | Out-Null
if ((Get-Date).DayOfWeek -eq "Sunday") { Log "Sunday: no videos today."; exit 0 }

if (-not (Test-Path (Join-Path $Sync ".git"))) {
    Log "First run: connecting to GitHub (a browser login may open once)..."
    git clone --depth 1 --branch daily-videos --single-branch $Repo $Sync
    if ($LASTEXITCODE -ne 0) { Log "ERROR: could not clone the repo."; exit 1 }
    (Get-Item $Sync).Attributes += "Hidden"
}

$deadline = (Get-Date).AddMinutes($WaitMinutes)
while ($true) {
    git -C $Sync fetch --quiet --depth 1 origin daily-videos
    if ($LASTEXITCODE -eq 0) {
        git -C $Sync reset --quiet --hard FETCH_HEAD
        $published = (Get-Content (Join-Path $Sync "DATE.txt") -ErrorAction SilentlyContinue | Select-Object -First 1)
        if ($published -eq $Today) { break }
        Log "Videos for $Today not published yet (latest: $published). Checking again in 5 minutes."
    } else {
        Log "Could not reach GitHub. Retrying in 5 minutes."
    }
    if ((Get-Date) -gt $deadline) { Log "Gave up waiting for $Today."; exit 1 }
    Start-Sleep -Seconds 300
}

foreach ($lang in $Folders.Keys) {
    $target = Join-Path $Dest $Folders[$lang]
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    # replace yesterday's files (only the types we deliver; anything else you keep there stays)
    Get-ChildItem $target -File -Include *.mp4, *.png, *.txt -Recurse:$false -ErrorAction SilentlyContinue |
        Where-Object { $_.Extension -in ".mp4", ".png", ".txt" } | Remove-Item -Force
    Copy-Item (Join-Path $Sync "$lang\*") $target -Force
    Log "$lang -> $target ($((Get-ChildItem $target -File).Count) files)"
}
Log "Done: videos for $Today are ready in $Dest"
