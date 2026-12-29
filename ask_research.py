"""Ask GPT Researcher a question; save the report and list it on the dashboard."""
import asyncio, json, os, sys
from datetime import datetime
from pathlib import Path

os.environ.setdefault("RETRIEVER", "duckduckgo")
for name in ("FAST_LLM", "SMART_LLM", "STRATEGIC_LLM"):
    os.environ.setdefault(name, "google_genai:gemini-3.5-flash-lite")
os.environ.setdefault("EMBEDDING", "google_genai:models/gemini-embedding-001")
if not os.environ.get("GOOGLE_API_KEY"):
    sys.exit('Set your key first:  $env:GOOGLE_API_KEY="your-key"')

from gpt_researcher import GPTResearcher
from langchain_google_genai import ChatGoogleGenerativeAI

# Newer Gemini models reply with a list of blocks; GPT Researcher expects plain text.
def as_text(msg):
    if isinstance(msg.content, list):
        msg.content = "".join(
            b if isinstance(b, str) else b.get("text", "")
            for b in msg.content
            if isinstance(b, str) or b.get("type") == "text")
    return msg

_invoke, _stream = ChatGoogleGenerativeAI.ainvoke, ChatGoogleGenerativeAI.astream

async def ainvoke(self, *args, **kwargs):
    return as_text(await _invoke(self, *args, **kwargs))

async def astream(self, *args, **kwargs):
    async for chunk in _stream(self, *args, **kwargs):
        yield as_text(chunk)

ChatGoogleGenerativeAI.ainvoke, ChatGoogleGenerativeAI.astream = ainvoke, astream

async def main():
    question = " ".join(sys.argv[1:]) or input("Question: ")
    agent = GPTResearcher(query=question, report_type="research_report")
    await agent.conduct_research()
    report = await agent.write_report()

    here = Path(__file__).parent
    (here / "reports").mkdir(exist_ok=True)
    name = f"reports/{datetime.now():%Y%m%d-%H%M%S}.txt"
    (here / name).write_text(report, encoding="utf-8-sig")

    data = here / "research_data.js"
    rows = json.loads(data.read_text(encoding="utf-8").split("=", 1)[1].rstrip(";\n ")) if data.exists() else []
    rows.append({"topic": "AI report", "type": "Research", "title": question, "url": name,
                 "date": f"{datetime.now():%Y-%m-%d}"})
    data.write_text("window.RESEARCH = " + json.dumps(rows, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    print("Saved", name)

asyncio.run(main())
