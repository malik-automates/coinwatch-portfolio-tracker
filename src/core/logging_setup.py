"""
src/core/logger.py  -> LOGGING SETUP
—————————————————————————————————————
Rule: Use logging, NOT print(). Logging gives you timestamps, severity levels, and can be turned on/off without editing code.
"""

import logging
import logging.handlers
import sys
from pathlib import Path


def setup_logging(log_dir: Path, level: str = "INFO") -> None:
    log_dir.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)-18s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level.upper())
    console.setFormatter(fmt)

    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "coinwatch.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)  # file keeps full detail for debugging
    file_handler.setFormatter(fmt)

    # force=True replaces any handlers that an imported module added earlier,
    # which prevents duplicate log lines.
    logging.basicConfig(
        level=logging.DEBUG, handlers=[console, file_handler], force=True
    )

    # Silence chatty third-party libraries on the console
    logging.getLogger("urllib3").setLevel(logging.WARNING)
