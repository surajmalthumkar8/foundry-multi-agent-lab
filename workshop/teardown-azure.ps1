# =============================================================================
# Full Azure teardown - removes every resource this workshop created.
# =============================================================================
# Run this when you are done with the labs and want to guarantee zero charges.
# After it completes, the local demos stop working (they call the cloud model);
# recreate with the commands in workshop/lab02-multi-agent/PersonalCareerCopilot/DEMO.md
#
#   .\teardown-azure.ps1              # asks before deleting
#   .\teardown-azure.ps1 -Force       # no prompt
# =============================================================================

param([switch]$Force)

$ErrorActionPreference = "Continue"

$ResourceGroup = "rg-foundry-agents-sea"
$Account       = "foundry-lab-suraj-sea"
$Location      = "southeastasia"

$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" +
            [System.Environment]::GetEnvironmentVariable("Path","User")

Write-Host "This permanently deletes:" -ForegroundColor Yellow
Write-Host "  resource group : $ResourceGroup"
Write-Host "  Foundry account: $Account  (and all projects, deployments, agents)"
Write-Host ""
Write-Host "The local demos will stop working afterwards." -ForegroundColor Yellow

if (-not $Force) {
    $answer = Read-Host "`nType DELETE to continue"
    if ($answer -ne "DELETE") { Write-Host "Aborted." -ForegroundColor Green; exit 0 }
}

# 1. Delete model deployments first. Charges for provisioned deployments continue
#    on a deleted resource until it is purged, so clear them before the account.
Write-Host "`n[1/4] Deleting model deployments..." -ForegroundColor Cyan
$deployments = az cognitiveservices account deployment list -n $Account -g $ResourceGroup --query "[].name" -o tsv 2>$null
foreach ($d in $deployments) {
    if ($d) {
        Write-Host "      - $d"
        az cognitiveservices account deployment delete -n $Account -g $ResourceGroup --deployment-name $d 2>$null
    }
}

# 2. Remove the whole resource group.
Write-Host "[2/4] Deleting resource group (this can take a few minutes)..." -ForegroundColor Cyan
az group delete -n $ResourceGroup --yes 2>$null

# 3. Cognitive Services accounts are soft-deleted and survive resource-group
#    deletion for 48 hours, holding the name. Purge to remove them for good.
#    Requires Contributor at SUBSCRIPTION scope - an RG-scoped role cannot purge.
Write-Host "[3/4] Purging soft-deleted Foundry account..." -ForegroundColor Cyan
az cognitiveservices account purge --location $Location --resource-group $ResourceGroup --name $Account 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "      Purge failed - check manually with:" -ForegroundColor Yellow
    Write-Host "        az cognitiveservices account list-deleted -o table" -ForegroundColor Yellow
}

# 4. Confirm nothing is left.
Write-Host "[4/4] Verifying..." -ForegroundColor Cyan
$rg = az group exists -n $ResourceGroup 2>$null
Write-Host "      resource group still exists : $rg"
Write-Host "      soft-deleted accounts:"
az cognitiveservices account list-deleted --query "[].{name:name, location:location}" -o table 2>$null

Write-Host "`nTeardown complete. 'false' and an empty deleted-accounts list mean everything is gone." -ForegroundColor Green
Write-Host "The 'zero-cost-guard' budget alert is subscription-scoped and stays in place." -ForegroundColor DarkGray
