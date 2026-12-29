"""The main paths, with real sources, against every supported Home Assistant version.

CI runs all tests on the current version and only these on the oldest supported one
(`python -m pytest -m smoke`). Keep them few, and use no fakes for the sources.
"""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .conftest import SetupDevices
from .helpers import choose, new_device, subentry_by_title, submit

pytestmark = pytest.mark.smoke

SOURCES = {
    "input_boolean": {"valve": None},
    "input_number": {"room": {"min": 0, "max": 40, "initial": 19}},
}
THERMOSTAT = {
    "platform": "generic_thermostat",
    "name": "Kitchen",
    "heater": "input_boolean.valve",
    "target_sensor": "input_number.room",
    "initial_hvac_mode": "heat",
}


async def test_devices_are_created_controlled_and_copied(
    hass: HomeAssistant, setup_devices: SetupDevices, caplog: pytest.LogCaptureFixture
) -> None:
    assert await async_setup_component(hass, "homeassistant", {})  # the thermostat uses it
    for domain, config in SOURCES.items():
        assert await async_setup_component(hass, domain, {domain: config})
    assert await async_setup_component(hass, "climate", {"climate": THERMOSTAT})
    await hass.async_block_till_done()
    valve = {
        "id": "v",
        "platform": "switch",
        "name": "Valve",
        "source_entity": "input_boolean.valve",
        "action_on": [
            {"action": "input_boolean.turn_on", "target": {"entity_id": "input_boolean.valve"}}
        ],
    }
    radiator = {
        "id": "t",
        "platform": "climate",
        "name": "Thermostat",
        "source_entity": "climate.kitchen",
        "temperature_sensor": "input_number.room",
    }
    entry = await setup_devices({"Radiator": [valve, radiator]})

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": "climate.radiator_thermostat", "temperature": 23},
        blocking=True,
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.radiator_valve"}, blocking=True
    )
    await hass.async_block_till_done()

    assert hass.states.get("climate.kitchen").attributes["temperature"] == 23
    assert hass.states.get("climate.radiator_thermostat").attributes["temperature"] == 23
    assert hass.states.get("switch.radiator_valve").state == "on"

    original = subentry_by_title(entry, "Radiator").subentry_id
    result = await new_device(hass, entry)
    result = await submit(hass, result["flow_id"], {"device_name": "Bath", "copy_from": original})
    result = await submit(hass, result["flow_id"], {})
    await choose(hass, result["flow_id"], "save")
    await hass.async_block_till_done()

    assert hass.states.get("climate.bath_thermostat").state == "unavailable"
    deprecated = [
        record.getMessage()
        for record in caplog.get_records("call")
        if "deprecated" in record.getMessage() and "virtual_device" in record.getMessage()
    ]
    assert deprecated == []
