# Changelog

All notable changes. The section of a version is used as the text of its GitHub release (HACS
shows it when you update). Describe what changes for the people who use the integration.
Changes that need action from users go under `### Breaking` at the top of their version.

## [Unreleased]

## [0.5.0] - 2026-12-29

### Added
- **Group devices**: add the integration several times, each service with its own name (for example
  *Radiators* and *Windows*). Move a device into another service with **Edit virtual device →
  Move to another service**: entity IDs, history, long-term statistics and your settings stay.
  *Copy from* offers the devices of all services.

## [0.4.0] - 2026-12-29

### Changed
- Developed and tested with Home Assistant 2026.12.4; 2026.10 is still supported.

### Added
- **Thermostats**: a virtual device can have a thermostat that mirrors an existing one and passes
  commands on to it, optionally showing the temperature of a separate sensor. New: the attribute
  `temperature_sensor`, and command events named after the forwarded `climate` action. Adding an
  entity from a `climate` source now suggests a thermostat instead of a sensor.
- **Copy a device**: when adding a virtual device, choose an existing one under *Copy from* and
  pick the new sources in one form. Templates and actions are rewritten to match. An entity you
  give no source stays, unavailable, until you edit it.

The stored data is upgraded automatically to version 2.2; older versions of the integration cannot
read it afterwards, so take a backup if you might downgrade.

## [0.3.0] - 2026-11-07

### Added
- **Sensors from a template**: a sensor or binary sensor does not need a source any more. Choose
  *Add sensor from a template* and enter a template that reads any entities, like a template
  helper, but directly on the virtual device. It updates when an entity it reads changes.
- The menu of a virtual device lists its entities with type and source, so you see what *Save and
  finish* will store.

## [0.2.0] - 2026-10-31

### Added
- **Extra sources**: a virtual entity can follow more entities than its source. The templates read
  them with `sources['sensor.x'].state`, and the entity updates when any of them changes, for
  example to join a time and an error text from two sensors into one. They are only read. A missing
  extra source raises a repair issue like a missing source; each missing source gets its own.
- The forms for the source show the current value of the source and, with *Test the templates*,
  what the value template and the attribute templates make of it, including their errors,
  before anything is saved.
- Binary sensors can have a device class (door, motion, ...), suggested from the source. Binary
  sensors you already have stay as they are; adding or editing one shows a new *Details* form.
- A repair issue appears when the source of a virtual entity does not exist (deleted or removed),
  not when it is only unavailable. Choose a new source right in the issue; nothing else of the
  entity changes. The issue goes away when the source returns. Nothing is checked while Home
  Assistant is still starting.

## [0.1.0] - 2026-10-30

First release.

### Added
- One service with any number of virtual devices; each device has a name, optional manufacturer
  and model, and its own entities.
- Entity types: sensor, binary sensor, switch, number, select and button, following a source
  entity (or one of its attributes) without ever changing it.
- Value templates (for example `18 - In Betrieb` to `In Betrieb`) and several virtual entities
  from the same source.
- Commands are forwarded through freely configurable actions; for suitable sources the actions
  are suggested.
- Settings (name, type, unit, classes, range, options, icon) are suggested from the source.
- Source attributes can be copied (all or selected) and computed with attribute templates.
- Entities show where they come from (`source_entity`, `source_attribute`, `forwards_commands`).
- Changes restart only the entities that changed.
- The activity list (logbook) shows which virtual entity forwarded a command: the change at the
  source reads "triggered by" the virtual entity, and the user who gave the command is kept.
- Automatic migration of stored data for future versions.
