"""A virtual thermostat mirrors a thermostat and can show the temperature of another sensor."""

from typing import Any

from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant_custom_component.common import MockUser, async_capture_events

from custom_components.virtual_device.const import DOMAIN, EVENT_COMMAND_FORWARDED

from .conftest import SetupDevice

SOURCE = "climate.kitchen"
SENSOR = "sensor.kitchen_temp"
VIRTUAL = "climate.heat_pump_radiator"
# target temperature, preset mode, turn on and off
FEATURES = 1 | 16 | 128 | 256
ATTRIBUTES = {
    "hvac_modes": ["off", "heat"],
    "supported_features": FEATURES,
    "current_temperature": 20.5,
    "temperature": 21.0,
    "min_temp": 5.0,
    "max_temp": 28.0,
    "target_temp_step": 0.5,
    "preset_modes": ["eco", "comfort"],
    "preset_mode": "eco",
    "hvac_action": "heating",
}
CONFIG = {"id": "a", "platform": "climate", "name": "Radiator", "source_entity": SOURCE}


def thermostat(hass: HomeAssistant, state: str = "heat", **changes: Any) -> None:
    hass.states.async_set(SOURCE, state, ATTRIBUTES | changes)


async def test_it_shows_what_the_thermostat_shows(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    thermostat(hass)

    await setup_device([CONFIG])

    state = hass.states.get(VIRTUAL)
    assert state.state == "heat"
    for name, value in ATTRIBUTES.items():
        assert state.attributes[name] == value, name
    assert state.attributes["source_entity"] == SOURCE
    assert state.attributes["forwards_commands"] is True


async def test_it_follows_the_thermostat(hass: HomeAssistant, setup_device: SetupDevice) -> None:
    thermostat(hass)
    await setup_device([CONFIG])

    thermostat(hass, "off", temperature=17.5)
    await hass.async_block_till_done()
    assert hass.states.get(VIRTUAL).state == "off"
    assert hass.states.get(VIRTUAL).attributes["temperature"] == 17.5

    hass.states.async_set(SOURCE, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(VIRTUAL).state == "unavailable"


async def test_every_command_is_passed_on_to_the_thermostat(
    hass: HomeAssistant, setup_device: SetupDevice, hass_admin_user: MockUser
) -> None:
    thermostat(hass)
    await setup_device([CONFIG])
    events = async_capture_events(hass, EVENT_COMMAND_FORWARDED)
    commands = {
        "set_temperature": {"temperature": 19.0},
        "set_hvac_mode": {"hvac_mode": "off"},
        "set_preset_mode": {"preset_mode": "comfort"},
        "turn_on": {},
        "turn_off": {},
    }
    service_calls = async_capture_events(hass, EVENT_CALL_SERVICE)

    context = Context(user_id=hass_admin_user.id)
    for name, data in commands.items():
        await hass.services.async_call(
            "climate", name, {"entity_id": VIRTUAL, **data}, blocking=True, context=context
        )

    forwarded = [e for e in service_calls if e.data["service_data"]["entity_id"] == SOURCE]
    assert [(e.data["service"], e.data["service_data"]) for e in forwarded] == [
        (name, {"entity_id": SOURCE, **data}) for name, data in commands.items()
    ]
    assert {e.context.user_id for e in forwarded} == {hass_admin_user.id}
    assert [e.data["command"] for e in events] == list(commands)
    assert events[0].data["source_entity"] == SOURCE


async def test_the_temperature_can_come_from_another_sensor(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    thermostat(hass)
    hass.states.async_set(SENSOR, "19.2", {"unit_of_measurement": "°C"})

    await setup_device([CONFIG | {"temperature_sensor": SENSOR}])
    assert hass.states.get(VIRTUAL).attributes["current_temperature"] == 19.2
    assert hass.states.get(VIRTUAL).attributes["temperature_sensor"] == SENSOR

    hass.states.async_set(SENSOR, "68", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert hass.states.get(VIRTUAL).attributes["current_temperature"] == 20.0

    # A broken sensor shows no temperature, not the one of the thermostat.
    hass.states.async_set(SENSOR, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(VIRTUAL).state == "heat"
    assert hass.states.get(VIRTUAL).attributes["current_temperature"] is None


async def test_temperatures_are_shown_in_the_units_of_the_system(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    thermostat(hass, temperature=70, current_temperature=68, min_temp=45, max_temp=80)

    await setup_device([CONFIG])

    attributes = hass.states.get(VIRTUAL).attributes
    assert (attributes["temperature"], attributes["current_temperature"]) == (70, 68)


async def test_a_missing_temperature_sensor_raises_an_issue(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    thermostat(hass)

    await setup_device([CONFIG | {"temperature_sensor": "sensor.gone"}])

    [(_, issue_id)] = [key for key in ir.async_get(hass).issues if key[0] == DOMAIN]
    assert issue_id.endswith("sensor.gone")


async def test_without_a_thermostat_it_waits(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    config = {"id": "a", "platform": "climate", "name": "Radiator", "awaited_source": SOURCE}

    await setup_device([config])

    assert hass.states.get(VIRTUAL).state == "unavailable"
