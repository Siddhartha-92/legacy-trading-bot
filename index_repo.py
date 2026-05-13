# index_repo.py
import os, sys, pathlib, json
from langchain_community.document_loaders import TextLoader
from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

# ---- Config ----
REPO_DIR = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
INDEX_DIR = sys.argv[2] if len(sys.argv) > 2 else "repo_index"
EMB_MODEL = os.environ.get("EMB_MODEL", "nomic-embed-text")
BASE_URL = os.environ.get("OLLAMA_API_BASE", "http://127.0.0.1:11434")

# Qué archivos considerar
INCLUDE_EXT = {".py", ".md", ".txt", ".json", ".yaml", ".yml", ".ini", ".toml"}
EXCLUDE_DIRS = {".git", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", ".idea", ".vscode", "node_modules", "dist", "build"}

def iter_files(root):
    for p in pathlib.Path(root).rglob("*"):
        if p.is_file():
            if any(seg in EXCLUDE_DIRS for seg in p.parts):
                continue
            if p.suffix.lower() in INCLUDE_EXT:
                yield p

def load_docs(root):
    docs = []
    for path in iter_files(root):
        try:
            loader = TextLoader(str(path), encoding="utf-8")
            docs.extend(loader.load())
        except Exception as e:
            print(f"[skip] {path}: {e}")
    return docs

def main():
    print(f"Indexando: {REPO_DIR}")
    docs = load_docs(REPO_DIR)

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200, chunk_overlap=200, separators=["\n\n", "\n", " ", ""]
    )
    chunks = splitter.split_documents(docs)

    print(f"Chunks: {len(chunks)}")

    embeddings = OllamaEmbeddings(model=EMB_MODEL, base_url=BASE_URL)
    vs = FAISS.from_documents(chunks, embeddings)
    vs.save_local(INDEX_DIR)

    meta = {"repo_dir": REPO_DIR, "chunks": len(chunks), "emb_model": EMB_MODEL}
    pathlib.Path(INDEX_DIR, "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Índice guardado en: {INDEX_DIR}")
    print(json.dumps(meta, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
