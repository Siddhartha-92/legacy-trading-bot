import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional


_configured = False


def _setup_root(level_name: Optional[str] = None) -> None:
    global _configured
    if _configured:
        return

    level_str = (level_name or os.getenv("LOG_LEVEL") or "INFO").upper().strip()
    level = getattr(logging, level_str, logging.INFO)

    # Crear carpeta logs si no existe
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)

    # Handler consola
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))

    # Handler archivo rotativo (2 MB, 5 backups)
    file_handler = RotatingFileHandler(
        logs_dir / "bot.log",
        maxBytes=2 * 1024 * 1024,  # 2 MB
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))

    # Configurar root logger
    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(console_handler)
    root.addHandler(file_handler)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    _setup_root()
    return logging.getLogger(name)


