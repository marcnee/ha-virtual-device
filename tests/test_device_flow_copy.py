"""Adding a virtual device as a copy of an existing one."""

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult, FlowResultType

from custom_components.virtual_device.const import CONF_DEVICE_NAME, CONF_MODEL

from .conftest import SetupDevices
from .helpers import (
    choose,
    new_device,
    reconfigure,
    save,
    saved_entities,
    subentry_by_title,
    submit,
    suggested,
)

KITCHEN = "sensor.kitchen_temp"
BATH = "sensor.bath_temp"
WINDOW = "binary_sensor.kitchen_window"
ENTITIES = [
    {"id": "a", "platform": "sensor", "name": "Temp", "source_entity": KITCHEN},
    {"id": "b", "platform": "binary_sensor", "name": "Window", "source_entity": WINDOW},
]


async def copy_kitchen(
    hass: HomeAssistant, setup_devices: SetupDevices, **device: Any
) -> tuple[Any, FlowResult]:
    hass.states.async_set(KITCHEN, "21")
    hass.states.async_set(BATH, "23")
    hass.states.async_set(WINDOW, "off")
    entry = await setup_devices({"Kitchen": ENTITIES})
    result = await new_device(hass, entry)
    kitchen = subentry_by_title(entry, "Kitchen").subentry_id
    result = await submit(
        hass, result["flow_id"], {CONF_DEVICE_NAME: "Bath", "copy_from": kitchen} | device
    )
    return entry, result


async def test_without_a_device_there_is_nothing_to_copy(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    entry = await setup_devices({})

    result = await new_device(hass, entry)

    assert "copy_from" not in [str(key) for key in result["data_schema"].schema]


async def test_the_sources_are_asked_for_in_one_form(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    _, result = await copy_kitchen(hass, setup_devices)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "copy_sources"
    assert [str(key) for key in result["data_schema"].schema] == [KITCHEN, WINDOW]
    assert suggested(result) == {}


async def test_the_copy_follows_the_new_sources_and_the_rest_waits(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    entry, result = await copy_kitchen(hass, setup_devices)

    result = await submit(hass, result["flow_id"], {KITCHEN: BATH})
    assert result["type"] is FlowResultType.MENU
    assert "no source yet" in result["description_placeholders"]["entities"]
    result = await choose(hass, result["flow_id"], "save")
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get("sensor.bath_temp_2").state == "23"
    assert hass.states.get("binary_sensor.bath_window").state == "unavailable"
    assert hass.states.get("sensor.kitchen_temp_2").state == "21"
    assert saved_entities(entry, "Kitchen") == ENTITIES


async def test_manufacturer_and_model_come_from_the_original_unless_entered(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    entry, result = await copy_kitchen(hass, setup_devices, model="Bath model")
    result = await submit(hass, result["flow_id"], {})

    await choose(hass, result["flow_id"], "save")

    data = subentry_by_title(entry, "Bath").data
    assert data[CONF_MODEL] == "Bath model"
    assert "copy_from" not in data


async def test_a_source_can_be_given_to_a_waiting_entity_later(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    entry, result = await copy_kitchen(hass, setup_devices)
    result = await submit(hass, result["flow_id"], {})
    await choose(hass, result["flow_id"], "save")
    await hass.async_block_till_done()

    result = await reconfigure(hass, entry, "Bath")
    result = await choose(hass, result["flow_id"], "edit_entity")
    result = await submit(hass, result["flow_id"], {"virtual_entity": "a"})
    assert result["step_id"] == "add_entity"
    result = await submit(hass, result["flow_id"], {"platform": "sensor", "name": "Temp"})
    assert result["step_id"] == "entity_source"
    result = await submit(hass, result["flow_id"], {"source_entity": BATH})
    await save(hass, result)

    assert saved_entities(entry, "Bath")[0] == ENTITIES[0] | {"source_entity": BATH}
