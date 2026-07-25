# =============================================================================
# Lab 02 - Multi-Agent "Resume -> Job Fit Evaluator" : LOCAL DEMO
# =============================================================================
# Runs the Module 05 smoke tests against the local 4-agent workflow.
#
#   .\demo-lab02.ps1            # run both tests
#   .\demo-lab02.ps1 -Test 1    # basic-fit candidate  (expect a LOW score)
#   .\demo-lab02.ps1 -Test 2    # high-fit candidate   (expect 80+)
#
# Each test restarts the server first. That is deliberate: the workflow object
# is shared for the life of the process, so one failed run (e.g. a model rate
# limit) leaves it in WorkflowRunState.FAILED and every later request dies.
# =============================================================================

param(
    [ValidateSet("1", "2", "both")]
    [string]$Test = "both"
)

$ErrorActionPreference = "Stop"
$AgentDir = $PSScriptRoot
$Python   = Join-Path $AgentDir ".venv\Scripts\python.exe"
$Url      = "http://localhost:8088/responses"

function Write-Step($n, $msg) { Write-Host "`n[$n] $msg" -ForegroundColor Cyan }
function Write-Ok($msg)       { Write-Host "  OK  $msg" -ForegroundColor Green }
function Write-Warn($msg)     { Write-Host "  !!  $msg" -ForegroundColor Yellow }

# -- Test data (verbatim from docs/05-test-locally.md) ------------------------

$Test1Input = @"
Resume:
Jane Doe
Senior Software Engineer with 5 years of experience in Python, Django, and AWS.
Built microservices handling 10K+ requests/second. Led a team of 4 developers.
Certifications: AWS Solutions Architect Associate.
Education: B.S. Computer Science, State University.

Job Description:
Senior Cloud Engineer at Contoso Ltd.
Required: Python, Azure, Kubernetes, Terraform, CI/CD pipelines.
Preferred: Go, monitoring (Prometheus/Grafana), cost optimization.
Experience: 5+ years in cloud infrastructure.
Certifications: Azure Solutions Architect Expert preferred.
"@

$Test2Input = @"
Resume:
Alex Chen
Senior Cloud Engineer with 7 years of experience.
Skills: Python, Azure (AKS, Functions, DevOps), Kubernetes, Terraform, CI/CD (GitHub Actions, Azure Pipelines), Go, Prometheus, Grafana, cost optimization.
Certifications: Azure Solutions Architect Expert, Azure DevOps Engineer Expert.
Led infrastructure migration to Azure for 3 enterprise clients.
Education: M.S. Computer Science, Tech University.

Job Description:
Senior Cloud Engineer at Contoso Ltd.
Required: Python, Azure, Kubernetes, Terraform, CI/CD pipelines.
Preferred: Go, monitoring (Prometheus/Grafana), cost optimization.
Experience: 5+ years in cloud infrastructure.
Certifications: Azure Solutions Architect Expert preferred.
"@

# -- Server lifecycle ---------------------------------------------------------

function Stop-AgentServer {
    Get-NetTCPConnection -LocalPort 8088 -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
}

function Start-AgentServer {
    # Lab 01 uses port 8088 too. Only one lab can run at a time; --port is
    # accepted by the CLI but ignored by the hosting library.
    Stop-AgentServer

    # The child process inherits this PATH. Without it DefaultAzureCredential
    # cannot find the az CLI and every model call fails to authenticate.
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" +
                [System.Environment]::GetEnvironmentVariable("Path","User")

    $log = Join-Path $env:TEMP "lab02-server.log"
    Start-Process -FilePath $Python -ArgumentList "main.py" `
        -WorkingDirectory $AgentDir -WindowStyle Hidden `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err"

    foreach ($i in 1..30) {
        Start-Sleep -Seconds 1
        if (Get-NetTCPConnection -LocalPort 8088 -State Listen -ErrorAction SilentlyContinue) {
            Write-Ok "server listening on http://localhost:8088  (logs: $log)"
            return
        }
    }
    throw "Server did not start within 30s. Check $log"
}

# -- Test runner --------------------------------------------------------------

function Invoke-FitTest($name, $inputText, $outFile) {
    Write-Step "RUN" "$name"
    Write-Host "  Four agents run in sequence; this takes 1-3 minutes." -ForegroundColor DarkGray

    $body = @{ input = $inputText; stream = $false } | ConvertTo-Json -Compress
    $sw   = [System.Diagnostics.Stopwatch]::StartNew()

    $r = Invoke-RestMethod -Method Post -Uri $Url -ContentType "application/json" `
                           -Body $body -TimeoutSec 600
    $sw.Stop()

    $text = ""
    foreach ($o in $r.output) {
        if ($o.type -eq "message") { foreach ($c in $o.content) { $text += $c.text } }
    }

    $path = Join-Path $env:TEMP $outFile
    $text | Out-File -FilePath $path -Encoding utf8

    Write-Host ""
    Write-Host "  status        : $($r.status)"
    Write-Host "  elapsed       : $([int]$sw.Elapsed.TotalSeconds)s"
    Write-Host "  response chars: $($text.Length)"

    # Only GapAnalyzer's output is returned (output_executors=[gap_executor]).
    # The fit score is computed upstream by MatchingAgent, so it appears here
    # only when GapAnalyzer chooses to restate it - absence is not a failure.
    if ($text -match '(\d{1,3})\s*/\s*100') { Write-Ok   "fit score restated: $($matches[1])/100" }
    else                                    { Write-Host "  --  fit score not restated (computed upstream by MatchingAgent; see server log)" -ForegroundColor DarkGray }

    if ($text -match 'learn\.microsoft\.com') { Write-Ok "Microsoft Learn URLs present (MCP tool made a live call)" }
    else                                      { Write-Warn "no Learn URLs - MCP tool may not have run" }

    if ($text -match 'Roadmap|Gap card|gap cards|Learning Order') { Write-Ok "roadmap / gap analysis present" }
    else                                                          { Write-Warn "no roadmap content - check the relay between agents" }

    # The failure mode fixed in this lab: an agent asking for input it already has.
    if ($text -match '(?i)please paste|paste the (matching report|full text|two)') {
        Write-Warn "agent asked the user to paste input it was already given - relay regression"
    }

    Write-Host "  full response : $path" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "----- first 40 lines -----" -ForegroundColor DarkGray
    $text -split "`n" | Select-Object -First 40 | ForEach-Object { Write-Host $_ }
    Write-Host "----- (truncated) -----" -ForegroundColor DarkGray
}

# -- Main ---------------------------------------------------------------------

Write-Host "==============================================" -ForegroundColor Magenta
Write-Host " Lab 02 - Resume -> Job Fit Evaluator (local)" -ForegroundColor Magenta
Write-Host " ResumeParser -> JD Agent -> Matching -> GapAnalyzer(+MCP)" -ForegroundColor Magenta
Write-Host "==============================================" -ForegroundColor Magenta

Write-Step "1" "Checking prerequisites"
if (-not (Test-Path $Python))                     { throw "venv missing. Run: python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt" }
if (-not (Test-Path (Join-Path $AgentDir ".env"))) { throw ".env missing (needs FOUNDRY_PROJECT_ENDPOINT + AZURE_AI_MODEL_DEPLOYMENT_NAME)" }
Write-Ok "venv and .env present"

$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" +
            [System.Environment]::GetEnvironmentVariable("Path","User")
$acct = az account show --query name -o tsv 2>$null
if ($LASTEXITCODE -eq 0) { Write-Ok "Azure signed in: $acct" } else { Write-Warn "az not signed in - run 'az login'" }

if ($Test -in @("1", "both")) {
    Write-Step "2" "Starting agent server"
    Start-AgentServer
    Invoke-FitTest "TEST 1 - basic candidate (Python/AWS vs Azure role)" $Test1Input "lab02_test1.txt"
}

if ($Test -in @("2", "both")) {
    Write-Step "3" "Restarting server for a clean run"
    Start-AgentServer
    Invoke-FitTest "TEST 2 - high-fit candidate (expect 80+)" $Test2Input "lab02_test2.txt"
}

Write-Host "`nDone. Server still running on http://localhost:8088" -ForegroundColor Green
Write-Host "Stop it with:  Get-NetTCPConnection -LocalPort 8088 -State Listen | %{ Stop-Process -Id `$_.OwningProcess -Force }" -ForegroundColor DarkGray
