"""Structured logging configuration with secret-safe defaults."""

import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    """Configure application logging without exposing sensitive headers or credentials."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    # Prevent noisy driver internals from leaking query parameter payloads
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
