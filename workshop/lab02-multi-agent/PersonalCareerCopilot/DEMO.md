# Lab 02 — Resume → Job Fit Evaluator: local demo

Four Microsoft Agent Framework agents chained into a sequential pipeline. Paste a resume and a
job description; get back a scored fit report, a gap list, and a learning roadmap built from live
Microsoft Learn lookups.

```
User input → ResumeParser → JD Agent → MatchingAgent → GapAnalyzer (+ MS Learn MCP) → output
```

Everything runs locally. The only cloud dependency is the model deployment the agents call.

---

## Run it

```powershell
cd workshop\lab02-multi-agent\PersonalCareerCopilot

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create `.env` in this folder (git-ignored — never commit it):

```env
FOUNDRY_PROJECT_ENDPOINT=https://<account>.services.ai.azure.com/api/projects/<project>
AZURE_AI_MODEL_DEPLOYMENT_NAME=gpt-5-mini
```

Sign in so `DefaultAzureCredential` can get a token:

```powershell
az login
```

### Option A — scripted terminal demo

```powershell
.\demo-lab02.ps1            # both smoke tests
.\demo-lab02.ps1 -Test 1    # basic candidate  → low score, gap cards, Learn URLs
.\demo-lab02.ps1 -Test 2    # strong candidate → 80+, polish-focused
```

Checks prerequisites, starts the server, posts the payload, then reports the fit score, whether
Microsoft Learn URLs came back, and the elapsed time.

### Option B — browser UI

```powershell
.\.venv\Scripts\python.exe main.py      # terminal 1 — agent server on :8088
.\.venv\Scripts\python.exe demo_ui.py   # terminal 2 — UI on :3000
```

Open <http://localhost:3000>. Pipeline stages light up as each agent runs; preset buttons load the
two official test candidates. `demo_ui.py` is standard-library only and proxies to `:8088`, since a
browser can't POST there directly.

### Option C — VS Code (the lab's own path)

`Ctrl+Shift+P` → **Tasks: Run Task** → **Run Agent HTTP Server**, then
**Foundry Toolkit: Open Agent Inspector**. **Open Visualizer for Hosted Agents** animates the graph
live — the best visual for an audience.

---

## Expected results

| Test | Candidate | Result |
|------|-----------|--------|
| 1 | Python/Django/AWS vs an Azure infra role | Low fit (30s–40s range), gap cards per missing skill, real `learn.microsoft.com` URLs |
| 2 | Azure/K8s/Terraform with matching certs | 80–100, no gaps, pivots to interview-readiness |

Test 2 crossing the `fit >= 80` threshold flips GapAnalyzer from foundational training to polish —
that branch is defined in `GAP_ANALYZER_INSTRUCTIONS`.

A run takes 60–230 seconds: four sequential model calls plus one MCP lookup per gap.

---

## Fixes applied to the reference implementation

Both smoke tests failed on the first pass. Neither was flakiness — the per-agent logs showed real defects.

**1. Agents requesting input they had already been given.** JD Agent, MatchingAgent and GapAnalyzer
would sometimes reply *"please paste the [JD REQUIREMENTS] section"* while that section sat in their
input. Their instructions described the input's *shape* but never said it had *already arrived*, so
the model read the description as a spec for something still owed to it. Each of the three now states
explicitly that the content is present and must never be requested from the user.

> The lab's `docs/08-troubleshooting.md` documents this symptom but attributes it to a missing JD
> pass-through. That wasn't the cause here — the full JD was verifiably present in ResumeParser's
> output, so the documented fix would not have resolved it.

**2. GapAnalyzer re-scoring instead of planning.** It sometimes reproduced the matching report's seven
sections and never called the MCP tool, so the response contained no Learn URLs at all. It is now told
not to re-score, to begin with the roadmap heading, and that a roadmap without tool calls is invalid.

**3. Only the first request per server start produced a real answer.** The reference implementation
never sets `store`, so it defaults to `True` and the agents accumulate server-side response history.
The first call after a restart returned a full ~11,000-character roadmap; the second collapsed to
~1,100 characters of conversational filler — *"Which would you like me to start with? Option A —
12-week schedule…"* — with no roadmap and no tool calls, while still reporting `status: completed`.

All four agents now pass `default_options={"store": False}`, exactly as Lab 01 does. Two back-to-back
requests now return 10,365 and 9,019 characters, both with gap cards and Learn URLs.

This one is easy to miss: the failure only appears on the *second* run, so a single smoke test looks
green. If you demo twice from one server, test twice.

**4. Port collision with Lab 01.** Both labs hard-code port 8088, so a stray Lab 01 process silently
answered Lab 02's requests — replies came back in Lab 01's "Executive Summary" format. `--port` is
accepted but ignored by the hosting library. Run one lab at a time.

---

## Known limitations

**A single failure poisons the server.** `main.py` builds one workflow object for the life of the
process, so after any failed run every later request fails with
`AgentException: The underlying workflow is in an invalid state to restart: WorkflowRunState.FAILED`.
This is in Microsoft's `agent_framework` package, not the lab code. Restart the server after any
failure — `demo-lab02.ps1` does this automatically between tests.

**Run one request at a time.** Each request makes four reasoning-heavy model calls plus MCP lookups.
If the deployment's tokens-per-minute quota is low, concurrent runs return HTTP 429. Raise capacity
with:

```powershell
az cognitiveservices account deployment create -n <account> -g <rg> `
  --deployment-name gpt-5-mini --model-name gpt-5-mini --model-version 2025-08-07 `
  --model-format OpenAI --sku-name GlobalStandard --sku-capacity 200
```

**PATH and `DefaultAzureCredential`.** A server started from a shell whose PATH predates the Azure CLI
install fails with `AzureCliCredential: Azure CLI not found on path`. Refresh PATH before starting:

```powershell
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" +
            [System.Environment]::GetEnvironmentVariable("Path","User")
```

---

## Cost

Verified against Microsoft's pricing docs and the Azure Retail Prices API:

| Resource | Idle cost |
|----------|-----------|
| Foundry account (AIServices, S0) | **$0** — platform is free |
| Foundry project | **$0** — an ARM sub-resource, no meter |
| Model deployment, `GlobalStandard` | **$0** — pay-per-token only; `capacity` is a rate limit, not reserved capacity |
| Hosted agents (scale-to-zero) | **$0 idle** — billed per active session; compute deprovisions after ~15 min |
| **Azure Container Registry, Basic** | **~$5/month — fixed, charged whether used or not** |

Only ACR bills while idle. Anything using `ProvisionedManaged` SKUs, **fine-tuned** deployments, or
Azure AI Search (Basic ≈ $72/month) also bills continuously — none are needed for this lab.

### Full teardown

```powershell
# 1. delete model deployments first — provisioned charges continue on a deleted
#    resource until it is purged
az cognitiveservices account deployment delete -n <account> -g <rg> --deployment-name gpt-5-mini

# 2. delete everything
az group delete -n <rg> --yes

# 3. purge the soft-deleted account — it survives RG deletion for 48h and holds the name
az cognitiveservices account purge --location southeastasia --resource-group <rg> --name <account>
```

Step 3 matters: deleting the resource group does **not** fully remove a Cognitive Services account.
Purging requires Contributor at *subscription* scope.
