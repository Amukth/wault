
# MarketGPT CRM (Streamlit + SQLite + OpenAI)

A small CRM-style app with:
- Login/registration (SQLite + bcrypt)
- Home page with client list & "Add Client"
- Client details page (budget, goals, main idea, platforms, etc.)
- Marketing plan generation using OpenAI Chat Completions API
- Plans are stored and can be viewed later
- Logout via sidebar

**Marketing-only guardrails** are enforced using the embedded "MarketGPT Rules & Framework"
(policy string inside `app.py`).

## 1) Setup

```bash
# Create a virtual environment (recommended)
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install deps
pip install -r requirements.txt

# Set API key (or place it into a .env file and load it in your shell)
export OPENAI_API_KEY=sk-...   # Linux/macOS
setx OPENAI_API_KEY "sk-..."   # Windows (new shell will inherit)
```

## 2) Run

```bash
streamlit run app.py
```

This will open a local web app in your browser.

## 3) Usage Flow

1. Register a user and log in.
2. Click **Add Client** and fill in details. **Budget is required** for plan generation.
3. From the client page, click **Generate Marketing Plan** → the plan is saved and shown.
4. View saved plans from the client page.
5. Logout from the sidebar.

## 4) Notes

- Database file: `app.db` is created next to `app.py`.
- If you change models, update the model field on the **Generate Plan** page.
- The policy enforces **marketing-only** output and requires budget checks and ROI realism.
