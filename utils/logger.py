"""
utils/logger.py

Centralized logging configuration. Every module should call
`get_logger(__name__)` rather than configuring logging itself, so log
formatting, rotation, and level stay consistent across the app.
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from utils.constants import LOG_DIR

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def _configure_root_logging() -> None:
    """Configure the root logger exactly once per process."""
    global _configured
    if _configured:
        return

    log_level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    log_level = getattr(logging, log_level_name, logging.INFO)

    os.makedirs(LOG_DIR, exist_ok=True)
    log_file = os.path.join(LOG_DIR, "resumeiq.log")

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

                                                                             
                                   
    if not root_logger.handlers:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

        try:
            file_handler = RotatingFileHandler(
                log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        except OSError:
                                                                          
                                                              
            pass

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a module-scoped logger with consistent formatting/handlers."""
    _configure_root_logging()
    return logging.getLogger(name)
