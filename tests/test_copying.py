"""Pure logic of copying the entities of a virtual device to new sources."""

from typing import Any

from custom_components.virtual_device.copying import adopt_source, copy_entities, source_fields

EXISTING = {
    "sensor.kitchen_temp",
    "climate.kitchen",
    "sensor.flow_temp",
    "number.kitchen_offset",
}


def exists(entity_id: str) -> bool:
    return entity_id in EXISTING


def sensor(source: str, **extra: Any) -> dict[str, Any]:
    return {"id": "a", "platform": "sensor", "name": "Temp", "source_entity": source, **extra}


def set_action(target: str) -> list[dict[str, Any]]:
    return [{"action": "climate.set_temperature", "target": {"entity_id": target}}]


def test_every_source_gets_one_empty_field() -> None:
    entities = [sensor("sensor.kitchen_temp"), sensor("sensor.kitchen_temp", id="b")]

    assert source_fields(entities, exists) == {"sensor.kitchen_temp": None}


def test_entities_that_are_only_read_are_prefilled() -> None:
    entity = sensor(
        "sensor.kitchen_temp",
        extra_sources=["sensor.flow_temp"],
        value_template="{{ states.number.kitchen_offset.state }}",
    )

    assert source_fields([entity], exists) == {
        "sensor.kitchen_temp": None,
        "sensor.flow_temp": "sensor.flow_temp",
        "number.kitchen_offset": "number.kitchen_offset",
    }


def test_the_target_of_an_action_is_never_prefilled() -> None:
    """A copy must not control the thermostat of the original without being told to."""
    entity = sensor("sensor.kitchen_temp", action_set=set_action("climate.kitchen"))

    assert source_fields([entity], exists) == {
        "sensor.kitchen_temp": None,
        "climate.kitchen": None,
    }


def test_names_that_are_no_entities_get_no_field() -> None:
    entity = sensor("sensor.kitchen_temp", value_template="{{ attributes.error_code }}")

    assert list(source_fields([entity], exists)) == ["sensor.kitchen_temp"]


def test_sources_templates_and_actions_are_rewritten() -> None:
    entity = sensor(
        "sensor.kitchen_temp",
        extra_sources=["sensor.flow_temp"],
        value_template="{{ states.sensor.kitchen_temp.state }}",
        attribute_templates={"x": "{{ states('sensor.kitchen_temp') }}"},
        action_set=set_action("climate.kitchen"),
    )
    mapping = {
        "sensor.kitchen_temp": "sensor.bath_temp",
        "climate.kitchen": "climate.bath",
        "sensor.flow_temp": "sensor.flow_temp",
    }

    [copy] = copy_entities([entity], mapping, exists)

    assert copy == sensor(
        "sensor.bath_temp",
        extra_sources=["sensor.flow_temp"],
        value_template="{{ states.sensor.bath_temp.state }}",
        attribute_templates={"x": "{{ states('sensor.bath_temp') }}"},
        action_set=set_action("climate.bath"),
    )
    assert entity["source_entity"] == "sensor.kitchen_temp"


def test_a_longer_entity_id_is_not_rewritten_and_two_can_be_swapped() -> None:
    entity = sensor("sensor.a", value_template="sensor.a sensor.a_2 sensor.b")

    [copy] = copy_entities(
        [entity], {"sensor.a": "sensor.b", "sensor.b": "sensor.a"}, lambda _: True
    )

    assert copy["value_template"] == "sensor.b sensor.a_2 sensor.a"


def test_without_a_new_source_the_entity_waits_for_one() -> None:
    entity = sensor("sensor.kitchen_temp", value_template="{{ value }}")

    [copy] = copy_entities([entity], {}, exists)

    assert "source_entity" not in copy
    assert copy["awaited_source"] == "sensor.kitchen_temp"
    assert copy["value_template"] == "{{ value }}"


def test_an_action_for_an_entity_without_a_replacement_is_removed() -> None:
    entity = sensor("sensor.kitchen_temp", action_set=set_action("climate.kitchen"))

    [copy] = copy_entities([entity], {"sensor.kitchen_temp": "sensor.bath_temp"}, exists)

    assert "action_set" not in copy


def test_a_waiting_entity_keeps_the_action_for_the_awaited_source() -> None:
    entity = sensor("climate.kitchen", action_set=set_action("climate.kitchen"))

    [copy] = copy_entities([entity], {}, exists)

    assert copy["action_set"] == set_action("climate.kitchen")


def test_a_waiting_entity_can_be_copied_again() -> None:
    entity = {"id": "a", "platform": "sensor", "awaited_source": "sensor.kitchen_temp"}

    assert source_fields([entity], exists) == {"sensor.kitchen_temp": None}
    [copy] = copy_entities([entity], {"sensor.kitchen_temp": "sensor.bath_temp"}, exists)
    assert copy == {"id": "a", "platform": "sensor", "source_entity": "sensor.bath_temp"}


def test_entities_without_a_source_are_only_rewritten() -> None:
    button = {"id": "b", "platform": "button", "action_press": set_action("climate.kitchen")}

    [copy] = copy_entities([button], {"climate.kitchen": "climate.bath"}, exists)

    assert copy == button | {"action_press": set_action("climate.bath")}


def test_the_new_source_of_a_waiting_entity_replaces_the_awaited_one() -> None:
    draft = sensor(
        "climate.bath",
        awaited_source="climate.kitchen",
        value_template="{{ state_attr('climate.kitchen', 'x') }}",
        action_set=set_action("climate.kitchen"),
    )

    assert adopt_source(draft) == sensor(
        "climate.bath",
        value_template="{{ state_attr('climate.bath', 'x') }}",
        action_set=set_action("climate.bath"),
    )


def test_the_temperature_sensor_of_a_thermostat_is_replaced_or_dropped() -> None:
    """Without a sensor of its own the copy shows the temperature its thermostat measures."""
    entity = {
        "id": "a",
        "platform": "climate",
        "source_entity": "climate.kitchen",
        "temperature_sensor": "sensor.kitchen_temp",
    }

    assert source_fields([entity], exists) == {
        "climate.kitchen": None,
        "sensor.kitchen_temp": None,
    }
    [copy] = copy_entities([entity], {"climate.kitchen": "climate.bath"}, exists)
    assert copy == {"id": "a", "platform": "climate", "source_entity": "climate.bath"}
    [copy] = copy_entities([entity], {"sensor.kitchen_temp": "sensor.bath_temp"}, exists)
    assert copy["temperature_sensor"] == "sensor.bath_temp"
    assert copy["awaited_source"] == "climate.kitchen"
