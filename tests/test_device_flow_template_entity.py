"""Device flow: sensors and binary sensors that only have a template, no source."""

from unittest.mock import ANY

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import InvalidData

from custom_components.virtual_device.const import (
    CONF_ID,
    CONF_NAME,
    CONF_PLATFORM,
    CONF_VALUE_TEMPLATE,
)

from .conftest import SetupDevice
from .helpers import choose, reconfigure, save, saved_entities, submit, suggested

TEMPLATE = "{{ states('sensor.a') | float(0) * 2 }}"
STORED = {CONF_ID: ANY, CONF_PLATFORM: "sensor", CONF_NAME: "Double", CONF_VALUE_TEMPLATE: TEMPLATE}


async def add_double(hass: HomeAssistant, setup_device: SetupDevice):
    entry = await setup_device([])
    result = await reconfigure(hass, entry)
    result = await choose(hass, result["flow_id"], "add_template_entity")
    return entry, result


async def test_menu_offers_to_add_an_entity_from_a_template(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    entry = await setup_device([])

    result = await reconfigure(hass, entry)

    assert "add_template_entity" in result["menu_options"]


async def test_a_template_entity_is_added_in_three_steps(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    entry, result = await add_double(hass, setup_device)
    assert result["step_id"] == "add_template_entity"
    result = await submit(hass, result["flow_id"], {CONF_PLATFORM: "sensor", CONF_NAME: "Double"})
    assert result["step_id"] == "template_value"
    result = await submit(hass, result["flow_id"], {CONF_VALUE_TEMPLATE: TEMPLATE})
    assert result["step_id"] == "entity_details"
    await save(hass, result)

    assert saved_entities(entry) == [STORED]


async def test_only_sensors_and_binary_sensors_can_be_built_from_a_template(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    _, result = await add_double(hass, setup_device)

    platform = next(k for k in result["data_schema"].schema if str(k) == CONF_PLATFORM)
    options = result["data_schema"].schema[platform].config["options"]

    assert options == ["sensor", "binary_sensor"]


async def test_an_invalid_template_is_refused(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    _, result = await add_double(hass, setup_device)
    result = await submit(hass, result["flow_id"], {CONF_PLATFORM: "sensor", CONF_NAME: "Double"})

    with pytest.raises(InvalidData):
        await submit(hass, result["flow_id"], {CONF_VALUE_TEMPLATE: "{{ 1 + }}"})


async def test_a_template_entity_is_edited_with_its_template_form(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    entry = await setup_device([STORED | {CONF_ID: "double"}])
    result = await reconfigure(hass, entry)
    result = await choose(hass, result["flow_id"], "edit_entity")
    result = await submit(hass, result["flow_id"], {"virtual_entity": "double"})
    assert result["step_id"] == "add_template_entity"
    assert suggested(result)[CONF_NAME] == "Double"
    result = await submit(hass, result["flow_id"], {CONF_PLATFORM: "binary_sensor", CONF_NAME: "D"})
    assert result["step_id"] == "template_value"
    assert suggested(result) == {CONF_VALUE_TEMPLATE: TEMPLATE}
    result = await submit(hass, result["flow_id"], {CONF_VALUE_TEMPLATE: "{{ true }}"})
    await save(hass, result)

    assert saved_entities(entry) == [
        {
            CONF_ID: "double",
            CONF_PLATFORM: "binary_sensor",
            CONF_NAME: "D",
            CONF_VALUE_TEMPLATE: "{{ true }}",
        }
    ]
