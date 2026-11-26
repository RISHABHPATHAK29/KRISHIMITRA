# KrishiMitra 2.0 — Required GitHub Secrets

Add these secrets in your GitHub repo:
  Settings → Secrets and Variables → Actions → New repository secret

## Required Secrets

| Secret Name | How to Get It |
|:---|:---|
| `AZURE_CREDENTIALS` | Run the az command below → paste the JSON output |
| `AZURE_STATIC_WEB_APPS_API_TOKEN_RED_ISLAND_09C6A980F` | Already exists (from your original setup) |
| `AZURE_OPENAI_ENDPOINT` | Azure Portal → Your OpenAI resource → Keys and Endpoint |
| `AZURE_OPENAI_KEY` | Azure Portal → Your OpenAI resource → Keys and Endpoint → Key 1 |
| `AZURE_OPENAI_DEPLOYMENT` | Optional; deployment name configured in your Azure OpenAI resource (defaults to `gpt-4o-mini`) |
| `STORAGE_ACCOUNT_NAME` | `kmdata261126753` for this deployment, or the name chosen with `-StorageAccount` |
| `STORAGE_ACCOUNT_KEY` | Azure Portal → Storage Account → Access keys → key1; used to download the ignored database for CI builds |
| `CALLBACK_TO_EMAIL` | Optional destination email for farmer callbacks |
| `GOOGLE_SCRIPT_WEBHOOK_URL` | Optional Google Apps Script Web App `/exec` URL for callback email routing |
| `CORS_ORIGIN` | Optional deployed frontend origin; defaults to `*` |

`CORS_ORIGIN` is optional; set it to the deployed Static Web App origin (for example, `https://<site>.azurestaticapps.net`) to restrict browser API access. Until then, the API defaults to `*`.

The first deployment uploads `data/gold/krishimitra.duckdb` to Blob Storage. For this deployment, the storage account is `kmdata261126753`, and the database blob is already uploaded. GitHub Actions downloads that blob before building the API image.

After adding the secrets, run **Actions → Deploy KrishiMitra API to Azure Container Apps → Run workflow** to deploy the API from GitHub. The API workflow is manual so it cannot run until its required secrets have been configured.

## Create the AZURE_CREDENTIALS secret

Run this once in Azure CLI (after az login):

```powershell
az ad sp create-for-rbac `
  --name "krishimitra-deploy" `
  --role contributor `
  --scopes /subscriptions/<YOUR_SUBSCRIPTION_ID>/resourceGroups/krishimitra-rg `
  --sdk-auth
```

Copy the entire JSON output and paste it as the value for `AZURE_CREDENTIALS`.

To find your Subscription ID:
```powershell
az account show --query id --output tsv
```
