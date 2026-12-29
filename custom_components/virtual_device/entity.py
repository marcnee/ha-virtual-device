"""Base class for all virtual entities."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import ATTR_ENTITY_ID, ATTR_NAME, STATE_UNAVAILABLE
from homeassistant.core import Context, Event, EventStateChangedData, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import (
    TrackTemplate,
    async_track_state_change_event,
    async_track_template_result,
)

from .actions import ActionRunner
from .attributes import copied_attributes
from .command_context import child_context
from .const import (
    ACTION_KEYS,
    ATTR_COMMAND,
    ATTR_FORWARDS_COMMANDS,
    ATTR_SOURCE_ATTRIBUTE,
    ATTR_SOURCE_ENTITY,
    CONF_ATTRIBUTE_TEMPLATES,
    CONF_AWAITED_SOURCE,
    CONF_EXTRA_SOURCES,
    CONF_ICON,
    CONF_ID,
    CONF_MANUFACTURER,
    CONF_MODEL,
    CONF_NAME,
    CONF_SOURCE_ATTRIBUTE,
    CONF_SOURCE_ENTITY,
    CONF_VALUE_TEMPLATE,
    DOMAIN,
    EVENT_COMMAND_FORWARDED,
)
from .transform import AttributeTransformer, TemplateValue, ValueTransformer, raw_value

_LOGGER = logging.getLogger(__name__)


def make_unique_id(subentry_id: str, config_id: str) -> str:
    """The unique ID of a virtual entity."""
    return f"{subentry_id}_{config_id}"


class VirtualEntity(Entity):
    """An entity that belongs to the virtual device and follows a source entity."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, subentry: ConfigSubentry, config: dict[str, Any]) -> None:
        self._config = config
        self._source: str | None = config.get(CONF_SOURCE_ENTITY)
        self._extra_sources: list[str] = config.get(CONF_EXTRA_SOURCES, [])
        self._attribute: str | None = config.get(CONF_SOURCE_ATTRIBUTE)
        self._transform: ValueTransformer | None = None
        self._attribute_transform: AttributeTransformer | None = None
        self._actions: dict[str, ActionRunner] = {}
        self._derived: dict[str, Any] = {}
        self._attr_name = config[CONF_NAME]
        self._device_name = subentry.title
        self._attr_unique_id = make_unique_id(subentry.subentry_id, config[CONF_ID])
        self._attr_icon = config.get(CONF_ICON)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subentry.subentry_id)},
            name=subentry.title,
            # Always set, so that clearing a value removes it from the device.
            manufacturer=subentry.data.get(CONF_MANUFACTURER),
            model=subentry.data.get(CONF_MODEL),
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Attributes copied from the source, plus the marking of where the entity is wired to."""
        attributes = dict(self._derived)
        if self._source:
            attributes[ATTR_SOURCE_ENTITY] = self._source
        if self._attribute:
            attributes[ATTR_SOURCE_ATTRIBUTE] = self._attribute
        if self._forwards_commands:
            attributes[ATTR_FORWARDS_COMMANDS] = True
        return attributes or None

    @property
    def _forwards_commands(self) -> bool:
        return bool(self._actions)

    def _followed_entities(self) -> list[str]:
        """The entities whose changes update this one."""
        return [self._source, *self._extra_sources]

    async def async_added_to_hass(self) -> None:
        """Prepare value transformation and actions, follow the source entity."""
        name = str(self._attr_name)
        self._transform = ValueTransformer(
            self.hass, self._config.get(CONF_VALUE_TEMPLATE), name, self._extra_sources
        )
        self._attribute_transform = AttributeTransformer(
            self.hass, self._config.get(CONF_ATTRIBUTE_TEMPLATES, {}), name, self._extra_sources
        )
        self._actions = self._build_actions(name)
        if CONF_AWAITED_SOURCE in self._config:
            self._attr_available = False
        elif self._source:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, self._followed_entities(), self._handle_source_event
                )
            )
            self._refresh()
        elif template := self._config.get(CONF_VALUE_TEMPLATE):
            self._follow_template(TemplateValue(self.hass, template, name))

    def _follow_template(self, value: TemplateValue) -> None:
        """Without a source the template decides which entities the value follows."""

        @callback
        def changed(*_: Any) -> None:
            self._apply(value())
            self.async_write_ha_state()

        tracker = async_track_template_result(
            self.hass, [TrackTemplate(value.template, None)], changed
        )
        self.async_on_remove(tracker.async_remove)
        self._apply(value())

    def _build_actions(self, name: str) -> dict[str, ActionRunner]:
        """Prepare the configured actions. An invalid one only disables that command."""
        actions: dict[str, ActionRunner] = {}
        for key in ACTION_KEYS:
            if not self._config.get(key):
                continue
            try:
                actions[key] = ActionRunner(self.hass, self._config[key], name)
            except vol.Invalid as err:
                _LOGGER.error("Invalid action (%s) of '%s': %s", key, name, err)
        return actions

    @callback
    def _handle_source_event(self, event: Event[EventStateChangedData]) -> None:
        self._refresh()
        self.async_write_ha_state()

    @callback
    def _refresh(self) -> None:
        """Derive availability and value from the current source state."""
        source_state = self.hass.states.get(self._source)
        self._attr_available = source_state is not None and source_state.state != STATE_UNAVAILABLE
        self._derived = {}
        if source_state is not None:
            self._derived = copied_attributes(self._config, source_state.attributes)
            self._derived |= self._attribute_transform(
                raw_value(source_state, self._attribute), source_state
            )
        # An icon of its own wins; otherwise the entity looks like its source.
        self._attr_icon = self._config.get(CONF_ICON) or (
            source_state.attributes.get("icon") if source_state else None
        )
        if self._attr_available:
            self._apply(self._transform(raw_value(source_state, self._attribute), source_state))

    @callback
    def _apply(self, value: Any | None) -> None:
        """Take over the source value (None = unknown). Implemented per platform."""
        raise NotImplementedError

    async def _run_action(self, key: str, **variables: Any) -> None:
        """Forward a command by running the configured action."""
        runner = self._actions.get(key)
        if runner is None:
            raise HomeAssistantError(f"'{self._attr_name}' has no action configured ({key})")
        source_state = self.hass.states.get(self._source) if self._source else None
        context_variables = {"source_entity": self._source, "source_state": source_state}
        context = self._announce_command(key.removeprefix("action_"))
        await runner.async_run({**context_variables, **variables}, context)

    def _announce_command(self, command: str) -> Context:
        """The context to forward a command in.

        It is announced by an event: the logbook then shows this entity as the cause of what the
        command changes at the source.
        """
        context = child_context(self._context)
        self.hass.bus.async_fire(
            EVENT_COMMAND_FORWARDED, self._forwarded_event_data(command), context=context
        )
        return context

    def _forwarded_event_data(self, command: str) -> dict[str, Any]:
        data = {
            ATTR_NAME: f"{self._device_name} {self._attr_name}",
            ATTR_ENTITY_ID: self.entity_id,
            ATTR_COMMAND: command,
        }
        if self._source:
            data[ATTR_SOURCE_ENTITY] = self._source
        return data
