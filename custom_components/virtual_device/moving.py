"""Moves a virtual device to another service (Home Assistant glue).

The subentry keeps its ID, so the entities keep their unique IDs. Their registry entries and the
device are handed over, not created again: entity IDs, history, long-term statistics and the
settings of the user stay.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .manager import VirtualDeviceConfigEntry


async def async_move_device(
    hass: HomeAssistant,
    origin: VirtualDeviceConfigEntry,
    target: VirtualDeviceConfigEntry,
    subentry: ConfigSubentry,
) -> None:
    """Move the device `subentry` (as it shall be stored) from `origin` to `target`."""
    subentry_id = subentry.subentry_id
    await origin.runtime_data.async_release(subentry_id)
    # The update listener of the target would otherwise start the entities at once, before the
    # registry entries are handed over.
    async with target.runtime_data.async_hold():
        hass.config_entries.async_add_subentry(target, subentry)
        entities = er.async_get(hass)
        for registered in er.async_entries_for_config_entry(entities, origin.entry_id):
            if registered.config_subentry_id == subentry_id:
                entities.async_update_entity(
                    registered.entity_id,
                    config_entry_id=target.entry_id,
                    config_subentry_id=subentry_id,
                )
        # After the entities: a device that leaves a service takes no entities of it along.
        devices = dr.async_get(hass)
        if device := devices.async_get_device_by_identifier((DOMAIN, subentry_id), origin.entry_id):
            devices.async_update_device(
                device.id,
                new_config_entry_id=target.entry_id,
                new_config_subentry_id=subentry_id,
            )
        hass.config_entries.async_remove_subentry(origin, subentry_id)
