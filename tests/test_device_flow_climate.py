"""Adding and editing a virtual thermostat."""

from homeassistant.core import HomeAssistant

from .conftest import SetupDevice
from .helpers import choose, reconfigure, save, saved_entities, source_form, submit

SOURCE = "climate.kitchen"
SENSOR = "sensor.kitchen_temp"
BASICS = {"platform": "climate", "name": "Radiator"}


async def test_a_thermostat_asks_for_its_source_and_an_optional_sensor(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    entry = await setup_device([])

    result = await source_form(hass, entry, BASICS)

    assert result["step_id"] == "entity_details"
    assert [str(k) for k in result["data_schema"].schema] == [
        "source_entity",
        "temperature_sensor",
    ]
    result = await submit(
        hass, result["flow_id"], {"source_entity": SOURCE, "temperature_sensor": SENSOR}
    )
    await save(hass, result)
    [entity] = saved_entities(entry)
    assert entity == BASICS | {
        "id": entity["id"],
        "source_entity": SOURCE,
        "temperature_sensor": SENSOR,
    }


async def test_a_thermostat_from_a_source_keeps_no_template_fields(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    hass.states.async_set(SOURCE, "heat", {"friendly_name": "Kitchen"})
    entry = await setup_device([])
    result = await reconfigure(hass, entry)
    result = await choose(hass, result["flow_id"], "add_from_source")
    result = await submit(
        hass, result["flow_id"], {"source_entity": SOURCE, "value_template": "{{ 1 }}"}
    )
    assert result["data_schema"]({"name": "Radiator"})["platform"] == "climate"
    result = await submit(hass, result["flow_id"], BASICS)
    result = await submit(hass, result["flow_id"], {"source_entity": SOURCE})
    await save(hass, result)

    [entity] = saved_entities(entry)
    assert "value_template" not in entity


async def test_a_waiting_thermostat_gets_its_source(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    entry = await setup_device([BASICS | {"id": "a", "awaited_source": "climate.other"}])
    result = await reconfigure(hass, entry)
    result = await choose(hass, result["flow_id"], "edit_entity")
    result = await submit(hass, result["flow_id"], {"virtual_entity": "a"})
    result = await submit(hass, result["flow_id"], BASICS)
    result = await submit(hass, result["flow_id"], {"source_entity": SOURCE})
    await save(hass, result)

    assert saved_entities(entry) == [BASICS | {"id": "a", "source_entity": SOURCE}]
