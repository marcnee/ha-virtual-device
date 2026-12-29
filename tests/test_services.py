"""Several named services group the virtual devices; devices move between them."""

from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult, FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import label_registry as lr

from custom_components.virtual_device.const import CONF_DEVICE_NAME, DOMAIN

from .conftest import SetupDevices
from .helpers import choose, new_device, reconfigure, subentry_by_title, submit, suggested

SOURCE = "sensor.kitchen_temp"
ENTITY = "sensor.radiator_temp"
ENTITIES = [{"id": "a", "platform": "sensor", "name": "Temp", "source_entity": SOURCE}]


async def two_services(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> tuple[ConfigEntry, ConfigEntry]:
    hass.states.async_set(SOURCE, "21")
    old = await setup_devices({"Radiator": ENTITIES})
    other = await setup_devices({})
    hass.config_entries.async_update_entry(other, title="Radiators")
    return old, other


async def move(hass: HomeAssistant, old: ConfigEntry, target: ConfigEntry) -> FlowResult:
    result = await reconfigure(hass, old, "Radiator")
    result = await choose(hass, result["flow_id"], "move")
    result = await submit(hass, result["flow_id"], {"service": target.entry_id})
    await hass.async_block_till_done()
    return result


async def test_the_setup_asks_for_the_name_of_the_service(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert suggested(result) == {"name": "Virtual Device"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": " Radiators "}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Radiators"
    assert result["data"] == {}


async def test_a_second_service_can_be_added(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    await setup_devices({})

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})

    assert result["type"] is FlowResultType.FORM


async def test_a_device_of_another_service_can_be_copied(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    old, other = await two_services(hass, setup_devices)
    original = subentry_by_title(old, "Radiator").subentry_id

    result = await new_device(hass, other)
    [field] = [k for k in result["data_schema"].schema if k == "copy_from"]
    options = result["data_schema"].schema[field].config["options"]
    assert options == [{"value": original, "label": "Mock Title: Radiator"}]
    result = await submit(
        hass, result["flow_id"], {CONF_DEVICE_NAME: "Bath", "copy_from": original}
    )

    assert result["step_id"] == "copy_sources"


async def test_a_single_service_offers_no_move(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    hass.states.async_set(SOURCE, "21")
    entry = await setup_devices({"Radiator": ENTITIES})

    result = await reconfigure(hass, entry, "Radiator")

    assert "move" not in result["menu_options"]


async def test_a_moved_device_keeps_its_entities_and_what_the_user_set(
    hass: HomeAssistant, setup_devices: SetupDevices, caplog: pytest.LogCaptureFixture
) -> None:
    old, other = await two_services(hass, setup_devices)
    entities, devices = er.async_get(hass), dr.async_get(hass)
    entities.async_update_entity(ENTITY, name="My temperature")
    device = devices.async_get(entities.async_get(ENTITY).device_id)
    lr.async_get(hass).async_create("heating")
    devices.async_update_device(device.id, name_by_user="My radiator", labels={"heating"})
    before = entities.async_get(ENTITY)
    subentry_id = subentry_by_title(old, "Radiator").subentry_id
    actions: list[str] = []
    hass.bus.async_listen(
        er.EVENT_ENTITY_REGISTRY_UPDATED, lambda event: actions.append(event.data["action"])
    )

    result = await move(hass, old, other)

    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "moved")
    assert old.subentries == {}
    assert subentry_by_title(other, "Radiator").subentry_id == subentry_id
    after = entities.async_get(ENTITY)
    assert (after.id, after.unique_id, after.name) == (before.id, before.unique_id, before.name)
    assert (after.config_entry_id, after.config_subentry_id) == (other.entry_id, subentry_id)
    assert after.device_id == device.id
    moved = devices.async_get(device.id)
    assert (moved.name_by_user, moved.labels) == ("My radiator", {"heating"})
    assert moved.config_entry_id == other.entry_id
    assert "remove" not in actions and "create" not in actions
    assert hass.states.get(ENTITY).state == "21"
    hass.states.async_set(SOURCE, "22")
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state == "22"
    assert "which is deprecated" not in caplog.text


async def test_a_moved_device_survives_reloading_both_services(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    old, other = await two_services(hass, setup_devices)
    before = er.async_get(hass).async_get(ENTITY)

    await move(hass, old, other)
    for entry in (old, other):
        assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert er.async_get(hass).async_get(ENTITY).id == before.id
    assert hass.states.get(ENTITY).state == "21"


async def test_unsaved_changes_are_saved_with_the_move(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    old, other = await two_services(hass, setup_devices)
    result = await reconfigure(hass, old, "Radiator")
    result = await choose(hass, result["flow_id"], "device_settings")
    result = await submit(hass, result["flow_id"], {CONF_DEVICE_NAME: "Radiator", "model": "X"})
    result = await choose(hass, result["flow_id"], "move")

    await submit(hass, result["flow_id"], {"service": other.entry_id})
    await hass.async_block_till_done()

    assert subentry_by_title(other, "Radiator").data["model"] == "X"


async def test_a_repair_issue_moves_with_the_device(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    old = await setup_devices({"Radiator": ENTITIES})  # the source does not exist
    other = await setup_devices({})
    await hass.async_block_till_done()
    registry = ir.async_get(hass)

    def issues() -> list[Any]:
        return [issue for (domain, _), issue in registry.issues.items() if domain == DOMAIN]

    assert len(issues()) == 1

    await move(hass, old, other)

    assert len(issues()) == 1
    await hass.config_entries.async_unload(other.entry_id)
    assert issues() == []


async def test_a_disabled_entity_stays_disabled_when_its_device_moves(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    old, other = await two_services(hass, setup_devices)
    entities = er.async_get(hass)
    entities.async_update_entity(ENTITY, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    before = entities.async_get(ENTITY)

    await move(hass, old, other)

    after = entities.async_get(ENTITY)
    assert (after.id, after.disabled_by) == (before.id, er.RegistryEntryDisabler.USER)
    assert after.config_entry_id == other.entry_id


async def test_the_other_devices_keep_running_when_one_moves(
    hass: HomeAssistant, setup_devices: SetupDevices
) -> None:
    hass.states.async_set(SOURCE, "21")
    old = await setup_devices({"Radiator": ENTITIES, "Window": ENTITIES})
    other = await setup_devices({})
    changed: list[str] = []
    hass.bus.async_listen("state_changed", lambda event: changed.append(event.data["entity_id"]))

    await move(hass, old, other)

    assert "sensor.window_temp" not in changed
    assert [s.title for s in old.subentries.values()] == ["Window"]
