# ============================================================
#  KrishiMitra — Patch API URL into all HTML files
#  Run after deploy.ps1 completes.
#
#  Usage:
#    .\deploy\update_api_url.ps1
#    OR if passing URL manually:
#    .\deploy\update_api_url.ps1 -ApiUrl "https://your-app.azurecontainerapps.io"
# ============================================================

param(
    [string]$ApiUrl = ""
)

$ROOT = Resolve-Path (Join-Path $PSScriptRoot "..")
$UrlFile = Join-Path $PSScriptRoot "deployed_api_url.txt"

# Auto-read URL from deploy.ps1 output file if not passed
if (-not $ApiUrl) {
    if (Test-Path $UrlFile) {
        $ApiUrl = (Get-Content $UrlFile).Trim()
        Write-Host "[INFO] Using URL from deployed_api_url.txt: $ApiUrl" -ForegroundColor Cyan
    } else {
        Write-Error "No API URL found. Run deploy.ps1 first, or pass -ApiUrl 'https://...'"
        exit 1
    }
}

$ApiUrl = $ApiUrl.TrimEnd("/")

$htmlFiles = @(
    "index.html", "about.html", "service.html",
    "contact.html", "testimonial.html"
)

$patched = 0
foreach ($file in $htmlFiles) {
    $path = Join-Path $ROOT $file
    if (-not (Test-Path $path)) { continue }

    $content = Get-Content $path -Raw -Encoding UTF8

    # Replace localhost:8000 OR any previous container apps URL
    $newContent = $content `
        -replace "window\.KRISHIMITRA_API_BASE\s*=\s*'[^']+'",
                 "window.KRISHIMITRA_API_BASE = '$ApiUrl'"

    if ($newContent -ne $content) {
        Set-Content -Path $path -Value $newContent -Encoding UTF8
        Write-Host "  ✅ Patched: $file" -ForegroundColor Green
        $patched++
    } else {
        Write-Host "  ⏭️  Skipped (no change needed): $file" -ForegroundColor Gray
    }
}

Write-Host ""
Write-Host "Patched $patched / $($htmlFiles.Count) HTML files." -ForegroundColor Cyan
Write-Host "API URL is now: $ApiUrl" -ForegroundColor White
Write-Host ""
Write-Host "Test your deployment:" -ForegroundColor Yellow
Write-Host "  curl $ApiUrl/api/health" -ForegroundColor White
