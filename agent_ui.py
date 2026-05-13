# agent_ui.py
from __future__ import annotations
import os, sys, subprocess, json, time, pathlib, threading, queue, signal
from datetime import datetime
from typing import List, Dict, Any, Optional

import streamlit as st

# =========================
# Persistencia de sesiones
# =========================
SESS_DIR = pathlib.Path("agent_sessions")
SESS_DIR.mkdir(exist_ok=True)

def _new_session_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def save_event(sid: str, role: str, content: str, meta: dict | None = None) -> None:
    f = SESS_DIR / f"{sid}.jsonl"
    rec = {"ts": time.time(), "role": role, "content": content, "meta": meta or {}}
    with f.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

def load_session(sid: str) -> List[Dict[str, Any]]:
    f = SESS_DIR / f"{sid}.jsonl"
    if not f.exists():
        return []
    with f.open("r", encoding="utf-8") as fh:
        return [json.loads(x) for x in fh]

def list_sessions() -> List[str]:
    return sorted([p.stem for p in SESS_DIR.glob("*.jsonl")], reverse=True)

def summarize(messages: List[Dict[str, Any]], max_chars: int = 1200) -> str:
    if not messages:
        return ""
    goal = next(
        (m["content"] for m in messages
         if m.get("role") == "user" and m.get("meta", {}).get("kind") == "goal"),
        ""
    )
    tail = messages[-10:]
    flat = "\n".join(f"[{m['role']}] {m['content']}" for m in tail)
    blob = f"Objetivo original:\n{goal}\n\nResumen de últimos intercambios:\n{flat}"
    return blob if len(blob) <= max_chars else blob[-max_chars:]

# =========================
# UI - Estado y Defaults
# =========================
st.set_page_config(page_title="TrailBot Dev-Agent UI", layout="wide")
st.title("🧪 TrailBot Dev-Agent (Local)")

DEFAULT_REPO = r"C:\Users\Fran\Desktop\PYTHON\_Trailing\- MODULAR\- Legacy_bot"
DEFAULT_OLLAMA = "http://127.0.0.1:11434"
PLANNER_CHOICES = ["qwen3-coder:30b", "qwen2.5-coder:7b", "llama3.1:70b-instruct"]
EXEC_CHOICES = ["ollama/qwen3:8b", "ollama/llama3.1:8b-instruct"]
EMBED_CHOICES = ["nomic-embed-text", "all-minilm"]

# Estado
ss = st.session_state
ss.setdefault("repo_dir", DEFAULT_REPO)
ss.setdefault("ollama_base", DEFAULT_OLLAMA)
ss.setdefault("planner_model", "qwen2.5-coder:7b")     # por defecto: liviano
ss.setdefault("exec_model", "ollama/qwen3:8b")
ss.setdefault("embed_model", "nomic-embed-text")
ss.setdefault("alpha_env", "mock")
ss.setdefault("data_source", "mainnet")
ss.setdefault("dry_run", True)
ss.setdefault("proc", None)              # Popen
ss.setdefault("stop_requested", False)   # flag de stop
ss.setdefault("last_output_ts", 0.0)     # para watchdog
WATCHDOG_IDLE_SEC = 900                  # 15 min sin output -> kill

# =========================
# Sidebar: sesiones + entorno
# =========================
with st.sidebar:
    st.markdown("### Sesiones")
    sessions = ["(nueva)"] + list_sessions()
    selected = st.selectbox("Continuar sesión", sessions, index=0)
    use_memory = st.checkbox("Inyectar memoria de la sesión", value=True)
    k_last = st.number_input("Últimos turnos a inyectar", 3, 50, 8, step=1)

    st.markdown("---")
    st.markdown("### Entorno de ejecución")
    repo_dir = st.text_input("Ruta del repo", value=ss.repo_dir)
    ollama_base = st.text_input("OLLAMA_API_BASE", value=ss.ollama_base)

    planner = st.selectbox("Planner", PLANNER_CHOICES,
                           index=max(0, PLANNER_CHOICES.index(ss.planner_model)
                                     if ss.planner_model in PLANNER_CHOICES else 1))
    executor = st.selectbox("Executor", EXEC_CHOICES,
                            index=max(0, EXEC_CHOICES.index(ss.exec_model)
                                      if ss.exec_model in EXEC_CHOICES else 0))
    embed = st.selectbox("Embed Model", EMBED_CHOICES,
                         index=max(0, EMBED_CHOICES.index(ss.embed_model)
                                   if ss.embed_model in EMBED_CHOICES else 0))

    st.markdown("---")
    alpha_env = st.selectbox("ORDERS (ALPHA_ENV)", ["mock", "paper", "testnet", "live"],
                             index=["mock","paper","testnet","live"].index(ss.alpha_env))
    data_source = st.selectbox("DATA_SOURCE (market)", ["mainnet", "testnet"],
                               index=["mainnet","testnet"].index(ss.data_source))
    dry_run = st.checkbox("DRY_RUN=1", value=ss.dry_run)
    dotenv = st.text_input("DOTENV_PATH (opcional)", value=os.environ.get("DOTENV_PATH", ""))

    st.markdown("---")
    extra_env_text = st.text_area("ENV extra (KEY=VALUE por línea, opcional)",
                                  value="", placeholder="EJEMPLO_VAR=valor\nOTRA=1", height=100)

# Persistir UI state
ss.repo_dir = repo_dir
ss.ollama_base = ollama_base
ss.planner_model = planner
ss.exec_model = executor
ss.embed_model = embed
ss.alpha_env = alpha_env
ss.data_source = data_source
ss.dry_run = dry_run

# =========================
# Main panel
# =========================
colL, colR = st.columns([3, 2], gap="large")

with colL:
    st.subheader("🎯 Objetivo para el agente")
    default_goal = (
        "Agregar adapters públicos de market data (mainnet/testnet) sin API keys, "
        "rutear por DATA_SOURCE, robustecer price_manager con try/except y last_poll_error, "
        "añadir comando 'diag data' y 'diag book', y crear tests de smoke para: "
        "(a) cachea precio en <= 6 s, (b) diag book devuelve bid/ask/mid, "
        "(c) pending->armed al cruzar activation por price o HIGH, "
        "(d) SL/trailing dispara por price o LOW. "
        "Mantener ORDERS en testnet/DRY_RUN; DATA_SOURCE=mainnet por defecto en tests. "
        "Commit si pytest pasa."
    )
    goal = st.text_area("Especificá la tarea (planner + executor).", value=default_goal, height=160)

    run = st.button("▶ Ejecutar agente", disabled=ss.get("proc") is not None)
    stop = st.button("⏹ Detener agente", type="secondary", disabled=ss.get("proc") is None)

with colR:
    st.subheader("📜 Log (tail en vivo)")
    log = st.empty()
    st.subheader("🛠 Debug entorno (auto)")
    dbg = st.empty()

# =========================
# Helpers
# =========================
def parse_extra_env(text: str) -> Dict[str, str]:
    env = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env

def _models_installed() -> set[str]:
    try:
        out = subprocess.check_output(["ollama", "list"], text=True, stderr=subprocess.STDOUT)
        # primera palabra de cada línea es el nombre del modelo
        names = set()
        for line in out.splitlines():
            if not line.strip() or line.lower().startswith("name"):
                continue
            names.add(line.split()[0])
        return names
    except Exception:
        return set()

def _start_agent_process(repo_dir: str, env: Dict[str, str]) -> subprocess.Popen[str]:
    return subprocess.Popen(
        ["python", "dev_agent_trailbot.py"],
        cwd=repo_dir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )

def _kill_process_tree(p: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            # Enviar CTRL-BREAK (si es consola) y luego Terminate/Kill
            try:
                os.kill(p.pid, signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
            except Exception:
                pass
        p.terminate()
        try:
            p.wait(timeout=5)
        except Exception:
            p.kill()
    except Exception:
        pass

# =========================
# Ejecución / Stop
# =========================
if stop and ss.proc is not None:
    _kill_process_tree(ss.proc)
    ss.proc = None
    ss.stop_requested = False
    st.toast("Proceso detenido.", icon="🛑")

if run:
    if not pathlib.Path(repo_dir).exists():
        st.error("La ruta del repositorio no existe.")
    else:
        # aviso si el planner no está instalado
        have = _models_installed()
        if planner not in have:
            st.warning(f"El modelo de planner **{planner}** no está en `ollama list`. "
                       f"Considerá cambiarlo a `qwen2.5-coder:7b` o ejecutar previamente: "
                       f"`ollama pull {planner}`.")

        session_id = _new_session_id() if selected == "(nueva)" else selected

        save_event(session_id, "user", goal, meta={
            "kind": "goal",
            "models": {"planner": planner, "executor": executor, "embed": embed},
            "env": {"ALPHA_ENV": alpha_env, "DATA_SOURCE": data_source, "DRY_RUN": dry_run}
        })

        extra_ctx = ""
        if use_memory and selected != "(nueva)":
            msgs = load_session(selected)
            if msgs:
                resume = summarize(msgs)
                tail = msgs[-int(k_last):]
                tail_txt = "\n".join(f"[{m['role']}] {m['content']}" for m in tail)
                extra_ctx = f"\n\n[CONTEXTO PREVIO]\n{resume}\n\n[ÚLTIMOS TURNOS]\n{tail_txt}\n"

        env = os.environ.copy()
        env["OLLAMA_API_BASE"] = ollama_base
        env["DEV_AGENT_MODEL"] = planner
        env["AIDER_MODEL"] = executor
        env["DEV_AGENT_EMBED_MODEL"] = embed
        env["ALPHA_ENV"] = alpha_env
        env["DATA_SOURCE"] = data_source
        env["PYTHONIOENCODING"] = "utf-8"
        env["CHCP"] = "65001"
        # apuntar timeouts más amplios (algunos wrappers los respetan)
        env.setdefault("AIDER_LLM_API_TIMEOUT", "3600")
        env.setdefault("OLLAMA_KEEP_ALIVE", "5m")
        if dry_run:
            env["DRY_RUN"] = "1"
        if dotenv:
            env["DOTENV_PATH"] = dotenv
        env.update(parse_extra_env(extra_env_text))

        final_goal = goal + extra_ctx
        env["DEV_AGENT_GOAL"] = final_goal

        try:
            proc = _start_agent_process(repo_dir, env)
        except Exception as e:
            st.error(f"No se pudo lanzar el proceso: {e}")
        else:
            ss.proc = proc
            ss.stop_requested = False
            ss.last_output_ts = time.time()
            st.toast("Ejecutando dev_agent_trailbot.py…", icon="🚀")

# stream de salida + watchdog
proc: Optional[subprocess.Popen] = ss.get("proc")
if proc and proc.stdout:
    # leer unas pocas líneas por rerun para no bloquear
    lines = []
    for _ in range(200):
        line = proc.stdout.readline()
        if not line:
            break
        lines.append(line.rstrip())
    if lines:
        ss.last_output_ts = time.time()

    dbg.code(
        f"sys.executable = {sys.executable}\n"
        f"cwd UI         = {os.getcwd()}\n"
        f"repo_dir (UI)  = {ss.repo_dir}\n"
    )
    # mantener un tail corto
    tail = "\n".join(lines[-400:]) if lines else ""
    if tail:
        log.code(tail)

    # watchdog de inactividad
    idle = time.time() - ss.last_output_ts
    if idle > WATCHDOG_IDLE_SEC:
        _kill_process_tree(proc)
        ss.proc = None
        st.error(f"Sin salida por {WATCHDOG_IDLE_SEC}s. Proceso detenido por watchdog.")
    else:
        # si el proceso terminó, registrar RC
        rc = proc.poll()
        if rc is not None:
            save_event(
                _new_session_id() if selected == "(nueva)" else selected,
                "assistant",
                f"(rc={rc})\n" + (tail[-4000:] if tail else ""),
                meta={"kind": "log_tail", "cmd": "python dev_agent_trailbot.py"}
            )
            if rc == 0:
                st.success(f"OK (rc=0).")
            else:
                st.error(f"rc={rc}. Revisá el log.")
            ss.proc = None

# =========================
# Historial / Auditoría
# =========================
st.markdown("### 🗂️ Historial de sesiones (últimas 20)")
cols = st.columns([1, 3, 6])
cols[0].markdown("**ID**")
cols[1].markdown("**Último evento**")
cols[2].markdown("**Preview**")

for sid in list_sessions()[:20]:
    msgs = load_session(sid)
    last = msgs[-1]["content"] if msgs else "(vacío)"
    preview = last[:220] + ("..." if len(last) > 220 else "")
    cols = st.columns([1, 3, 6])
    cols[0].write(sid)
    cols[1].write(msgs[-1]["role"] if msgs else "—")
    cols[2].write(preview)

st.caption("Cada ejecución guarda el objetivo y el tail del log en agent_sessions/*.jsonl")
