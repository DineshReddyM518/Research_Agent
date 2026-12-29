"""Research dashboard server. Run:  py app.py   then use http://127.0.0.1:8000
Standard library only. API keys are used for one request and never saved."""
import json, re, subprocess, sys, threading, urllib.error, urllib.parse, urllib.request, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "research_data.js"
HOSTS = {"127.0.0.1:8000", "localhost:8000"}
TYPES = {".html": "text/html", ".js": "text/javascript", ".txt": "text/plain"}
OPENAI_STYLE = {"openai": "https://api.openai.com/v1", "groq": "https://api.groq.com/openai/v1",
                "openrouter": "https://openrouter.ai/api/v1"}
CLAUDE = "https://api.anthropic.com/v1"
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
LOCK = threading.Lock()

def http(url, body=None, headers=None):
    head = {"User-Agent": "research-dashboard/2.0", "Content-Type": "application/json", **(headers or {})}
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(urllib.request.Request(url, data, head), timeout=180) as r:
        return json.loads(r.read())

def auth(provider, key):
    if provider == "claude":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    if provider == "gemini":
        return {"x-goog-api-key": key}
    return {"Authorization": "Bearer " + key}

def models(p, key):
    if p == "gemini":
        found = http(GEMINI + "/models?pageSize=200", headers=auth(p, key))["models"]
        return [m["name"].split("/")[-1] for m in found if "generateContent" in m.get("supportedGenerationMethods", [])]
    base = CLAUDE if p == "claude" else OPENAI_STYLE[p]
    return sorted(m["id"] for m in http(base + "/models", headers=auth(p, key))["data"])

def ask(p, key, model, prompt):
    msg = [{"role": "user", "content": prompt}]
    if p == "gemini":
        r = http(f"{GEMINI}/models/{model}:generateContent", {"contents": [{"parts": [{"text": prompt}]}]}, auth(p, key))
        return "".join(x.get("text", "") for x in r["candidates"][0]["content"]["parts"])
    if p == "claude":
        r = http(CLAUDE + "/messages", {"model": model, "max_tokens": 4000, "messages": msg}, auth(p, key))
        return "".join(x.get("text", "") for x in r["content"])
    r = http(OPENAI_STYLE[p] + "/chat/completions", {"model": model, "messages": msg}, auth(p, key))
    return r["choices"][0]["message"]["content"]

def rows():
    if not DATA.exists():
        return []
    return json.loads(DATA.read_text(encoding="utf-8").split("=", 1)[1].rstrip(";\n "))

def web_sources(topic, tavily):
    if tavily:
        r = http("https://api.tavily.com/search", {"query": topic, "max_results": 8},
                 {"Authorization": "Bearer " + tavily})
        return [(x["title"], x["url"], x["content"]) for x in r["results"]]
    q = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": topic,
                                "gsrlimit": 5, "prop": "extracts", "exintro": 1, "explaintext": 1})
    pages = http("https://en.wikipedia.org/w/api.php?" + q).get("query", {}).get("pages", {})
    return [(x["title"], f"https://en.wikipedia.org/?curid={x['pageid']}", x.get("extract", "")) for x in pages.values()]

def run(b):
    topic = str(b.get("topic", "")).strip()
    action = b.get("action")
    pasted = str(b.get("text", "")).strip()
    if not topic or topic.startswith("-"):
        return "Type a topic first."
    if action != "search" and not (b.get("key") and b.get("model")):
        return "Enter your API key, click Load models, then choose a model."
    sources = []
    if not (action == "summarise" and pasted):
        with LOCK:
            subprocess.run([sys.executable, str(HERE / "research_agent.py"), topic], cwd=HERE,
                           capture_output=True, timeout=300, env=None)
        sources = web_sources(topic, b.get("tavily", "").strip())
    found = [r for r in rows() if r["topic"] == topic and r["url"].startswith("http")]
    if action == "search":
        return f"Search finished. {len(found)} saved links for this topic are listed below.\n\n" + \
               "\n\n".join(f"{t}\n{u}\n{c[:300]}" for t, u, c in sources)
    if pasted and action == "summarise":
        prompt = f"Summarise this text about '{topic}' in short bullet points:\n\n{pasted[:20000]}"
    else:
        notes = "\n".join(f"[{i}] {t} ({u})\n{c[:1500]}" for i, (t, u, c) in enumerate(sources, 1))
        titles = "\n".join(f"- {r['title']} ({r['url']})" for r in found[:20])
        style = "a short summary in bullet points" if action == "summarise" else \
                "a research report with key findings, details and next steps"
        prompt = (f"Write {style} on '{topic}'. Base facts on the numbered sources and cite them like [1]. "
                  f"Say what the sources do not cover.\n\nSOURCES\n{notes}\n\n"
                  f"FURTHER READING (titles only, do not state what they contain)\n{titles}")
    report = ask(b["provider"], b["key"].strip(), b["model"], prompt)
    if sources:
        report += "\n\nSources\n" + "\n".join(f"[{i}] {u}" for i, (t, u, c) in enumerate(sources, 1))
    with LOCK:
        (HERE / "reports").mkdir(exist_ok=True)
        name = f"reports/{datetime.now():%Y%m%d-%H%M%S}.txt"
        (HERE / name).write_text(report, encoding="utf-8-sig")
        new = rows() + [{"topic": topic, "type": "Report", "title": f"{action.title()}: {topic} ({b['model']})",
                         "url": name, "date": f"{datetime.now():%Y-%m-%d}"}]
        DATA.write_text("window.RESEARCH = " + json.dumps(new, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    return report

class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, kind="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0].lstrip("/") or "research_dashboard.html"
        ok = path in ("research_dashboard.html", "research_data.js") or re.fullmatch(r"reports/[\w-]+\.txt", path)
        file = HERE / path
        if self.headers.get("Host") not in HOSTS or not ok or not file.is_file():
            return self.send(404, b"Not found")
        self.send(200, file.read_bytes(), TYPES[file.suffix])

    def do_POST(self):
        if (self.headers.get("Host") not in HOSTS or self.path not in ("/run", "/models")
                or self.headers.get("Content-Type") != "application/json"):
            return self.send(403, b"Forbidden")
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        try:
            out = json.dumps(models(b["provider"], b["key"].strip())) if self.path == "/models" else run(b)
            code = 200
        except urllib.error.HTTPError as e:
            code, out = 502, f"The service refused the request ({e.code}): {e.read().decode(errors='replace')[:400]}"
        except Exception as e:
            code, out = 500, f"Failed: {type(e).__name__}: {e}"
        for secret in (b.get("key"), b.get("tavily")):
            if secret:
                out = out.replace(secret.strip(), "***")
        self.send(code, out.encode("utf-8"))

if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("Dashboard: http://127.0.0.1:8000  (Ctrl+C to stop)")
    webbrowser.open("http://127.0.0.1:8000")
    server.serve_forever()
