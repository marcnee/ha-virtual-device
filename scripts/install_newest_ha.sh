#!/bin/sh
# Installs the newest Home Assistant (with --pre: the newest beta) over the test package.
# Usage: scripts/install_newest_ha.sh [--pre]
set -e
pip install -r requirements_test.txt
pip install --upgrade "$@" homeassistant
# The test setup needs this one in exactly the version of that Home Assistant.
constraints=$(python -c "import importlib.util, pathlib; print(pathlib.Path(importlib.util.find_spec('homeassistant').origin).parent / 'package_constraints.txt')")
pip install -c "$constraints" --upgrade habluetooth
