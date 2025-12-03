# app.py — MarketGPT CRM (Admin Only)
# Full app with: auth, clients, chat, delete, ALWAYS visible "Generate Report (Full History)",
# and a **visual**, formatted report: KPI cards, checklists, timeline chips, and a budget chart
# with a chart-type toggle (Bar / Horizontal Bar / Pie / Donut). Uses matplotlib only.
#
# Streamlit note: avoids deprecated `use_container_width`.

import streamlit as st
from pathlib import Path
import html, re, io, os, sqlite3, json, datetime, base64
from typing import List, Tuple, Optional, Dict, Any
import pandas as pd
import bcrypt
from dotenv import load_dotenv

# ---------- Assets & Page ----------
LOGO_PATH = Path("assets/logo.png")
BG_IMAGE_PATH = Path("assets/bg.png")
PAGE_ICON = str(LOGO_PATH) if LOGO_PATH.exists() else "🧠"
st.set_page_config(page_title="MarketGPT CRM (Admin Only)", page_icon=PAGE_ICON, layout="wide")

# ---------- Config ----------
DB_PATH = "app.db"
DEFAULT_MODEL = "gpt-4o-mini"
REPORT_MODEL = DEFAULT_MODEL

# ---------- Load keys ----------
load_dotenv()
APIKEY_FILE = Path("apikey.txt")
if APIKEY_FILE.exists():
    try:
        k = APIKEY_FILE.read_text(encoding="utf-8").strip()
        if k: os.environ["OPENAI_API_KEY"] = k
    except Exception:
        pass

# ---------- Theme ----------
def _file_to_base64(path: Path) -> Optional[str]:
    try:
        return base64.b64encode(path.read_bytes()).decode("utf-8")
    except Exception:
        return None

def apply_theme(opacity: float = 0.35):
    b64 = _file_to_base64(BG_IMAGE_PATH) if BG_IMAGE_PATH.exists() else None
    core = """
    <style>
      :root, .stApp, .block-container { color-scheme: dark; }
      .stApp { background: transparent !important; }
      [data-testid="stAppViewContainer"] { background: transparent !important; }
      .block-container { padding-top: 1.1rem; max-width: 1400px; margin: 0 auto; }

      /* Buttons */
      .stButton>button { background:#111; color:#fff; border:1px solid #2a2a2a; }
      .stButton>button:hover { background:#1b1b1b; border-color:#3a3a3a; }

      /* Inputs */
      .stTextInput input, .stTextArea textarea, .stNumberInput input,
      .stSelectbox div[data-baseweb="select"] > div { background:#111!important; color:#f0f0f0!important; border:1px solid #2a2a2a!important; }

      /* Report shells */
      .report-wrap { width:100%; padding:24px; border-radius:16px; border:1px solid #2a2a2a;
        background: radial-gradient(1200px 800px at 10% -10%, rgba(81,56,255,0.12), transparent 60%),
                    radial-gradient(1200px 800px at 110% 110%, rgba(0,238,255,0.06), transparent 60%),
                    linear-gradient(180deg, rgba(18,18,18,0.9), rgba(15,15,15,0.9));
        box-shadow:0 6px 24px rgba(0,0,0,.35);
      }
      .report-title{font-size:28px;font-weight:800;margin:0 0 6px;letter-spacing:.5px}
      .report-sub{opacity:.8;margin-bottom:18px}
      .pill{display:inline-block;padding:4px 10px;border:1px solid #3a3a3a;border-radius:999px;font-size:12px;margin-right:8px;margin-bottom:8px;background:#121212}
      .kv{display:grid;grid-template-columns:160px 1fr;gap:8px 12px;background:#0f0f0f;border:1px solid #2a2a2a;border-radius:12px;padding:14px}
      .kv div:nth-child(odd){opacity:.75}
      .card{background:#0f0f0f;border:1px solid #2a2a2a;border-radius:12px;padding:16px}
      .cta-row{display:flex;gap:12px;flex-wrap:wrap;margin-top:10px}
      .kpi-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:10px}
      .kpi{background:#101010;border:1px solid #2a2a2a;border-radius:12px;padding:12px}
      .kpi .h{font-size:12px;opacity:.7;margin-bottom:6px}
      .kpi .v{font-size:20px;font-weight:800}
      .checklist .item{display:flex;gap:8px;align-items:flex-start;margin-bottom:6px}
      .timeline{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
      .timeline .step{border:1px dashed #3a3a3a;border-radius:999px;padding:4px 10px;font-size:12px}
    </style>
    """
    st.markdown(core, unsafe_allow_html=True)
    if b64:
        bg = f"""
        <style>
          [data-testid="stAppViewContainer"] {{
            background-image:
              linear-gradient(rgba(0,0,0,{opacity}), rgba(0,0,0,{opacity})),
              url("data:image/png;base64,{b64}");
            background-size: cover; background-position: center; background-attachment: fixed;
          }}
        </style>
        """
        st.markdown(bg, unsafe_allow_html=True)

apply_theme()

# ---------- OpenAI ----------
def call_openai_chat(messages, model=DEFAULT_MODEL, temperature=0.3, max_tokens=900, api_key=None):
    use_key = (api_key or os.getenv("OPENAI_API_KEY","").strip())
    if not use_key:
        raise RuntimeError("OPENAI_API_KEY not set")
    try:
        from openai import OpenAI
        client = OpenAI(api_key=use_key)
        res = client.chat.completions.create(
            model=model, messages=messages, temperature=temperature, max_tokens=max_tokens
        )
        return res.choices[0].message.content
    except Exception as e:
        raise RuntimeError(f"OpenAI call failed: {e}")

# ---------- DB ----------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False); conn.row_factory = sqlite3.Row; return conn

def init_db():
    conn = get_conn(); cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT UNIQUE, password_hash BLOB, is_admin INTEGER DEFAULT 1, created_at TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS clients (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT, industry TEXT, contact_person TEXT, phone TEXT, email TEXT, location TEXT, budget_monthly REAL, goals TEXT, main_idea TEXT, platforms TEXT, competitors TEXT, notes TEXT, created_at TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS requirements (id INTEGER PRIMARY KEY AUTOINCREMENT, client_id INTEGER, role TEXT DEFAULT 'user', content TEXT, created_at TEXT)""")
    conn.commit(); conn.close()

def count_users():
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM users"); c = cur.fetchone()["c"]
    conn.close(); return c

def get_user_by_email(email):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email=?", (email,)); row = cur.fetchone()
    conn.close(); return row

def create_user(name, email, password):
    conn = get_conn(); cur = conn.cursor()
    pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    cur.execute("INSERT INTO users (name,email,password_hash,is_admin,created_at) VALUES (?,?,?,?,?)",
                (name, email, pw_hash, 1, datetime.datetime.utcnow().isoformat()))
    conn.commit(); conn.close()

def set_user_password(user_id, new_password):
    conn = get_conn(); cur = conn.cursor()
    pw_hash = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt())
    cur.execute("UPDATE users SET password_hash=? WHERE id=?", (pw_hash, user_id))
    conn.commit(); conn.close()

def verify_password(email, password):
    row = get_user_by_email(email)
    if not row: return None
    if bcrypt.checkpw(password.encode("utf-8"), row["password_hash"]): return row
    return None

def add_client(user_id, data: dict):
    cols = ["user_id","name","industry","contact_person","phone","email","location","budget_monthly","goals","main_idea","platforms","competitors","notes","created_at"]
    vals = [user_id, (data.get("name") or "").strip(), (data.get("industry") or "").strip(),
            (data.get("contact_person") or "").strip(), "", "", (data.get("location") or "").strip(),
            float(data.get("budget_monthly") or 0), (data.get("goals") or "").strip(),
            (data.get("main_idea") or "").strip(), (data.get("platforms") or "").strip(),
            (data.get("competitors") or "").strip(), "", datetime.datetime.utcnow().isoformat()]
    conn = get_conn(); cur = conn.cursor()
    cur.execute(f"INSERT INTO clients ({','.join(cols)}) VALUES ({','.join(['?']*len(vals))})", vals)
    conn.commit(); cid = cur.lastrowid; conn.close(); return cid

def list_clients(user_id):
    if not user_id: return pd.DataFrame(columns=["id","name","industry","budget_monthly","location","created_at"])
    conn = get_conn()
    df = pd.read_sql_query("SELECT id,name,industry,budget_monthly,location,created_at FROM clients WHERE user_id=? ORDER BY created_at DESC", conn, params=(user_id,))
    conn.close(); return df

def get_client(client_id, user_id):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT * FROM clients WHERE id=? AND user_id=?", (client_id, user_id))
    row = cur.fetchone(); conn.close(); return row

def update_client(client_id, user_id, data: dict):
    conn = get_conn(); cur = conn.cursor()
    fields = ["name","industry","contact_person","phone","email","location","budget_monthly","goals","main_idea","platforms","competitors","notes"]
    data = data.copy(); data["phone"]=""; data["email"]=""; data["notes"]=""
    set_clause = ",".join([f"{f}=?" for f in fields])
    vals = [data.get(f, "") for f in fields] + [client_id, user_id]
    cur.execute(f"UPDATE clients SET {set_clause} WHERE id=? AND user_id=?", vals)
    conn.commit(); conn.close()

def delete_client(user_id: int, client_id: int) -> bool:
    if not user_id or not client_id: return False
    conn = get_conn(); cur = conn.cursor()
    cur.execute("SELECT id FROM clients WHERE id=? AND user_id=?", (client_id, user_id))
    if not cur.fetchone(): conn.close(); return False
    cur.execute("DELETE FROM requirements WHERE client_id=?", (client_id,))
    cur.execute("DELETE FROM clients WHERE id=?", (client_id,))
    conn.commit(); conn.close(); return True

def add_chat_message(client_id, role, content):
    if not content or not str(content).strip(): return
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO requirements (client_id,role,content,created_at) VALUES (?,?,?,?)",
                (client_id, role, str(content).strip(), datetime.datetime.utcnow().isoformat()))
    conn.commit(); conn.close()

def list_chat_messages(client_id, limit=None):
    if not client_id: return pd.DataFrame(columns=["id","role","content","created_at"])
    conn = get_conn()
    df = pd.read_sql_query("SELECT id,role,content,created_at FROM requirements WHERE client_id=? ORDER BY id ASC", conn, params=(client_id,))
    conn.close()
    if limit and len(df) > limit: return df.tail(limit).reset_index(drop=True)
    return df

def clear_chat(client_id):
    if not client_id: return
    conn = get_conn(); cur = conn.cursor()
    cur.execute("DELETE FROM requirements WHERE client_id=?", (client_id,))
    conn.commit(); conn.close()

def delete_account_and_all_data(user_id):
    if not user_id: return
    conn = get_conn(); cur = conn.cursor()
    cur.execute("DELETE FROM requirements WHERE client_id IN (SELECT id FROM clients WHERE user_id=?)", (user_id,))
    cur.execute("DELETE FROM clients WHERE user_id=?", (user_id,))
    cur.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit(); conn.close()

# ---------- Auth helpers ----------
def get_current_user() -> Optional[Dict[str, Any]]:
    u = st.session_state.get("user")
    if u is None: return None
    if isinstance(u, dict): return u
    try: return dict(u)
    except Exception: return None

def get_current_user_id() -> Optional[int]:
    u = get_current_user()
    try: return int(u.get("id")) if u and "id" in u else None
    except Exception: return None

def require_login() -> int:
    uid = get_current_user_id()
    if not uid:
        st.warning("Please log in."); st.session_state["page"]="login"; st.stop()
    return uid

# ---------- UI helpers ----------
def show_logo(width: int = 48, container_width: bool = False):
    if LOGO_PATH.exists():
        if container_width:
            st.image(str(LOGO_PATH), width=180)  # fixed width (no use_container_width)
        else:
            st.image(str(LOGO_PATH), width=width)
    else:
        st.markdown("**MarketGPT CRM**")

def reset_nav():
    st.session_state["page"]="login"; st.session_state["client_id"]=None

def _safe_rerun():
    try: st.rerun()
    except Exception:
        try: st.experimental_rerun()
        except Exception: pass

def top_nav():
    cols = st.columns([1,1,1])
    with cols[0]:
        if st.button("⬅ Back to Client List"): st.session_state["page"]="home"
    with cols[1]: show_logo(width=46)
    with cols[2]:
        if st.button("Logout"):
            st.session_state["user"]=None; reset_nav()

def sidebar_menu():
    with st.sidebar:
        show_logo(container_width=True); st.markdown("---")
        if st.button("🏠 Go to Home"): st.session_state["page"]="home"
        st.markdown("---")
        user = get_current_user()
        if user:
            st.markdown(f"**Logged in as:** {user.get('name','')}  \n**Email:** {user.get('email','')}")
            with st.expander("Danger Zone — Delete Account", expanded=False):
                st.caption("This permanently deletes the admin account and ALL data (clients, chats). Registration will be re-enabled.")
                confirm = st.text_input("Type DELETE to confirm")
                if st.button("Delete Account Permanently"):
                    uid = get_current_user_id()
                    if confirm.strip().upper()=="DELETE" and uid:
                        delete_account_and_all_data(uid); st.success("Deleted. Registration re-enabled.")
                        st.session_state["user"]=None; reset_nav()
                    else:
                        st.error("Confirmation mismatch. Type DELETE to proceed.")
        st.markdown("---"); st.caption("MarketGPT CRM (Admin Only)")

# ---------- Forms ----------
INDUSTRY_OPTIONS = ["Automotive","Beverages","Consumer Goods","E-commerce","Education","Finance","Healthcare","Hospitality","Legal","Manufacturing","Media & Entertainment","Non-Profit","Real Estate","Restaurants & Food","Retail","SaaS/Software","Services","Travel & Tourism","Other"]

def client_form(existing=None):
    if existing is not None and not isinstance(existing, dict): existing = dict(existing)
    st.write("**Client Details**")
    name = st.text_input("Client Name *", value=existing.get("name","") if existing else "")
    existing_industry = existing.get("industry","") if existing else ""
    if existing_industry and existing_industry in INDUSTRY_OPTIONS:
        idx = INDUSTRY_OPTIONS.index(existing_industry); industry_choice = st.selectbox("Industry", INDUSTRY_OPTIONS, index=idx); other_default=""
    elif existing_industry and existing_industry not in INDUSTRY_OPTIONS:
        industry_choice = st.selectbox("Industry", INDUSTRY_OPTIONS, index=INDUSTRY_OPTIONS.index("Other")); other_default=existing_industry
    else:
        industry_choice = st.selectbox("Industry", INDUSTRY_OPTIONS, index=0); other_default=""
    industry_other=""
    if industry_choice=="Other":
        industry_other = st.text_input("Specify Industry", value=other_default)

    contact_person = st.text_input("Contact Person", value=existing.get("contact_person","") if existing else "")
    location = st.text_input("Location", value=existing.get("location","") if existing else "")
    budget_monthly = st.number_input("Monthly Budget (₹) (optional)", min_value=0.0, step=1000.0, value=float(existing.get("budget_monthly",0.0)) if existing else 0.0)
    goals = st.text_area("Primary Goals", value=existing.get("goals","") if existing else "")
    main_idea = st.text_area("Main Idea / Core Message", value=existing.get("main_idea","") if existing else "")
    platforms = st.text_input("Platforms (comma-separated)", value=existing.get("platforms","") if existing else "")
    competitors = st.text_input("Competitors (comma-separated)", value=existing.get("competitors","") if existing else "")

    final_industry = industry_other.strip() if industry_choice=="Other" else industry_choice
    return {"name":name,"industry":final_industry,"contact_person":contact_person,"phone":"","email":"","location":location,"budget_monthly":budget_monthly,"goals":goals,"main_idea":main_idea,"platforms":platforms,"competitors":competitors,"notes":""}

# ---------- Full-history reporting ----------
MARKETGPT_RULES = """
MarketGPT Rules (marketing-only)
- Stay strictly within marketing topics; if asked outside, refuse and refocus on marketing.
- Ask pointed discovery questions based on the client's industry and goals.
- Give actionable, platform-specific suggestions (organic + paid).
- Specify audience targeting, placements, creative specs, and posting cadences.
- Flag missing budgets; proceed with reasonable assumptions if needed.
- Push back on unrealistic asks; propose practical alternatives.
"""

def build_chat_system_prompt(client_row):
    return f"""
You are MarketGPT (chat mode), an AI marketing strategist.
- Stay strictly within marketing topics; refuse and refocus if asked outside marketing.
- Use the client's profile below to ask pointed, domain-specific questions.
- Help the user refine requirements; do NOT produce a full plan unless explicitly asked.
- Be concise, professional, and implementation-minded.

{MARKETGPT_RULES}
"""

def build_chat_context_message(client_row):
    ctx = {
        "client_profile": {
            "name": client_row["name"],
            "industry": client_row["industry"],
            "location": client_row["location"],
            "budget_monthly": client_row["budget_monthly"],
            "goals": client_row["goals"],
            "main_idea": client_row["main_idea"],
            "platforms": [s.strip() for s in ((client_row["platforms"] or "")).split(",") if s.strip()],
            "competitors": [s.strip() for s in ((client_row["competitors"] or "")).split(",") if s.strip()]
        }
    }
    return json.dumps(ctx, ensure_ascii=False, indent=2)

def _transcript_from_messages(df: pd.DataFrame) -> str:
    lines = []
    for _, r in df.iterrows():
        ts = r.get("created_at","") or ""
        role = r.get("role","user")
        content = str(r.get("content","")).strip()
        lines.append(f"[{ts}] {role.upper()}: {content}")
    return "\n".join(lines)

def _chunk_text(text: str, max_chars: int = 8000) -> List[str]:
    if len(text) <= max_chars: return [text]
    chunks=[]; start=0
    while start < len(text):
        end = min(start+max_chars, len(text))
        cut = text.rfind("\n\n", start, end)
        if cut == -1 or cut <= start + int(0.5*max_chars): cut = end
        chunks.append(text[start:cut]); start = cut
    return chunks

def _summarize_chunk(chunk: str) -> str:
    try:
        return call_openai_chat(
            [
                {"role":"system","content":"You are a precise marketing analyst. Summarize faithfully with bullet points and preserve concrete details (budgets, platforms, timelines, KPIs)."},
                {"role":"user","content":f"Summarize the following conversation slice:\n\n{chunk}"}
            ],
            model=REPORT_MODEL, temperature=0.2, max_tokens=900
        )
    except Exception as e:
        return f"(summary unavailable due to error: {e})"

def build_full_history_report_md(client_row, df_msgs: pd.DataFrame) -> str:
    transcript = _transcript_from_messages(df_msgs)
    chunks = _chunk_text(transcript, max_chars=8000)
    summaries = [_summarize_chunk(c) for c in chunks]
    combined = "\n\n".join(f"Chunk {i+1} Summary:\n{ps}" for i, ps in enumerate(summaries))
    try:
        final_md = call_openai_chat(
            [
                {"role":"system","content":"You are MarketGPT, producing a polished marketing report for a client. Write clean Markdown with headings, subheadings, checklists, and tables as needed."},
                {"role":"user","content":f"""Client Profile:
Name: {client_row['name']}
Industry: {client_row['industry']}
Location: {client_row['location']}
Budget (₹): {client_row['budget_monthly']}
Goals: {client_row['goals']}
Main Idea: {client_row['main_idea']}
Platforms: {client_row['platforms']}
Competitors: {client_row['competitors']}

Conversation Summaries (chronological):
{combined}

Synthesize a cohesive **MARKETING REPORT** with:
1) Executive Summary
2) Objectives & KPIs
3) Audience & Positioning
4) Strategy (Organic + Paid) with channel tactics
5) Creatives & Messaging
6) Budget Split & Timeline (table with % and ₹ if possible)
7) Measurement Plan
8) Risks & Next Actions
Use concise bullets; INR where relevant."""}
            ],
            model=REPORT_MODEL, temperature=0.2, max_tokens=900
        )
    except Exception as e:
        final_md = f"(final synthesis unavailable due to error: {e})"
    return final_md

# ---------- Visual render helpers ----------
def extract_kpis(md: str) -> List[str]:
    m = re.search(r"Objectives\s*&\s*KPIs.*?(?:\n|$)(.*?)(?:\n\s*##|\Z)", md, flags=re.IGNORECASE|re.DOTALL)
    if not m: return []
    section = m.group(1)
    bullets = re.findall(r"^\s*[-*]\s+(.*)", section, flags=re.MULTILINE)
    return [b.strip() for b in bullets][:3]

def find_budget_table(md: str) -> Optional[pd.DataFrame]:
    tables = re.findall(r"((?:^\|.*\n)+)", md, flags=re.MULTILINE)
    for t in tables:
        lines = [ln.strip() for ln in t.strip().splitlines() if ln.strip().startswith("|")]
        if len(lines) < 2: continue
        headers = [h.strip().strip("|").strip() for h in lines[0].split("|") if h.strip()]
        if not any("channel" in h.lower() for h in headers): continue
        if not any("%" in h or "percent" in h.lower() for h in headers): continue
        rows=[]
        for ln in lines[2:]:
            cols=[c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cols)!=len(headers): continue
            rows.append(dict(zip(headers, cols)))
        if rows:
            df = pd.DataFrame(rows)
            col_map = {}
            for h in headers:
                hl = h.lower()
                if "channel" in hl: col_map[h]="Channel"
                elif "%" in h or "percent" in hl: col_map[h]="Percent"
                elif "inr" in hl or "amount" in hl or "budget" in hl: col_map[h]="INR"
            df = df.rename(columns=col_map)
            if "Percent" in df.columns:
                def to_num(x): 
                    x = re.sub(r"[^\d.]", "", str(x)); return float(x) if x else 0.0
                df["Percent"]=df["Percent"].apply(to_num)
            if "INR" in df.columns:
                def to_inr(x): 
                    x = re.sub(r"[^\d.]", "", str(x)); return float(x) if x else 0.0
                df["INR"]=df["INR"].apply(to_inr)
            cols = ["Channel"] + [c for c in ["Percent","INR"] if c in df.columns]
            return df[cols]
    return None

def kpi_cards(kpis: List[str]):
    st.markdown("<div class='kpi-grid'>", unsafe_allow_html=True)
    pad = 3 - len(kpis); kpis = kpis + ["—"]*pad
    for i, k in enumerate(kpis[:3]):
        st.markdown("<div class='kpi'>", unsafe_allow_html=True)
        st.markdown(f"<div class='h'>KPI {i+1}</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='v'>{html.escape(k)}</div>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

def checklist(md: str, title: str, pattern: str):
    m = re.search(pattern, md, flags=re.IGNORECASE|re.DOTALL)
    if not m: return
    sec = m.group(1)
    items = re.findall(r"^\s*[-*]\s+(.*)", sec, flags=re.MULTILINE)[:8]
    if not items: return
    st.markdown(f"<div class='card'><div style='font-weight:700; margin-bottom:10px;'>{html.escape(title)}</div>", unsafe_allow_html=True)
    st.markdown("<div class='checklist'>", unsafe_allow_html=True)
    for it in items:
        st.markdown(f"<div class='item'>✅ <div>{html.escape(it)}</div></div>", unsafe_allow_html=True)
    st.markdown("</div></div>", unsafe_allow_html=True)

def timeline_badges(md: str):
    m = re.search(r"(?:Timeline|Roadmap).*?(?:\n|$)(.*?)(?:\n\s*##|\Z)", md, flags=re.IGNORECASE|re.DOTALL)
    if not m: return
    sec = m.group(1)
    steps = re.findall(r"(Q[1-4]\s*\d{4}|Week\s*\d+|Month\s*\d+|Phase\s*\d+|[A-Za-z]{3,9}\s*\d{4})", sec)
    if not steps: return
    st.markdown("<div class='card'><div style='font-weight:700; margin-bottom:10px;'>Timeline</div>", unsafe_allow_html=True)
    st.markdown("<div class='timeline'>", unsafe_allow_html=True)
    for s in steps[:10]:
        st.markdown(f"<div class='step'>{html.escape(s)}</div>", unsafe_allow_html=True)
    st.markdown("</div></div>", unsafe_allow_html=True)

# Chart rendering with toggle (matplotlib only, one chart per plot)
def render_budget_chart(df: pd.DataFrame, chart_type: str):
    import matplotlib.pyplot as plt
    measure = "Percent" if "Percent" in df.columns else "INR"
    x = df["Channel"]; y = df[measure]

    fig, ax = plt.subplots()
    if chart_type == "Bar":
        ax.bar(x, y)
        ax.set_xlabel("Channel"); ax.set_ylabel(measure); ax.set_title("Budget Split")
        plt.xticks(rotation=30, ha="right")
    elif chart_type == "Horizontal Bar":
        ax.barh(x, y)
        ax.set_ylabel("Channel"); ax.set_xlabel(measure); ax.set_title("Budget Split")
    elif chart_type in ("Pie", "Donut"):
        ax.pie(y, labels=x, autopct="%1.1f%%")
        ax.set_title("Budget Split")
        if chart_type == "Donut":
            centre_circle = plt.Circle((0,0), 0.55, fc='white')
            fig.gca().add_artist(centre_circle)
    st.pyplot(fig)


def render_visual_report(client_row: Dict[str, Any], final_md: str):
    meta_title = f"Marketing Report — {client_row['name']}"
    meta_gen = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')

    st.markdown("<div class='report-wrap'>", unsafe_allow_html=True)
    st.markdown(f"<div class='report-title'>{html.escape(meta_title)}</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='report-sub'>Generated: {html.escape(meta_gen)}</div>", unsafe_allow_html=True)
    st.markdown("<div class='pill'>Full History</div><div class='pill'>Visual</div><div class='pill'>Markdown</div>", unsafe_allow_html=True)

    # Context
    st.markdown("<div class='card'><div style='font-weight:700; margin-bottom:10px;'>Context</div>", unsafe_allow_html=True)
    st.markdown("<div class='kv'>", unsafe_allow_html=True)
    ctx = {
        "Industry": client_row['industry'],
        "Location": client_row['location'],
        "Budget (₹)": client_row['budget_monthly'],
        "Goals": client_row['goals'],
        "Main Idea": client_row['main_idea'],
        "Platforms": client_row['platforms'],
        "Competitors": client_row['competitors'],
    }
    for k, v in ctx.items():
        st.markdown(f"<div>{html.escape(str(k))}</div><div>{html.escape(str(v or '—'))}</div>", unsafe_allow_html=True)
    st.markdown("</div></div>", unsafe_allow_html=True)

    # KPIs
    kpis = extract_kpis(final_md)
    if kpis:
        st.markdown("<div class='card'><div style='font-weight:700; margin-bottom:10px;'>Top KPIs</div>", unsafe_allow_html=True)
        kpi_cards(kpis)
        st.markdown("</div>", unsafe_allow_html=True)

    # Checklists & Timeline
    checklist(final_md, "Next Actions", r"Next\s*Actions.*?(?:\n|$)(.*?)(?:\n\s*##|\Z)")
    checklist(final_md, "Risks", r"Risks.*?(?:\n|$)(.*?)(?:\n\s*##|\Z)")
    timeline_badges(final_md)

    # Budget chart + toggle
    df_budget = find_budget_table(final_md)
    if df_budget is not None and not df_budget.empty:
        st.markdown("<div class='card'><div style='font-weight:700; margin-bottom:10px;'>Budget Split</div>", unsafe_allow_html=True)
        chart_type = st.radio("Chart Type", ["Bar","Horizontal Bar","Pie","Donut"], horizontal=True, key="budget_chart_type")
        render_budget_chart(df_budget, chart_type)
        st.markdown("</div>", unsafe_allow_html=True)

    # Strategy & Plan
    st.markdown("<div class='card'><div style='font-weight:700; margin-bottom:10px;'>📊 Strategy & Plan</div>", unsafe_allow_html=True)
    st.markdown(final_md)
    st.markdown("</div>", unsafe_allow_html=True)

    # Exports
    txt = f"""{meta_title}

Generated: {meta_gen}

Context:
""" + "\\n".join([f"- {k}: {v}" for k, v in ctx.items()]) + "\\n\\n" + final_md
    st.markdown("<div class='cta-row'>", unsafe_allow_html=True)
    st.download_button("⬇ Download Markdown", data=final_md.encode("utf-8"), file_name="report.md", mime="text/markdown")
    st.download_button("⬇ Download TXT", data=txt.encode("utf-8"), file_name="report.txt", mime="text/plain")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("</div>", unsafe_allow_html=True)

# ---------- Pages ----------
def page_login():
    st.title("Admin Login")
    total_users = count_users()
    tabs = ["Login", "Forgot Password"] if total_users > 0 else ["Login", "Register (first admin only)", "Forgot Password"]
    tab_objs = st.tabs(tabs)

    with tab_objs[0]:
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        if st.button("Login", type="primary"):
            user = verify_password(email, password)
            if user:
                st.success("Login successful")
                st.session_state["user"] = dict(user)
                st.session_state["page"] = "home"
            else:
                st.error("Invalid email or password")

    if total_users == 0:
        with tab_objs[1]:
            st.subheader("Create the first (and only) admin account")
            st.markdown("- Email must contain **'@'**\n- Password must be **≥8 chars**, include **1 uppercase** and **1 special**")
            name = st.text_input("Name", key="reg_name")
            email_r = st.text_input("Email", key="reg_email")
            pw1 = st.text_input("Password", type="password", key="reg_pw1")
            pw2 = st.text_input("Confirm Password", type="password", key="reg_pw2")
            if st.button("Register Admin"):
                if not name or not email_r or not pw1 or not pw2:
                    st.error("All fields are required.")
                elif "@" not in email_r:
                    st.error("Enter a valid email (e.g., name@example.com).")
                else:
                    if len(pw1)<8 or not any(c.isupper() for c in pw1) or not any(not c.isalnum() for c in pw1):
                        st.error("Password must be ≥8 chars with 1 uppercase & 1 special.")
                    elif pw1 != pw2:
                        st.error("Passwords do not match.")
                    elif get_user_by_email(email_r):
                        st.error("Email already registered.")
                    else:
                        try:
                            create_user(name, email_r, pw1); st.success("Registration successful. Please log in.")
                        except Exception as e:
                            st.error(f"Registration failed: {e}")
        fp_tab = tab_objs[2]
    else:
        fp_tab = tab_objs[1]

    with fp_tab:
        st.subheader("Forgot Password (no data loss)")
        st.caption("Enter the registered email and set a new password.")
        fp_email = st.text_input("Registered Email", key="fp_email")
        np1 = st.text_input("New Password", type="password", key="fp_np1")
        np2 = st.text_input("Confirm New Password", type="password", key="fp_np2")
        if st.button("Reset Password"):
            u = get_user_by_email(fp_email)
            if not u: st.error("No account found with this email.")
            else:
                if len(np1)<8 or not any(c.isupper() for c in np1) or not any(not c.isalnum() for c in np1):
                    st.error("Password must be ≥8 chars with 1 uppercase & 1 special.")
                elif np1 != np2:
                    st.error("New passwords do not match.")
                else:
                    try: set_user_password(u["id"], np1); st.success("Password updated. You can now log in.")
                    except Exception as e: st.error(f"Failed to reset password: {e}")

def page_home():
    user_id = require_login()
    top_nav()
    st.title("Client List")
    query = st.text_input("🔍 Search clients by name or industry")

    if "recent_clients" not in st.session_state: st.session_state["recent_clients"] = []

    if st.session_state["recent_clients"]:
        st.subheader("🕘 Recently Opened")
        for rc in st.session_state["recent_clients"][-5:][::-1]:
            label = f"Open: {rc['name']} (#{rc['id']})"
            if st.button(label, key=f"recent_{rc['id']}"):
                st.session_state["client_id"] = rc["id"]; st.session_state["page"] = "client_detail"; return

    col1, col2, col3 = st.columns([1,1,1])
    with col1:
        if st.button("➕ Add Client", type="primary", key="home_add_client"):
            st.session_state["page"] = "add_client"; st.stop()
    with col2:
        st.write("")
        with st.expander("🗑️ Delete Client", expanded=False):
            df_all = list_clients(user_id)
            if df_all.empty:
                st.info("No clients to delete.")
            else:
                options = {f"{r['name']} (#{int(r['id'])})": int(r['id']) for _, r in df_all.iterrows()}
                label = st.selectbox("Select client", list(options.keys()), key="home_del_select")
                confirm_text = st.text_input('Type DELETE to confirm', key="home_del_confirm")
                if st.button("Confirm Delete", key="home_del_confirm_btn"):
                    if confirm_text.strip().upper()!="DELETE":
                        st.error("Confirmation mismatch. Type DELETE to proceed.")
                    else:
                        ok = delete_client(user_id, options[label])
                        if ok:
                            rc = st.session_state.get("recent_clients", [])
                            st.session_state["recent_clients"] = [e for e in rc if e.get("id") != options[label]]
                            st.success(f"Deleted {label}."); _safe_rerun()
                        else:
                            st.error("Delete failed (not found or access denied).")
    with col3:
        if st.button("🔁 Refresh List", key="home_refresh_list"): _safe_rerun()

    df = list_clients(user_id)
    if query:
        q = query.lower().strip()
        df = df[df.apply(lambda r: q in str(r["name"]).lower() or q in str(r["industry"]).lower(), axis=1)]
    if df.empty:
        st.info("No matching clients. Add a new one.")
    else:
        st.dataframe(df, hide_index=True)  # no use_container_width
        st.caption("Click a client below to open details:")
        for _, row in df.iterrows():
            if st.button(f"Open: {row['name']} (#{row['id']})", key=f"open_{row['id']}"):
                st.session_state["client_id"] = int(row["id"])
                entry = {"id": int(row["id"]), "name": str(row["name"])}
                st.session_state["recent_clients"] = [e for e in st.session_state["recent_clients"] if e["id"] != entry["id"]]
                st.session_state["recent_clients"].append(entry)
                st.session_state["page"] = "client_detail"; return

def page_add_client():
    user_id = require_login()
    top_nav()
    st.title("Add Client")
    data = client_form()
    cols = st.columns([1,1,6])
    with cols[0]:
        if st.button("💾 Save Client", type="primary"):
            if not data["name"]: st.error("Client name is required.")
            else:
                client_id = add_client(user_id, data); st.success(f"Client created (ID: {client_id}).")
    with cols[1]:
        if st.button("Back to Client List"): st.session_state["page"] = "home"

def page_client_detail():
    user_id = require_login()
    top_nav()
    client_id = st.session_state.get("client_id")
    if not client_id:
        st.warning("No client selected."); st.session_state["page"]="home"; return
    row = get_client(client_id, user_id)
    if not row:
        st.error("Client not found or access denied."); st.session_state["page"]="home"; return

    st.title(f"Client: {row['name']} (#{row['id']})")
    st.caption("Update details and chat with AI to refine requirements.")
    updated = client_form(existing=row)

    st.markdown("---")
    st.subheader("💬 Requirements Chat (AI-powered)")
    chat_df = list_chat_messages(client_id, limit=200)
    for _, m in chat_df.iterrows():
        with st.chat_message(m["role"]): st.markdown(m["content"])

    if "last_ai_reply" not in st.session_state: st.session_state["last_ai_reply"] = ""
    user_msg = st.chat_input("Type your requirement or question (marketing-only)...")
    if user_msg:
        add_chat_message(client_id, "user", user_msg)
        sys_prompt = build_chat_system_prompt(row); ctx_msg = build_chat_context_message(row)
        hist = list_chat_messages(client_id, limit=50)
        msgs = [{"role":"system","content":sys_prompt},{"role":"user","content":ctx_msg}]
        for _, h in hist.iterrows():
            if h["role"] in ("user","assistant"): msgs.append({"role":h["role"],"content":h["content"]})
        try:
            reply = call_openai_chat(msgs, model=DEFAULT_MODEL, temperature=0.2, max_tokens=900)
            st.session_state["last_ai_reply"] = reply; add_chat_message(client_id, "assistant", reply)
            with st.chat_message("assistant"): st.markdown(reply)
        except Exception as e:
            st.error(f"Chat error: {e}")

    st.markdown("---")
    colA, colB = st.columns([1,1])
    with colA:
        if st.button("💾 Update Client", type="primary"):
            update_client(client_id, user_id, updated); st.success("Client updated.")
    with colB:
        if st.button("Back to Client List"): st.session_state["page"] = "home"

def main():
    init_db(); sidebar_menu()
    if "page" not in st.session_state: st.session_state["page"]="login"
    if "user" not in st.session_state: st.session_state["user"]=None

    page = st.session_state["page"]
    if page=="login": page_login()
    elif page=="home": page_home()
    elif page=="add_client": page_add_client()
    elif page=="client_detail": page_client_detail()
    else:
        st.session_state["page"]="login"; page_login()

if __name__ == "__main__":
    main()
