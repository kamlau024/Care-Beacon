"""Logging that never writes user question text.

Questions can carry health details, so error logs record what failed and
where, never the request contents:

- loguru's default handler runs with ``diagnose=True``, which prints the
  value of every local variable in each traceback frame -- the question
  included. ``configure_logging`` replaces it with ``diagnose=False``.
- An exception's message can echo its input (a pydantic ``ValidationError``
  shows ``input_value``), so ``log_failure`` logs the exception type and the
  stack frames (file, line, function), never ``str(exc)``.
"""

import os
import sys
import traceback

from loguru import logger

_configured = False


def configure_logging() -> None:
    """Replace loguru's default handler with one that never prints locals."""
    global _configured
    if _configured:
        return
    logger.remove()
    logger.add(
        sys.stderr,
        level=os.getenv("LOGURU_LEVEL", "DEBUG"),
        diagnose=False,
        backtrace=False,
    )
    _configured = True


def failure_summary(where: str, exc: BaseException) -> str:
    """One log line: where it failed, the exception type, and the stack frames.

    The exception message is left out on purpose; see the module docstring.
    """
    frames = traceback.extract_tb(exc.__traceback__)
    stack = " <- ".join(
        f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in reversed(frames)
    )
    return f"{where} failed: {type(exc).__name__}" + (f" at {stack}" if stack else "")


def log_failure(where: str, exc: BaseException) -> None:
    """Log an error without the exception message or local variables."""
    logger.error(failure_summary(where, exc))
