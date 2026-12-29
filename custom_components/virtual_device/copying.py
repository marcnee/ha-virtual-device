"""Pure logic: the entities of a virtual device, copied to other sources.

A copy gets new sources through a mapping {entity of the original: entity of the copy}. An entity
whose source has no replacement is kept and waits for one (`awaited_source`).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any

from .const import (
    ACTION_KEYS,
    CONF_ATTRIBUTE_TEMPLATES,
    CONF_AWAITED_SOURCE,
    CONF_EXTRA_SOURCES,
    CONF_SOURCE_ENTITY,
    CONF_TEMPERATURE_SENSOR,
    CONF_VALUE_TEMPLATE,
)

# Settings that may name entities in their texts.
_TEXT_KEYS = (CONF_VALUE_TEMPLATE, CONF_ATTRIBUTE_TEMPLATES, *ACTION_KEYS)
# An entity ID, also in the form `states.sensor.x`. Longer names are not split up.
_ENTITY_ID = re.compile(
    r"(?:(?<![\w.])|(?<=\bstates\.))(?!states\.)[a-z_][a-z0-9_]*\.[a-z0-9_]+(?!\w)"
)


def _strings(node: Any) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, Mapping):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


def _named(node: Any, exists: Callable[[str], bool]) -> list[str]:
    """The existing entities named in the texts of `node`."""
    found = (match for text in _strings(node) for match in _ENTITY_ID.findall(text))
    return list(dict.fromkeys(entity_id for entity_id in found if exists(entity_id)))


def _rewritten(node: Any, mapping: Mapping[str, str]) -> Any:
    """`node` with all entity IDs of the mapping replaced at once."""
    if isinstance(node, str):
        return _ENTITY_ID.sub(lambda match: mapping.get(match[0], match[0]), node)
    if isinstance(node, Mapping):
        return {key: _rewritten(value, mapping) for key, value in node.items()}
    if isinstance(node, list):
        return [_rewritten(value, mapping) for value in node]
    return node


def _own_source(config: Mapping[str, Any]) -> str | None:
    return config.get(CONF_SOURCE_ENTITY) or config.get(CONF_AWAITED_SOURCE)


def source_fields(
    entities: Iterable[Mapping[str, Any]], exists: Callable[[str], bool]
) -> dict[str, str | None]:
    """The entities a copy can replace, each with its suggestion.

    Sources and targets of actions are never suggested: the copy would show or even control the
    original's room. Entities that are only read (such as a common flow temperature) are.
    """
    sources: list[str] = []
    read: list[str] = []
    controlled: list[str] = []
    for config in entities:
        if own := _own_source(config):
            sources.append(own)
        if sensor := config.get(CONF_TEMPERATURE_SENSOR):
            sources.append(sensor)
        read += config.get(CONF_EXTRA_SOURCES, [])
        read += _named([config.get(CONF_VALUE_TEMPLATE)], exists)
        read += _named(config.get(CONF_ATTRIBUTE_TEMPLATES), exists)
        controlled += _named([config.get(key) for key in ACTION_KEYS], exists)
    not_suggested = {*sources, *controlled}
    return {
        entity_id: None if entity_id in not_suggested else entity_id
        for entity_id in [*sources, *read, *controlled]
    }


def _replaced(config: Mapping[str, Any], mapping: Mapping[str, str]) -> dict[str, Any]:
    """One definition with the sources, templates and actions rewritten."""
    replaced = dict(config)
    for key in _TEXT_KEYS:
        if key in replaced:
            replaced[key] = _rewritten(replaced[key], mapping)
    if CONF_EXTRA_SOURCES in replaced:
        extras = _rewritten(replaced[CONF_EXTRA_SOURCES], mapping)
        replaced[CONF_EXTRA_SOURCES] = list(dict.fromkeys(extras))
    return replaced


def _copy(
    config: Mapping[str, Any], mapping: Mapping[str, str], unassigned: set[str]
) -> dict[str, Any]:
    own = _own_source(config)
    # An action naming an entity without replacement would act on the original's entity.
    dropped = [
        key
        for key in ACTION_KEYS
        if key in config
        and any(e in unassigned and e != own for e in _named(config[key], unassigned.__contains__))
    ]
    # Without a sensor of its own a thermostat shows what it measures itself.
    if (sensor := config.get(CONF_TEMPERATURE_SENSOR)) and sensor not in mapping:
        dropped.append(CONF_TEMPERATURE_SENSOR)
    copy = _replaced({k: v for k, v in config.items() if k not in dropped}, mapping)
    if sensor in mapping:
        copy[CONF_TEMPERATURE_SENSOR] = mapping[sensor]
    if own:
        copy.pop(CONF_SOURCE_ENTITY, None)
        copy.pop(CONF_AWAITED_SOURCE, None)
        if own in mapping:
            copy[CONF_SOURCE_ENTITY] = mapping[own]
        else:
            copy[CONF_AWAITED_SOURCE] = own
    return copy


def copy_entities(
    entities: Iterable[Mapping[str, Any]],
    mapping: Mapping[str, str],
    exists: Callable[[str], bool],
) -> list[dict[str, Any]]:
    """The definitions of the copy; the originals are not changed."""
    entities = list(entities)
    unassigned = set(source_fields(entities, exists)) - set(mapping)
    return [_copy(config, mapping, unassigned) for config in entities]


def adopt_source(config: Mapping[str, Any]) -> dict[str, Any]:
    """A waiting entity that got a source: its templates and actions now name the new one."""
    awaited, source = config.get(CONF_AWAITED_SOURCE), config.get(CONF_SOURCE_ENTITY)
    if not awaited or not source:
        return dict(config)
    adopted = _replaced(config, {awaited: source})
    del adopted[CONF_AWAITED_SOURCE]
    return adopted
