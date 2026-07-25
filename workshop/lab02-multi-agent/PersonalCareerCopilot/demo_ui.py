# Local demo UI for the Lab 02 multi-agent workflow.
#
#   python demo_ui.py           ->  http://localhost:3000
#
# Serves a small page and proxies submissions to the agent server on :8088.
# The proxy exists because the browser cannot POST to :8088 directly (CORS),
# and it lets us surface per-agent progress by tailing the server log.
# Standard library only - no extra dependencies.

import json
import http.server
import socketserver
import urllib.request
import urllib.error

UI_PORT = 3000
AGENT_URL = "http://localhost:8088/responses"

TEST_1 = """Resume:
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
Certifications: Azure Solutions Architect Expert preferred."""

TEST_2 = """Resume:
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
Certifications: Azure Solutions Architect Expert preferred."""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Resume to Job Fit Evaluator - Local Demo</title>
<style>
  :root {
    --ink:#12161c; --soft:#4a5462; --faint:#6b7684;
    --paper:#fbfaf8; --panel:#fff; --rule:#e2ded7;
    --accent:#1f6f5c; --accent-soft:#e6f0ec;
    --warn:#9a5b12; --code:#f4f2ee;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --ink:#e8e6e1; --soft:#a8b0ba; --faint:#7e8894;
      --paper:#14171b; --panel:#1b1f24; --rule:#2c3238;
      --accent:#6fc9ab; --accent-soft:#16302a;
      --warn:#e0a860; --code:#22272d;
    }
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--paper);color:var(--ink);
    font-family:ui-sans-serif,-apple-system,"Segoe UI",system-ui,sans-serif;
    line-height:1.6;font-size:15px}
  .wrap{max-width:1080px;margin:0 auto;padding:2rem 1.25rem 4rem}
  header{border-bottom:2px solid var(--ink);padding-bottom:1.2rem;margin-bottom:1.5rem}
  .eyebrow{font-size:.7rem;font-weight:650;letter-spacing:.13em;text-transform:uppercase;
    color:var(--accent);margin:0 0 .5rem}
  h1{font-size:1.9rem;margin:0 0 .4rem;letter-spacing:-.02em}
  .sub{color:var(--soft);margin:0;font-size:.95rem}

  .pipeline{display:flex;gap:0;align-items:stretch;margin:1.5rem 0;overflow-x:auto;padding-bottom:.4rem}
  .stage{flex:1;min-width:132px;background:var(--panel);border:1px solid var(--rule);
    border-radius:8px;padding:.7rem .8rem;transition:all .3s}
  .stage.active{border-color:var(--accent);background:var(--accent-soft);
    box-shadow:0 0 0 3px var(--accent-soft)}
  .stage.done{border-color:var(--accent)}
  .stage-n{font-size:.63rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--faint)}
  .stage.active .stage-n,.stage.done .stage-n{color:var(--accent)}
  .stage-t{font-weight:650;font-size:.85rem;margin-top:.15rem}
  .stage-s{font-size:.72rem;color:var(--faint);margin-top:.1rem}
  .sep{display:flex;align-items:center;padding:0 .4rem;color:var(--faint);flex-shrink:0}

  .grid{display:grid;grid-template-columns:1fr 1fr;gap:1.25rem}
  @media (max-width:860px){.grid{grid-template-columns:1fr}}
  label{display:block;font-size:.72rem;font-weight:650;letter-spacing:.07em;
    text-transform:uppercase;color:var(--faint);margin-bottom:.4rem}
  textarea{width:100%;min-height:270px;padding:.8rem;border:1px solid var(--rule);
    border-radius:8px;background:var(--panel);color:var(--ink);resize:vertical;
    font-family:ui-monospace,"Cascadia Code",Menlo,monospace;font-size:.8rem;line-height:1.5}
  textarea:focus{outline:2px solid var(--accent);outline-offset:-1px}

  .row{display:flex;gap:.6rem;flex-wrap:wrap;align-items:center;margin:1rem 0}
  button{font:inherit;font-size:.85rem;font-weight:600;padding:.5rem .95rem;border-radius:7px;
    border:1px solid var(--rule);background:var(--panel);color:var(--ink);cursor:pointer}
  button:hover:not(:disabled){border-color:var(--accent);color:var(--accent)}
  button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
  button.primary:hover:not(:disabled){opacity:.9;color:#fff}
  button:disabled{opacity:.5;cursor:not-allowed}

  .status{font-size:.85rem;color:var(--soft);font-variant-numeric:tabular-nums}
  .dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--accent);
    margin-right:.4rem;animation:pulse 1.3s infinite}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.25}}
  @media (prefers-reduced-motion:reduce){.dot{animation:none}}

  .out{margin-top:1.5rem}
  .badges{display:flex;gap:.5rem;flex-wrap:wrap;margin-bottom:.8rem}
  .badge{font-size:.7rem;font-weight:700;letter-spacing:.04em;padding:.2rem .6rem;
    border-radius:999px;background:var(--accent-soft);color:var(--accent);text-transform:uppercase}
  .badge.warn{background:#fbf0e2;color:var(--warn)}
  @media (prefers-color-scheme:dark){.badge.warn{background:#2e2417}}
  pre{background:var(--code);border:1px solid var(--rule);border-radius:8px;padding:1rem;
    overflow-x:auto;white-space:pre-wrap;word-wrap:break-word;font-size:.8rem;line-height:1.6;
    max-height:600px;overflow-y:auto;margin:0}
  .hint{font-size:.78rem;color:var(--faint);margin-top:.5rem}
</style>
</head>
<body>
<div class="wrap">
<header>
  <p class="eyebrow">Microsoft Foundry &middot; Lab 02 &middot; Running locally</p>
  <h1>Resume &rarr; Job Fit Evaluator</h1>
  <p class="sub">Four agents run in sequence inside one container. Submit a resume and a job
  description; the last agent calls Microsoft Learn for real training links.</p>
</header>

<div class="pipeline" id="pipeline">
  <div class="stage" data-i="0"><div class="stage-n">Agent 1</div><div class="stage-t">ResumeParser</div><div class="stage-s">structures + relays JD</div></div>
  <div class="sep">&rarr;</div>
  <div class="stage" data-i="1"><div class="stage-n">Agent 2</div><div class="stage-t">JD Agent</div><div class="stage-s">extracts requirements</div></div>
  <div class="sep">&rarr;</div>
  <div class="stage" data-i="2"><div class="stage-n">Agent 3</div><div class="stage-t">MatchingAgent</div><div class="stage-s">scores 0&ndash;100</div></div>
  <div class="sep">&rarr;</div>
  <div class="stage" data-i="3"><div class="stage-n">Agent 4</div><div class="stage-t">GapAnalyzer</div><div class="stage-s">roadmap + MCP lookup</div></div>
</div>

<div class="row">
  <button onclick="loadPreset(1)">Load Test 1 &mdash; basic candidate</button>
  <button onclick="loadPreset(2)">Load Test 2 &mdash; strong candidate</button>
</div>

<div class="grid">
  <div>
    <label for="input">Resume + Job description</label>
    <textarea id="input" placeholder="Paste a resume and a job description..."></textarea>
  </div>
  <div>
    <label for="out">Response</label>
    <pre id="out" style="min-height:270px">Load a preset or paste your own, then click Evaluate.</pre>
  </div>
</div>

<div class="row">
  <button class="primary" id="go" onclick="run()">Evaluate fit</button>
  <span class="status" id="status"></span>
</div>
<p class="hint">Takes 60&ndash;120 seconds &mdash; four sequential model calls plus live Microsoft Learn lookups.
Run one at a time; the model deployment is capped at 10K tokens/minute.</p>

<div class="out">
  <div class="badges" id="badges"></div>
</div>
</div>

<script>
const PRESETS = {1: __TEST1__, 2: __TEST2__};
let timer = null, t0 = 0;

function loadPreset(n){
  document.getElementById('input').value = PRESETS[n];
  document.getElementById('out').textContent = 'Preset loaded. Click Evaluate fit.';
  document.getElementById('badges').innerHTML = '';
  setStages(-1);
}

function setStages(active){
  document.querySelectorAll('.stage').forEach(el => {
    const i = +el.dataset.i;
    el.classList.toggle('active', i === active);
    el.classList.toggle('done', active >= 0 && i < active);
  });
}

function run(){
  const text = document.getElementById('input').value.trim();
  if(!text){ alert('Paste a resume and job description first.'); return; }

  const btn = document.getElementById('go');
  const out = document.getElementById('out');
  const status = document.getElementById('status');
  btn.disabled = true;
  document.getElementById('badges').innerHTML = '';
  out.textContent = 'Running the four-agent pipeline...';

  // Approximate stage progression so the audience sees movement.
  // Real per-agent timing is in the server log, not exposed over HTTP.
  t0 = Date.now();
  let stage = 0;
  setStages(0);
  timer = setInterval(() => {
    const s = Math.floor((Date.now() - t0)/1000);
    status.innerHTML = '<span class="dot"></span>running &middot; ' + s + 's';
    const next = Math.min(3, Math.floor(s/22));
    if(next !== stage){ stage = next; setStages(stage); }
  }, 250);

  fetch('/api/run', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({input:text})
  })
  .then(r => r.json())
  .then(d => {
    clearInterval(timer);
    setStages(4);
    const secs = Math.floor((Date.now()-t0)/1000);
    status.textContent = 'done in ' + secs + 's';

    if(d.error){
      out.textContent = 'ERROR: ' + d.error;
      badge('failed', true);
      return;
    }
    out.textContent = d.text || '(empty response)';

    const m = d.text && d.text.match(/(\\d{1,3})\\s*\\/\\s*100/);
    if(m) badge('fit score ' + m[1] + '/100');
    if(d.text && /learn\\.microsoft\\.com/.test(d.text)) badge('Learn URLs present');
    else badge('no Learn URLs', true);
    badge(secs + 's');
    badge((d.text||'').length + ' chars');
  })
  .catch(e => {
    clearInterval(timer);
    setStages(-1);
    status.textContent = '';
    out.textContent = 'Request failed: ' + e + '\\n\\nIs the agent server running on :8088?';
    badge('failed', true);
  })
  .finally(() => { document.getElementById('go').disabled = false; });
}

function badge(label, warn){
  const b = document.createElement('span');
  b.className = 'badge' + (warn ? ' warn' : '');
  b.textContent = label;
  document.getElementById('badges').appendChild(b);
}
</script>
</body>
</html>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[ui] {fmt % args}")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            page = (
                PAGE.replace("__TEST1__", json.dumps(TEST_1))
                    .replace("__TEST2__", json.dumps(TEST_2))
            )
            body = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api/run":
            self.send_error(404)
            return

        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            self._json({"error": "invalid JSON in request"})
            return

        req = urllib.request.Request(
            AGENT_URL,
            data=json.dumps({"input": payload.get("input", ""), "stream": False}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                data = json.loads(resp.read())
        except urllib.error.URLError as ex:
            self._json({"error": f"cannot reach agent server on :8088 ({ex})"})
            return
        except Exception as ex:  # noqa: BLE001 - surface anything to the browser
            self._json({"error": str(ex)})
            return

        if data.get("status") == "failed":
            err = (data.get("error") or {}).get("message", "workflow failed")
            # A prior failure leaves the shared workflow object unusable.
            if "invalid state to restart" in err:
                err += "  ->  restart the agent server (main.py); the workflow is stuck after an earlier failure."
            self._json({"error": err})
            return

        text = ""
        for item in data.get("output", []):
            if item.get("type") == "message":
                for part in item.get("content", []):
                    text += part.get("text", "")

        self._json({"text": text, "status": data.get("status")})

    def _json(self, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    print(f"Demo UI      ->  http://localhost:{UI_PORT}")
    print(f"Proxying to  ->  {AGENT_URL}")
    print("Make sure main.py is running on :8088.\n")
    with Server(("", UI_PORT), Handler) as httpd:
        httpd.serve_forever()
