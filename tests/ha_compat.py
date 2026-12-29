"""Lets the test package run with a newer Home Assistant than the one it was released for.

Loaded as a pytest plugin before the test package (see pyproject.toml).
"""

# First: Home Assistant replaces the httpx library and fails if it was imported before.
import homeassistant  # noqa: F401
from homeassistant.components import logger

# 2026.12 moved this function; the test package still imports it from its old place.
if not hasattr(logger, "_clear_logger_overwrites"):
    from homeassistant.components.logger.helpers import _clear_logger_overwrites

    logger._clear_logger_overwrites = _clear_logger_overwrites
