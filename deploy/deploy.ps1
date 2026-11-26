# ============================================================
#  KrishiMitra 2.0 — Azure Deployment Script (PowerShell)
#  Deploys the FastAPI backend to Azure Container Apps
#
#  Prerequisites (install once):
#    winget install Microsoft.AzureCLI
#    az login
#
#  Run:
#    .\deploy\deploy.ps1
#
#  What this creates (all scale-to-zero, $0 when idle):
#    - Azure Container Registry (Basic ~$5/mo) for Docker image
#    - Azure Container Apps Environment (Consumption plan)
#    - Azure Container App  (min-replicas=0, pay only on use)
#    - Uploads your DuckDB file to Azure Blob Storage
# ============================================================

param(
    [string]$ResourceGroup  = "krishimitra-rg",
    [string]$Location       = "eastus",
    [string]$AcrName        = "krishimitraacr",        # must be globally unique, lowercase
    [string]$AppEnvName     = "krishimitra-env",
    [string]$AppName        = "krishimitra-api",
    [string]$StorageAccount = "kmdata261126753",        # override if unavailable in another Azure subscription
    [string]$ContainerName  = "krishidata"
)

$azCommand = Get-Command az -ErrorAction SilentlyContinue
if (-not $azCommand) {
    $azDirectory = Join-Path $env:ProgramFiles "Microsoft SDKs\Azure\CLI2\wbin"
    if (Test-Path (Join-Path $azDirectory "az.cmd")) {
        $env:PATH = "$azDirectory;$env:PATH"
        $azCommand = Get-Command az -ErrorAction SilentlyContinue
    }
}
if (-not $azCommand) {
    Write-Error "Azure CLI is required. Install it with 'winget install Microsoft.AzureCLI', then open a new PowerShell window."
    exit 1
}

$env:PYTHONIOENCODING = "utf-8"

az account show --query id --output tsv 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Azure CLI is not logged in. Run 'az login' and select the intended subscription."
    exit 1
}

# ── Load .env ────────────────────────────────────────────────────────────────
$envFile = Join-Path $PSScriptRoot "..\\.env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match "^\s*([^#][^=]+?)=(.*)$") {
            $k = $matches[1].Trim()
            $v = $matches[2].Trim()
            if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
                $v = $v.Substring(1, $v.Length - 2)
            }
            [System.Environment]::SetEnvironmentVariable($k, $v)
        }
    }
    Write-Host "[.env] Loaded environment variables" -ForegroundColor Green
} else {
    Write-Error ".env file not found. Copy .env.example to .env and fill in your values."
    exit 1
}

$AZURE_OPENAI_ENDPOINT     = $env:AZURE_OPENAI_ENDPOINT
$AZURE_OPENAI_KEY          = $env:AZURE_OPENAI_KEY
$AZURE_OPENAI_DEPLOYMENT   = if ($env:AZURE_OPENAI_DEPLOYMENT) { $env:AZURE_OPENAI_DEPLOYMENT } else { "gpt-4.1-mini" }
$CORS_ORIGIN               = if ($env:CORS_ORIGIN) { $env:CORS_ORIGIN } else { "*" }
$CALLBACK_TO_EMAIL         = if ($env:CALLBACK_TO_EMAIL) { $env:CALLBACK_TO_EMAIL } else { "" }
$GOOGLE_SCRIPT_WEBHOOK_URL = $env:GOOGLE_SCRIPT_WEBHOOK_URL
$GOOGLE_SCRIPT_SECRET      = $env:GOOGLE_SCRIPT_SECRET
$ADMIN_API_KEY             = $env:ADMIN_API_KEY

if (-not $AZURE_OPENAI_ENDPOINT -or -not $AZURE_OPENAI_KEY) {
    Write-Error "AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_KEY must be set in .env"
    exit 1
}

$ROOT = Resolve-Path (Join-Path $PSScriptRoot "..")
$DB_PATH = Join-Path $ROOT "data\gold\krishimitra.duckdb"
if (-not (Test-Path $DB_PATH)) {
    Write-Error "Database not found at $DB_PATH. Run scripts\ingest.py before deploying."
    exit 1
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  KrishiMitra — Azure Deployment" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Resource Group : $ResourceGroup"
Write-Host "  Location       : $Location"
Write-Host "  ACR Name       : $AcrName"
Write-Host "  App Name       : $AppName"
Write-Host ""

# ── 1. Create Resource Group ─────────────────────────────────────────────────
Write-Host "[1/7] Creating resource group..." -ForegroundColor Yellow
az group create --name $ResourceGroup --location $Location --output none
Write-Host "      ✅ Resource group ready" -ForegroundColor Green

# ── 2. Create Azure Container Registry ───────────────────────────────────────
Write-Host "[2/7] Creating Azure Container Registry (Basic tier)..." -ForegroundColor Yellow
az acr create `
    --resource-group $ResourceGroup `
    --name $AcrName `
    --sku Basic `
    --admin-enabled true `
    --output none
Write-Host "      ✅ ACR ready: $AcrName.azurecr.io" -ForegroundColor Green

# ── 3. Build & push Docker image via ACR Tasks (no local Docker needed) ──────
Write-Host "[3/7] Building & pushing Docker image via ACR Tasks..." -ForegroundColor Yellow
Write-Host "      (This builds in Azure cloud; no local Docker Desktop required)"

az acr build `
    --registry $AcrName `
    --image "krishimitra-api:latest" `
    --file (Join-Path $ROOT "api\Dockerfile") `
    --no-logs `
    --output none `
    $ROOT
if ($LASTEXITCODE -ne 0) {
    Write-Error "ACR image build failed."
    exit $LASTEXITCODE
}

$BUILD_ID = az acr task list-runs `
    --registry $AcrName `
    --top 1 `
    --query "[0].runId" `
    --output tsv
if ($LASTEXITCODE -ne 0 -or -not $BUILD_ID) {
    Write-Error "Could not retrieve the ACR build run ID."
    exit 1
}

$BUILD_STATUS = "Queued"
$BUILD_WAIT = 0
while ($BUILD_STATUS -in @("Queued", "Started", "Running") -and $BUILD_WAIT -lt 1800) {
    Start-Sleep -Seconds 10
    $BUILD_STATUS = az acr task show-run `
        --registry $AcrName `
        --run-id $BUILD_ID `
        --query status `
        --output tsv
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Could not read ACR build status for $BUILD_ID."
        exit $LASTEXITCODE
    }
    $BUILD_WAIT += 10
}
if ($BUILD_STATUS -ne "Succeeded") {
    Write-Error "ACR image build $BUILD_ID ended with status $BUILD_STATUS."
    exit 1
}

Write-Host "      ✅ Image pushed to $AcrName.azurecr.io/krishimitra-api:latest" -ForegroundColor Green

# ── 4. Upload DuckDB to Blob Storage ─────────────────────────────────────────
Write-Host "[4/7] Uploading DuckDB to Azure Blob Storage..." -ForegroundColor Yellow

az storage account create `
    --name $StorageAccount `
    --resource-group $ResourceGroup `
    --location $Location `
    --sku Standard_LRS `
    --kind StorageV2 `
    --output none
if ($LASTEXITCODE -ne 0) {
    Write-Error "Storage account creation failed. Choose an available name with -StorageAccount."
    exit $LASTEXITCODE
}

$STORAGE_KEY = az storage account keys list `
    --account-name $StorageAccount `
    --resource-group $ResourceGroup `
    --query "[0].value" --output tsv
if ($LASTEXITCODE -ne 0 -or -not $STORAGE_KEY) {
    Write-Error "Could not retrieve the storage account key."
    exit 1
}

az storage container create `
    --name $ContainerName `
    --account-name $StorageAccount `
    --account-key $STORAGE_KEY `
    --output none
if ($LASTEXITCODE -ne 0) {
    Write-Error "Could not create the storage container."
    exit $LASTEXITCODE
}

az storage blob upload `
    --account-name $StorageAccount `
    --account-key $STORAGE_KEY `
    --container-name $ContainerName `
    --name "krishimitra.duckdb" `
    --file $DB_PATH `
    --overwrite `
    --output none
if ($LASTEXITCODE -ne 0) {
    Write-Error "Could not upload the DuckDB file to Blob Storage."
    exit $LASTEXITCODE
}
Write-Host "      ✅ DuckDB uploaded to Blob Storage" -ForegroundColor Green

# ── 5. Create Container Apps Environment ─────────────────────────────────────
Write-Host "[5/7] Creating Container Apps Environment..." -ForegroundColor Yellow
az containerapp env create `
    --name $AppEnvName `
    --resource-group $ResourceGroup `
    --location $Location `
    --output none
Write-Host "      ✅ Environment ready" -ForegroundColor Green

# ── 6. Deploy Container App ───────────────────────────────────────────────────
Write-Host "[6/7] Deploying Container App (scale-to-zero)..." -ForegroundColor Yellow

$ACR_PASSWORD = az acr credential show `
    --name $AcrName `
    --query "passwords[0].value" --output tsv

$secretArgs = @("openai-key=$AZURE_OPENAI_KEY")
$envArgs = @(
    "AZURE_OPENAI_ENDPOINT=$AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_KEY=secretref:openai-key",
    "AZURE_OPENAI_DEPLOYMENT=$AZURE_OPENAI_DEPLOYMENT",
    "CORS_ORIGIN=$CORS_ORIGIN",
    "CALLBACK_TO_EMAIL=$CALLBACK_TO_EMAIL"
)

if ($GOOGLE_SCRIPT_WEBHOOK_URL) {
    $secretArgs += "gs-webhook=$GOOGLE_SCRIPT_WEBHOOK_URL"
    $envArgs    += "GOOGLE_SCRIPT_WEBHOOK_URL=secretref:gs-webhook"
}
if ($GOOGLE_SCRIPT_SECRET) {
    $secretArgs += "gs-secret=$GOOGLE_SCRIPT_SECRET"
    $envArgs    += "GOOGLE_SCRIPT_SECRET=secretref:gs-secret"
}
if ($ADMIN_API_KEY) {
    $secretArgs += "admin-key=$ADMIN_API_KEY"
    $envArgs    += "ADMIN_API_KEY=secretref:admin-key"
}

$existingApp = az containerapp show --name $AppName --resource-group $ResourceGroup --query "name" --output tsv 2>$null
if ($LASTEXITCODE -eq 0 -and $existingApp) {
    Write-Host "      Updating existing Container App..." -ForegroundColor Gray
    az containerapp secret set `
        --name $AppName `
        --resource-group $ResourceGroup `
        --secrets @secretArgs `
        --output none
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    az containerapp update `
        --name $AppName `
        --resource-group $ResourceGroup `
        --image "$AcrName.azurecr.io/krishimitra-api:latest" `
        --set-env-vars @envArgs `
        --output none
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    az containerapp create `
        --name $AppName `
        --resource-group $ResourceGroup `
        --environment $AppEnvName `
        --image "$AcrName.azurecr.io/krishimitra-api:latest" `
        --registry-server "$AcrName.azurecr.io" `
        --registry-username $AcrName `
        --registry-password $ACR_PASSWORD `
        --target-port 8000 `
        --ingress external `
        --min-replicas 0 `
        --max-replicas 3 `
        --cpu 0.5 `
        --memory 1.0Gi `
        --env-vars @envArgs `
        --secrets @secretArgs `
        --output none
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "      ✅ Container App deployed" -ForegroundColor Green

# ── 7. Get the deployed URL ───────────────────────────────────────────────────
Write-Host "[7/7] Getting deployed URL..." -ForegroundColor Yellow

$API_URL = az containerapp show `
    --name $AppName `
    --resource-group $ResourceGroup `
    --query "properties.configuration.ingress.fqdn" `
    --output tsv

$FULL_URL = "https://$API_URL"

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  ✅ DEPLOYMENT COMPLETE!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  API URL   : $FULL_URL" -ForegroundColor White
Write-Host "  Health    : $FULL_URL/api/health" -ForegroundColor White
Write-Host "  Chat      : POST $FULL_URL/api/chat" -ForegroundColor White
Write-Host ""
Write-Host "  Next: Run update_api_url.ps1 to patch this URL into your HTML files:" -ForegroundColor Yellow
Write-Host "    .\deploy\update_api_url.ps1 -ApiUrl '$FULL_URL'" -ForegroundColor Yellow
Write-Host ""

# Save URL to a local file for the update script to read
"$FULL_URL" | Out-File (Join-Path $PSScriptRoot "deployed_api_url.txt") -Encoding utf8
