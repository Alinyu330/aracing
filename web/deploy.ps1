param(
    [string]$Version = "0.8.0",
    [string]$Bucket = "aracing-releases",
    [string]$Site = "https://aracing.formatforge.asia",
    [string]$TokenFile = "$env:USERPROFILE\.aracing\upload-token.txt"
)

$ErrorActionPreference = "Stop"
$webRoot = $PSScriptRoot
$repoRoot = Split-Path -Parent $webRoot
$dist = Join-Path $repoRoot "dist"

$files = @(
    @{
        Path = Join-Path $dist "ARacing-$Version-win64-setup.exe"
        Key  = "v$Version/ARacing-$Version-win64-setup.exe"
        Type = "application/x-msdownload"
    },
    @{
        Path = Join-Path $dist "ARacing-$Version-win64-portable.zip"
        Key  = "v$Version/ARacing-$Version-win64-portable.zip"
        Type = "application/zip"
    },
    @{
        Path = Join-Path $dist "ARacing-Companion-$Version.apk"
        Key  = "v$Version/ARacing-Companion-$Version.apk"
        Type = "application/vnd.android.package-archive"
    },
    @{
        Path = Join-Path $dist "SHA256SUMS.txt"
        Key  = "v$Version/SHA256SUMS.txt"
        Type = "text/plain; charset=utf-8"
    }
)

foreach ($file in $files) {
    if (-not (Test-Path $file.Path)) {
        throw "Missing file: $($file.Path). Build the release first."
    }
}
if (-not (Test-Path $TokenFile)) {
    throw "Missing upload token: $TokenFile. Create one and run 'npx wrangler secret put UPLOAD_TOKEN' once."
}
$token = (Get-Content $TokenFile -Raw).Trim()

Write-Output "== Cloudflare auth =="
& npx --yes wrangler whoami
if ($LASTEXITCODE -ne 0) {
    throw "Wrangler is not logged in. Run 'npx wrangler login' first."
}

Write-Output "== R2 bucket =="
& npx --yes wrangler r2 bucket create $Bucket
if ($LASTEXITCODE -ne 0) { Write-Output "Bucket may already exist; continuing." }

Write-Output "== Deploy Worker + static assets =="
Push-Location $webRoot
try {
    & npx --yes wrangler deploy --config wrangler.jsonc
    if ($LASTEXITCODE -ne 0) { throw "wrangler deploy failed" }
} finally {
    Pop-Location
}

Write-Output "== Upload release assets via $Site/admin/upload =="
foreach ($file in $files) {
    $encodedType = [uri]::EscapeDataString($file.Type)
    $uri = "$Site/admin/upload?key=$($file.Key)&type=$encodedType"
    $sizeMb = [math]::Round((Get-Item $file.Path).Length / 1MB, 1)
    Write-Output "Uploading $($file.Key) ($sizeMb MB) ..."
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $response = curl.exe -sS --ssl-no-revoke -m 1800 `
        -H "Expect:" `
        -H "Authorization: Bearer $token" `
        -T $file.Path `
        $uri
    if ($LASTEXITCODE -ne 0) { throw "upload failed: $($file.Key)" }
    $sw.Stop()
    Write-Output ("  {0}  ({1:n1}s)" -f $response, $sw.Elapsed.TotalSeconds)
    if ($response -notmatch '"ok":true') { throw "upload rejected: $response" }
}

Write-Output ""
Write-Output "Done: $Site"
Write-Output "Verify: curl.exe -I $Site/download/setup"
