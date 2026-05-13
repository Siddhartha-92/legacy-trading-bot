# === dev_agent_trailbot.py ===
import os, sys, json, time, subprocess
from pathlib import Path
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_core.messages import HumanMessage
from langchain_community.vectorstores import FAISS
from langchain_community.document_loaders import DirectoryLoader, TextLoader

REPO_DIR   = Path(os.getcwd())
INDEX_DIR  = REPO_DIR / 'repo_index_trailbot'
OLLAMA_BASE= os.environ.get('OLLAMA_API_BASE', 'http://127.0.0.1:11434')
EMB_MODEL  = os.environ.get('DEV_AGENT_EMBED_MODEL', 'nomic-embed-text')
LLM_MODEL  = os.environ.get('DEV_AGENT_MODEL', 'qwen3-coder:30b')
AIDER_EXE  = r'P:\Ollama\venvs\aider311\Scripts\aider.exe'
GOAL       = os.environ.get('DEV_AGENT_GOAL', 'Refactorizar backend.py y agregar un smoke test')
LOG_FILE   = REPO_DIR / 'agent_log.json'

def print_h(t): print('\n====== ' + t + ' ======\n', flush=True)

def ensure_index():
    if INDEX_DIR.exists(): return
    print_h('Construyendo índice FAISS (primera vez)')
    loader = DirectoryLoader(str(REPO_DIR), glob='**/*', show_progress=True, loader_cls=TextLoader, silent_errors=True)
    docs=[]
    for doc in loader.load():
        src=(doc.metadata or {}).get('source','').lower()
        if any(x in src for x in ('.git','venv','logs')): continue
        if src.endswith(('.py','.md','.txt','.json','.yml','.yaml','.ini','.bat')): docs.append(doc)
    if not docs: raise RuntimeError('No se encontraron documentos para indexar.')
    emb=OllamaEmbeddings(model=EMB_MODEL, base_url=OLLAMA_BASE)
    vs=FAISS.from_documents(docs, emb)
    vs.save_local(str(INDEX_DIR))

def load_index():
    emb=OllamaEmbeddings(model=EMB_MODEL, base_url=OLLAMA_BASE)
    return FAISS.load_local(str(INDEX_DIR), emb, allow_dangerous_deserialization=True)

def retrieve_files(vs, query, k=12):
    docs=vs.similarity_search(query, k=k*3)
    scored=[]
    for d in docs:
        src=(d.metadata or {}).get('source',''); s=src.lower()
        score=(3 if s.endswith('.py') else 0)+(2 if 'alpha_bot' in s else 0)+(1 if 'adapter' in s else 0)
        scored.append((score, src))
    picked,seen=[],set()
    for _, src in sorted(scored, key=lambda x:-x[0]):
        if src and src not in seen:
            seen.add(src); picked.append(src)
        if len(picked)>=k: break
    return picked

def plan_with_llm(query, files):
    chat=ChatOllama(base_url=OLLAMA_BASE, model=LLM_MODEL)
    sys_prompt=('Sos un agente de desarrollo en TrailBot. Objetivo:\\n'
                f'- {query}\\n'
                'Proponé: 1) plan numerado 2) archivos a tocar/crear 3) commit message. Breve.')
    file_list='\\n'.join(f'- {os.path.relpath(f, start=str(REPO_DIR))}' for f in files)
    user_msg=f'Archivos relevantes:\\n{file_list}\\n\\nObjetivo: {query}'
    resp=chat.invoke([HumanMessage(content=sys_prompt), HumanMessage(content=user_msg)])
    return getattr(resp, 'content', str(resp))

def run_aider(files, goal):
    args=[AIDER_EXE,'--model','ollama/qwen3-coder:30b','--no-stream','--git','--yes-always','--pretty']
    for f in files:
        if os.path.exists(f): args+=['--file', f]
    args+=['--message', goal]
    print('> Aider cmd:', ' '.join(args))
    proc=subprocess.run(args, cwd=str(REPO_DIR), capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr

def run_tests():
    if not (REPO_DIR/'tests').exists(): return 0, 'No hay tests/; salto.', ''
    cmd=[sys.executable,'-m','pytest','-q','--maxfail=1','--disable-warnings']
    proc=subprocess.run(cmd, cwd=str(REPO_DIR), capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr

def git(cmd): return subprocess.run(['git']+cmd, cwd=str(REPO_DIR), capture_output=True, text=True)

def main():
    session={'goal':GOAL,'steps':[]}
    print_h('OBJETIVO'); print(GOAL)

    git(['switch','-c', f'work/agent-{int(time.time())}'])
    git(['add','-A']); git(['commit','-m','snapshot: pre-agent-run'])

    try: ensure_index()
    except Exception as e: print('Indexación:', e)
    vs=load_index()

    print_h('RETRIEVAL')
    files=retrieve_files(vs, GOAL, k=12)
    for f in files: print(' -', os.path.relpath(f, start=str(REPO_DIR)))

    print_h('PLAN (LLM)')
    plan=plan_with_llm(GOAL, files); print(plan)
    session['plan']=plan; session['files']=files

    print_h('AIDER (APLICANDO CAMBIOS)')
    rc,out,err=run_aider(files, f"Objetivo: {GOAL}\nSeguí el plan. Código ejecutable y tests si aplica.")
    print(out)
    if err: print('STDERR:\n', err)
    session['aider']={'rc':rc,'stdout':out[-2000:],'stderr':err[-2000:]}

    print_h('TESTS')
    trc,tout,terr=run_tests(); print(tout)
    if terr: print('STDERR:\n', terr)
    session['tests']={'rc':trc,'stdout':tout[-2000:],'stderr':terr[-2000:]}

    if trc==0:
        git(['add','-A']); git(['commit','-m', f'feat(agent): {GOAL}'])
        print('\n✅ Cambios confirmados.')
    else:
        print('\n❌ Tests fallaron; revisá cambios sin commit.')

    with open(LOG_FILE,'w',encoding='utf-8') as f: json.dump(session,f,ensure_ascii=False,indent=2)
    print('\nLog:', LOG_FILE)

if __name__=='__main__': main()
# === EOF ===
