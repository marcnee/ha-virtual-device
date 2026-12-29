"""An entity of a copied device that has no source yet."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.virtual_device.const import DOMAIN

from .conftest import SetupDevice


async def test_it_is_unavailable_and_raises_no_issue(
    hass: HomeAssistant, setup_device: SetupDevice
) -> None:
    hass.states.async_set("sensor.kitchen_temp", "21")
    base = {"id": "a", "name": "Temp", "awaited_source": "sensor.kitchen_temp"}
    template = {"value_template": "{{ states('sensor.kitchen_temp') }}"}

    await setup_device(
        [
            base | template | {"platform": "sensor"},
            base | {"platform": "switch", "id": "b", "name": "Heating"},
        ]
    )

    for entity_id in ("sensor.heat_pump_temp", "switch.heat_pump_heating"):
        state = hass.states.get(entity_id)
        assert state.state == "unavailable"
        assert "source_entity" not in state.attributes
    assert [key for key in ir.async_get(hass).issues if key[0] == DOMAIN] == []
