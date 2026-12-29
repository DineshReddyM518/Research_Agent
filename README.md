# Research Agent

A small GPT Researcher command-line tool and local HTML dashboard.

## Setup

1. Create and activate a Python virtual environment.
2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Set your Google API key in the current PowerShell session. Do not commit the key:

   ```powershell
   $env:GOOGLE_API_KEY = "your-key"
   ```

## Run a research question

```powershell
python ask_research.py "Your research question"
```

The script writes reports under `reports/` and updates the local dashboard data in `research_data.js`. Those generated files are excluded from Git by `.gitignore`.

Open `research_dashboard.html` in a browser to view the research shelf.
