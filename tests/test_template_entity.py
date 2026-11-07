"""Sensors and binary sensors without a source: the value comes from a template alone."""

from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from custom_components.virtual_device.const import (
    CONF_ID,
    CONF_NAME,
    CONF_PLATFORM,
    CONF_VALUE_TEMPLATE,
)

from .conftest import SetupDevice

SUM = {
    CONF_ID: "sum",
    CONF_PLATFORM: "sensor",
    CONF_NAME: "Sum",
    CONF_VALUE_TEMPLATE: "{{ states('sensor.a') | float(0) + states('sensor.b') | float(0) }}",
}
COLD = {
    CONF_ID: "cold",
    CONF_PLATFORM: "binary_sensor",
    CONF_NAME: "Cold",
    CONF_VALUE_TEMPLATE: "{{ states('sensor.a') | float(0) < 5 }}",
}


async def test_sensor_shows_the_result_of_its_template(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    hass.states.async_set("sensor.a", "1.5")
    hass.states.async_set("sensor.b", "2")

    await setup_device([SUM])

    assert hass.states.get("sensor.heat_pump_sum").state == "3.5"


async def test_sensor_follows_every_entity_its_template_reads(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    hass.states.async_set("sensor.a", "1")
    hass.states.async_set("sensor.b", "2")
    await setup_device([SUM])

    hass.states.async_set("sensor.b", "10")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.heat_pump_sum").state == "11.0"

    hass.states.async_set("sensor.a", "5")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.heat_pump_sum").state == "15.0"


async def test_binary_sensor_follows_its_template(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    hass.states.async_set("sensor.a", "20")
    await setup_device([COLD])
    assert hass.states.get("binary_sensor.heat_pump_cold").state == "off"

    hass.states.async_set("sensor.a", "2")
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.heat_pump_cold").state == "on"


async def test_a_template_without_a_value_gives_unknown(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    await setup_device([SUM | {CONF_VALUE_TEMPLATE: "{{ none }}"}])

    assert hass.states.get("sensor.heat_pump_sum").state == STATE_UNKNOWN


async def test_a_failing_template_gives_unknown(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    await setup_device([SUM | {CONF_VALUE_TEMPLATE: "{{ 1 / 0 }}"}])

    assert hass.states.get("sensor.heat_pump_sum").state == STATE_UNKNOWN
