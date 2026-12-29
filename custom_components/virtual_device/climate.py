"""Virtual thermostat: mirrors a thermostat, optionally with the temperature of another sensor.

Unlike the other types it needs no actions: commands are passed on to the source unchanged.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    DEFAULT_MAX_HUMIDITY,
    DEFAULT_MAX_TEMP,
    DEFAULT_MIN_HUMIDITY,
    DEFAULT_MIN_TEMP,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_UNIT_OF_MEASUREMENT,
    PRECISION_TENTHS,
    STATE_UNAVAILABLE,
    Platform,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import ATTR_TEMPERATURE_SENSOR, CONF_AWAITED_SOURCE, CONF_ICON, CONF_TEMPERATURE_SENSOR
from .entity import VirtualEntity
from .manager import VirtualDeviceConfigEntry

# Home Assistant 2026.12 renamed the temperature members to `native_*`, the old names warn.
_NATIVE = "native_" if hasattr(ClimateEntity, "native_temperature_unit") else ""

# Attribute of the source -> attribute of this entity that mirrors it.
_MIRRORED = {
    "temperature": f"_attr_{_NATIVE}target_temperature",
    "target_temp_high": f"_attr_{_NATIVE}target_temperature_high",
    "target_temp_low": f"_attr_{_NATIVE}target_temperature_low",
    "target_temp_step": "_attr_target_temperature_step",
    "current_humidity": "_attr_current_humidity",
    "humidity": "_attr_target_humidity",
    "target_humidity_step": "_attr_target_humidity_step",
    "preset_mode": "_attr_preset_mode",
    "preset_modes": "_attr_preset_modes",
    "fan_mode": "_attr_fan_mode",
    "fan_modes": "_attr_fan_modes",
    "swing_mode": "_attr_swing_mode",
    "swing_modes": "_attr_swing_modes",
    "swing_horizontal_mode": "_attr_swing_horizontal_mode",
    "swing_horizontal_modes": "_attr_swing_horizontal_modes",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: VirtualDeviceConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Create the virtual thermostats of a virtual device."""
    await entry.runtime_data.async_register_platform(Platform.CLIMATE, VirtualClimate)


def _known[T: (HVACMode, HVACAction)](kind: type[T], value: Any) -> T | None:
    return kind(value) if value in set(kind) else None


def _system_unit(entity: VirtualEntity) -> str:
    """The states of the source are in the unit of the system."""
    return entity.hass.config.units.temperature_unit


class VirtualClimate(VirtualEntity, ClimateEntity):
    """A thermostat that shows and controls the thermostat it mirrors."""

    # Never round: the source already rounds to what it can show.
    _attr_precision = PRECISION_TENTHS
    _attr_hvac_mode = None

    def __init__(self, subentry: ConfigSubentry, config: dict[str, Any]) -> None:
        super().__init__(subentry, config)
        self._sensor: str | None = config.get(CONF_TEMPERATURE_SENSOR)
        self._attr_hvac_modes = []

    @property
    def _forwards_commands(self) -> bool:
        return CONF_AWAITED_SOURCE not in self._config

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        attributes = dict(super().extra_state_attributes or {})
        if self._sensor:
            attributes[ATTR_TEMPERATURE_SENSOR] = self._sensor
        return attributes or None

    def _followed_entities(self) -> list[str]:
        return [self._source, *([self._sensor] if self._sensor else [])]

    @callback
    def _refresh(self) -> None:
        """Take over everything the source shows."""
        source = self.hass.states.get(self._source)
        attributes = source.attributes if source else {}
        self._attr_available = source is not None and source.state != STATE_UNAVAILABLE
        self._attr_icon = self._config.get(CONF_ICON) or attributes.get("icon")
        self._attr_hvac_mode = _known(HVACMode, source.state if source else None)
        self._attr_hvac_modes = list(attributes.get("hvac_modes") or [])
        self._attr_hvac_action = _known(HVACAction, attributes.get("hvac_action"))
        self._attr_supported_features = ClimateEntityFeature(
            attributes.get("supported_features", 0)
        )
        for name, mirrored in _MIRRORED.items():
            setattr(self, mirrored, attributes.get(name))
        self._attr_min_temp = attributes.get("min_temp", self._converted(DEFAULT_MIN_TEMP))
        self._attr_max_temp = attributes.get("max_temp", self._converted(DEFAULT_MAX_TEMP))
        self._attr_min_humidity = attributes.get("min_humidity", DEFAULT_MIN_HUMIDITY)
        self._attr_max_humidity = attributes.get("max_humidity", DEFAULT_MAX_HUMIDITY)
        current = (
            self._sensor_temperature() if self._sensor else attributes.get("current_temperature")
        )
        setattr(self, f"_attr_{_NATIVE}current_temperature", current)

    def _converted(self, celsius: float) -> float:
        return TemperatureConverter.convert(celsius, UnitOfTemperature.CELSIUS, _system_unit(self))

    def _sensor_temperature(self) -> float | None:
        """The reading of the temperature sensor in the unit of the system."""
        state: State | None = self.hass.states.get(self._sensor)
        if state is None:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, _system_unit(self))
        try:
            value = float(state.state)
            return TemperatureConverter.convert(value, unit, _system_unit(self))
        except ValueError, HomeAssistantError:
            return None

    async def _forward(self, service: str, **data: Any) -> None:
        context = self._announce_command(service)
        await self.hass.services.async_call(
            Platform.CLIMATE,
            service,
            # Last, because Home Assistant passes our own entity ID along with the values.
            {**data, ATTR_ENTITY_ID: self._source},
            blocking=True,
            context=context,
        )

    async def async_set_temperature(self, **kwargs: Any) -> None:
        await self._forward("set_temperature", **kwargs)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self._forward("set_hvac_mode", hvac_mode=hvac_mode)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self._forward("set_preset_mode", preset_mode=preset_mode)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        await self._forward("set_fan_mode", fan_mode=fan_mode)

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        await self._forward("set_swing_mode", swing_mode=swing_mode)

    async def async_set_swing_horizontal_mode(self, swing_horizontal_mode: str) -> None:
        await self._forward(
            "set_swing_horizontal_mode", swing_horizontal_mode=swing_horizontal_mode
        )

    async def async_set_humidity(self, humidity: int) -> None:
        await self._forward("set_humidity", humidity=humidity)

    async def async_turn_on(self) -> None:
        await self._forward("turn_on")

    async def async_turn_off(self) -> None:
        await self._forward("turn_off")


# The unit follows the naming of the other temperature members.
setattr(VirtualClimate, f"{_NATIVE}temperature_unit", property(_system_unit))
