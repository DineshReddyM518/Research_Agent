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
