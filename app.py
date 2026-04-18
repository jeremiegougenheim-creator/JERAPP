import os, requests, streamlit as st

# ── Clés API ─────────────────────────────────────────────────────────────────
def get_key(name):
    try:
        return st.secrets[name]
    except Exception:
        return os.getenv(name, "")

CHAIN = [
    ("openrouter", "meta-llama/llama-3.3-70b-instruct:free", "Llama 3.3 70B"),
    ("openrouter", "qwen/qwen3-70b:free",                     "Qwen 3 70B"),
    ("openrouter", "nvidia/nemotron-3-super-120b-a12b:free",  "Nemotron 3 Super"),
    ("openrouter", "minimax/minimax-m1",                      "MiniMax M1"),
    ("openrouter", "openrouter/elephant-alpha",               "Elephant Alpha"),
    ("groq",       "llama-3.3-70b-versatile",                 "Groq Llama 3.3"),
    ("cerebras",   "llama3.1-8b",                             "Cerebras Llama 3.1"),
]

SYSTEM_PROMPT = """You are an expert crypto analyst specialized in BTC and ETH perpetual futures.
You always:
- Analyze price action, key levels, and market structure.
- Mention dominant macro factors (CPI, FOMC, funding rate, open interest) when relevant.
- Give a clear directional bias (bullish/bearish/neutral) with a confidence score.
- End with a short actionable note for a discretionary scalper trading 5m/15m charts.
Answer in the same language as the user."""

AUTO = "⚡ Auto (best free chain)"
MANUAL_OPTS = [AUTO] + [f"{p.upper()} / {lbl}" for p, mid, lbl in CHAIN]

for k, v in [("msgs", []), ("metrics", {}), ("last_provider", ""), ("last_model", "")]:
    if k not in st.session_state:
        st.session_state[k] = v

def _call(provider, model_id, messages, temperature):
    OR_KEY = get_key("OPENROUTER_API_KEY")
    GR_KEY = get_key("GROQ_API_KEY")
    CB_KEY = get_key("CEREBRAS_API_KEY")

    if provider == "openrouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
        key = OR_KEY
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://poc-crypto-chat.streamlit.app",
            "X-Title": "CryptoCopilot POC",
        }
    elif provider == "groq":
        url = "https://api.groq.com/openai/v1/chat/completions"
        key = GR_KEY
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    else:
        url = "https://api.cerebras.ai/v1/chat/completions"
        key = CB_KEY
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    resp = requests.post(
        url,
        json={"model": model_id, "messages": messages,
              "temperature": temperature, "max_tokens": 1024},
        headers=headers,
        timeout=30,
    )
    data = resp.json()
    if resp.status_code != 200:
        err = data.get("error", {}).get("message", str(data)) if isinstance(data, dict) else str(data)
        raise RuntimeError(f"HTTP {resp.status_code}: {err}")

    usage = data.get("usage", {})
    content = data["choices"][0]["message"]["content"]
    mk = f"{provider}:{model_id}"
    m = st.session_state.metrics.get(mk, {
        "provider": provider, "model": model_id,
        "calls": 0, "tokens": 0, "last_status": None,
    })
    m["calls"] += 1
    m["tokens"] += usage.get("total_tokens",
        (usage.get("prompt_tokens", 0) or 0) + (usage.get("completion_tokens", 0) or 0))
    m["last_status"] = resp.status_code
    st.session_state.metrics[mk] = m
    return content

def dispatch(messages, selection, temperature):
    full_msgs = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
    errors = []

    if selection != AUTO:
        lbl = selection.split("/ ", 1)[1]
        provider, model_id, _ = next(c for c in CHAIN if c[2] == lbl)
        content = _call(provider, model_id, full_msgs, temperature)
        st.session_state.last_provider = provider
        st.session_state.last_model = model_id
        return content

    for provider, model_id, lbl in CHAIN:
        try:
            content = _call(provider, model_id, full_msgs, temperature)
            st.session_state.last_provider = provider
            st.session_state.last_model = model_id
            return content
        except Exception as e:
            errors.append(f"[{lbl}] {e}")

    raise RuntimeError("Tous les providers ont échoué:\n" + "\n".join(errors))

# ── UI ────────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="CryptoCopilot POC", page_icon="⚡", layout="wide")
st.markdown("""
<style>
[data-testid="stAppViewContainer"] { background: #0d0d0d; }
[data-testid="stSidebar"] { background: #111; border-right: 1px solid #222; }
.stChatMessage { background: #141414 !important; border-radius: 10px !important; }
.badge { font-size:11px; padding:2px 10px; border-radius:20px;
         background:#1a2a1a; color:#2ecc71; border:1px solid #2ecc71;
         margin-top:6px; display:inline-block; }
</style>
""", unsafe_allow_html=True)

st.markdown("## ⚡ CryptoCopilot POC")
st.caption("Analyste BTC/ETH perps · Fallback auto : Llama 3.3 → Qwen 3 → Nemotron → MiniMax → Elephant → Groq → Cerebras")

with st.sidebar:
    st.markdown("### ⚙️ Modèle")
    selection   = st.selectbox("", MANUAL_OPTS, index=0, label_visibility="collapsed")
    temperature = st.slider("Température", 0.0, 1.2, 0.5, 0.05)

    st.markdown("---")
    st.markdown("### 📊 Monitoring")
    if st.session_state.metrics:
        import pandas as pd
        rows = [{
            "Provider": v["provider"],
            "Modèle":   v["model"].split("/")[-1],
            "Appels":   v["calls"],
            "Tokens":   v["tokens"],
            "Status":   v["last_status"],
        } for v in st.session_state.metrics.values()]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    else:
        st.info("Aucune requête envoyée.")

    st.markdown("---")
    if st.button("🗑️ Effacer le chat"):
        st.session_state.msgs = []
        st.session_state.metrics = {}
        st.rerun()

    st.markdown("---")
    st.markdown("**Chaîne de fallback**")
    for i, (p, mid, lbl) in enumerate(CHAIN, 1):
        st.markdown(f"{'🟢' if i <= 5 else '🔵'} `{i}.` {lbl}")

for msg in st.session_state.msgs:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            st.markdown(
                f'<div class="badge">✅ {msg.get("provider","?")} · {msg.get("model","?").split("/")[-1]}</div>',
                unsafe_allow_html=True)

if prompt := st.chat_input("Ex: Analyse BTC en 15m, donne le bias et les niveaux clés"):
    st.session_state.msgs.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        ph = st.empty()
        ph.markdown("⌛ Analyse en cours…")
        api_msgs = [{"role": m["role"], "content": m["content"]}
                    for m in st.session_state.msgs]
        try:
            answer = dispatch(api_msgs, selection, temperature)
            ph.markdown(answer)
            st.markdown(
                f'<div class="badge">✅ {st.session_state.last_provider} · {st.session_state.last_model.split("/")[-1]}</div>',
                unsafe_allow_html=True)
            st.session_state.msgs.append({
                "role": "assistant", "content": answer,
                "provider": st.session_state.last_provider,
                "model": st.session_state.last_model,
            })
        except Exception as e:
            ph.error(f"❌ Erreur: {e}")
