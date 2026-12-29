"""The workflow that checks newer Home Assistant versions must stay set up as intended."""

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
COMPAT = (ROOT / ".github/workflows/ha-compat.yaml").read_text()
DEPENDABOT = (ROOT / ".github/dependabot.yml").read_text()


def test_compat_runs_on_a_schedule_and_on_demand() -> None:
    assert "schedule:" in COMPAT
    assert "workflow_dispatch:" in COMPAT


def test_compat_tests_the_newest_home_assistant_instead_of_the_pinned_one() -> None:
    assert "scripts/install_newest_ha.sh\n" in COMPAT
    assert "requirements_ha.txt" not in COMPAT


def test_compat_also_tries_the_beta_but_does_not_fail_the_build_for_it() -> None:
    assert "scripts/install_newest_ha.sh --pre" in COMPAT
    assert "continue-on-error: true" in COMPAT


def test_dependabot_keeps_the_github_actions_up_to_date() -> None:
    assert "package-ecosystem: github-actions" in DEPENDABOT


COMPOSE = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
COMPAT_DOCKERFILE = (ROOT / "Dockerfile.compat").read_text()


def test_compose_can_run_the_tests_against_the_newest_release_and_the_beta() -> None:
    assert COMPOSE["test-latest"]["build"]["dockerfile"] == "Dockerfile.compat"
    assert COMPOSE["test-beta"]["build"]["dockerfile"] == "Dockerfile.compat"
    assert COMPOSE["test-beta"]["build"]["args"] == {"PRE": "--pre"}
    assert "args" not in COMPOSE["test-latest"]["build"]


def test_the_compat_image_installs_the_newest_home_assistant() -> None:
    assert "scripts/install_newest_ha.sh $PRE" in COMPAT_DOCKERFILE
    assert "requirements_ha.txt" not in COMPAT_DOCKERFILE


def test_compose_runs_hassfest_like_the_github_action() -> None:
    """The action starts this image with the repository mounted at /github/workspace."""
    hassfest = COMPOSE["hassfest"]
    assert hassfest["image"] == "ghcr.io/home-assistant/hassfest"
    assert hassfest["volumes"] == [".:/github/workspace"]
    # The image only exists for amd64; on ARM machines (Apple Silicon) Docker emulates it.
    assert hassfest["platform"] == "linux/amd64"


VALIDATE = (ROOT / ".github/workflows/validate.yaml").read_text()


def test_hacs_validation_runs_for_an_integration_on_push_schedule_and_demand() -> None:
    assert "uses: hacs/action@main" in VALIDATE
    assert 'category: "integration"' in VALIDATE
    for trigger in ("push:", "schedule:", "workflow_dispatch:"):
        assert trigger in VALIDATE


def test_hacs_validation_gets_no_token_permissions() -> None:
    assert "permissions: {}" in VALIDATE


def test_release_notes_can_be_printed_without_python_on_the_machine() -> None:
    service = COMPOSE["release-notes"]
    from_line = next(
        line
        for line in (ROOT / "Dockerfile.test").read_text().splitlines()
        if line.startswith("FROM ")
    )
    base_image = from_line.removeprefix("FROM ")
    assert service["image"] == base_image
    assert service["entrypoint"] == ["python", "scripts/release_notes.py"]
    assert service["working_dir"] == "/app"
    assert ".:/app" in service["volumes"]


def test_the_manual_release_steps_use_that_service() -> None:
    development = (ROOT / "DEVELOPMENT.md").read_text()
    assert "docker compose run --rm -T release-notes 0.1.0 > release_notes.md" in development
    assert "python3 scripts/release_notes.py" not in development


CI = yaml.safe_load((ROOT / ".github/workflows/ci.yaml").read_text())["jobs"]
INSTALL_PINNED = "pip install -r requirements_ha.txt"
SMOKE = "python -m pytest -m smoke"


def commands(job: str) -> list[str]:
    return [step["run"] for step in CI[job]["steps"] if "run" in step]


def test_ci_runs_all_tests_on_the_pinned_home_assistant() -> None:
    assert INSTALL_PINNED in commands("test")
    assert "python -m pytest" in commands("test")


def test_ci_runs_the_smoke_tests_on_the_oldest_supported_home_assistant() -> None:
    assert INSTALL_PINNED not in commands("minimum")
    assert "pip install -r requirements_test.txt" in commands("minimum")
    assert SMOKE in commands("minimum")


def test_the_oldest_tested_version_is_the_one_hacs_requires() -> None:
    """The test package brings it: see requirements_test.txt."""
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    requirements = (ROOT / "requirements_test.txt").read_text()

    assert f"# brings Home Assistant {minimum.rsplit('.', 1)[0]}" in requirements


def test_the_docker_images_test_the_same_two_versions() -> None:
    assert INSTALL_PINNED in (ROOT / "Dockerfile.test").read_text()
    minimum = (ROOT / "Dockerfile.minimum").read_text()
    assert "requirements_ha.txt" not in minimum
    assert '"-m", "smoke"' in minimum
    assert COMPOSE["test-minimum"]["build"]["dockerfile"] == "Dockerfile.minimum"


def test_the_dev_instance_runs_the_pinned_version() -> None:
    [pinned] = re.findall(r"homeassistant==(\S+)", (ROOT / "requirements_ha.txt").read_text())
    image = f"ghcr.io/home-assistant/home-assistant:{pinned}"

    assert COMPOSE["homeassistant"]["image"] == image
    assert f"FROM {image}" in (ROOT / "Dockerfile.dev").read_text()
