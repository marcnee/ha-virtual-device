"""Pure logic: the list of entities of a virtual device, shown in its menu."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .const import (
    CONF_AWAITED_SOURCE,
    CONF_EXTRA_SOURCES,
    CONF_NAME,
    CONF_PLATFORM,
    CONF_SOURCE_ENTITY,
    CONF_TEMPERATURE_SENSOR,
)


def summarize(entities: Iterable[Mapping[str, Any]]) -> str:
    """One Markdown line per entity: name, type and source."""
    lines = [_line(config) for config in entities]
    return "\n".join(lines) if lines else "No entities yet."


def _line(config: Mapping[str, Any]) -> str:
    line = f"- **{config[CONF_NAME]}** ({config[CONF_PLATFORM]})"
    if source := config.get(CONF_SOURCE_ENTITY):
        line += f" from `{source}`"
        if extra := len(config.get(CONF_EXTRA_SOURCES, [])):
            line += f" and {extra} more"
        if sensor := config.get(CONF_TEMPERATURE_SENSOR):
            line += f", temperature from `{sensor}`"
    elif CONF_AWAITED_SOURCE in config:
        line += f", no source yet (original: `{config[CONF_AWAITED_SOURCE]}`)"
    return line
