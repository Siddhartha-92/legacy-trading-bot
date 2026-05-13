from pathlib import Path
import os
try:
    from dotenv import load_dotenv  # type: ignore
except Exception:
    def load_dotenv(*args, **kwargs):  # type: ignore
        return False


def load_env() -> None:
    """Carga variables desde .env.* con una prioridad simple.
    No pisa variables ya definidas en el entorno.
    """
    env = (os.getenv("ALPHA_ENV", "mock") or "mock").lower()
    here = Path(__file__).resolve().parents[1]
    candidates = [
        here / ".env.local",
        here / f".env.{env}",
        here / ".env",
    ]
    # Fallback: DEV_NOTES templates si los .env reales no están
    dev_notes = here / "DEV_NOTES"
    candidates += [
        dev_notes / "env.local",
        dev_notes / f"env.{env}",
        dev_notes / "env",
    ]
    for f in candidates:
        try:
            if f.exists():
                load_dotenv(dotenv_path=str(f), override=False)
        except Exception:
            pass

    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("HEADLESS", "0")


