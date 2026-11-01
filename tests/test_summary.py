"""Pure logic: the list of entities shown in the menu of a virtual device."""

from custom_components.virtual_device.summary import summarize


def entity(name: str, platform: str, source: str | None = None, extra: int = 0) -> dict:
    config = {"id": name, "platform": platform, "name": name}
    config |= {"source_entity": source} if source else {}
    return config | ({"extra_sources": [f"sensor.x{i}" for i in range(extra)]} if extra else {})


def test_no_entities_say_so() -> None:
    assert summarize([]) == "No entities yet."


def test_each_entity_shows_name_type_and_source() -> None:
    entities = [entity("Temp", "sensor", "sensor.boiler"), entity("Open", "switch", "switch.valve")]

    assert summarize(entities) == (
        "- **Temp** (sensor) from `sensor.boiler`\n- **Open** (switch) from `switch.valve`"
    )


def test_an_entity_without_a_source_shows_name_and_type_only() -> None:
    assert summarize([entity("Reset", "button")]) == "- **Reset** (button)"


def test_extra_sources_are_counted() -> None:
    assert summarize([entity("Code", "sensor", "sensor.boiler", extra=2)]) == (
        "- **Code** (sensor) from `sensor.boiler` and 2 more"
    )
