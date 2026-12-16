import json
import re
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import install
import pytest
import yaml

# One step of each type, in install order
STEPS = [
    {
        "name": "operator",
        "description": "operator",
        "enable": True,
        "playbook": "ansible/playbooks/deploy-manifest.yaml",
        "manifest": "operator.yaml",
    },
    {
        "name": "app-of-apps",
        "description": "app-of-apps",
        "enable": True,
        "app_of_apps": "charts/app-of-apps",
        "release_name": "app-of-apps",
    },
    {
        "name": "trino",
        "description": "trino",
        "enable": False,
        "chart": "charts/trino",
        "release_name": "trino",
    },
    {
        "name": "superset",
        "description": "superset",
        "enable": True,
        "chart": "charts/superset",
        "release_name": "superset",
    },
]


def chart_step(name: str) -> install.Options:
    """Return an enabled chart step."""
    return install.parse_step(
        {"name": name, "description": name, "enable": True, "chart": f"charts/{name}"}
    )


def ansible_command(playbook: str, step: dict) -> list[str]:
    """Return the command the installer runs for a step, without become password."""
    return [
        "ansible-playbook",
        "-i",
        "localhost,",
        playbook,
        "--extra-vars",
        f"@{install.OPTIONS_PATH}",
        "--extra-vars",
        json.dumps({"install_step": step}),
    ]


def run_main(monkeypatch, method: str, steps: list[dict]) -> MagicMock:
    """Run the installer on the given steps, confirmed, and return the mocked run."""
    options = install.InstallOptions(
        steps=[install.parse_step(step) for step in steps],
        deployment_method=method,
    )
    monkeypatch.setattr(install, "load_from_yaml", lambda options_path: options)
    monkeypatch.setattr(install, "prompt_choice", lambda: True)
    monkeypatch.setattr(install, "BECOME_PASSWORD_FILE", Path("/nonexistent"))
    with patch.object(install, "run") as run:
        install.main()
    return run


def write_config(tmp_path: Path, steps: list[dict], **fields) -> Path:
    """Write an install.yaml with the given steps and top-level fields."""
    config = tmp_path / "install.yaml"
    content = {"deployment_method": "helm", **fields, "install_steps": steps}
    config.write_text(yaml.safe_dump(content))
    return config


@pytest.mark.parametrize("password_file_exists", [True, False])
def test_main_uses_optional_become_password_file(
    monkeypatch, tmp_path, password_file_exists
):
    password_file = tmp_path / ".become-password"
    if password_file_exists:
        password_file.write_text("secret\n")
    monkeypatch.setattr(install, "BECOME_PASSWORD_FILE", password_file)
    monkeypatch.setattr(
        install,
        "load_from_yaml",
        lambda options_path: install.InstallOptions(
            steps=[chart_step("first")],
            deployment_method="helm",
        ),
    )
    monkeypatch.setattr(install, "prompt_choice", lambda: True)
    with patch.object(install, "run") as run:
        install.main()
    command = run.call_args.args[0]
    assert ("--become-password-file" in command) == password_file_exists
    if password_file_exists:
        assert command[command.index("--become-password-file") + 1] == str(
            password_file
        )
        assert install.build_env()["ANSIBLE_BECOME_ASK_PASS"] == "false"
    assert "secret" not in command


def test_configured_steps_reference_existing_paths():
    options = install.load_from_yaml(install.OPTIONS_PATH)
    for step in options.steps:
        if step.step_type == "playbook":
            assert (install.CURR_DIR / step.data["playbook"]).is_file(), step.name
        else:
            # chart and app_of_apps steps both point to a chart directory
            chart = install.CURR_DIR / step.data[step.step_type]
            assert (chart / "Chart.yaml").is_file(), step.name
            assert (chart / "values-prod.yaml").is_file(), step.name
        for value in step.data.get("file_values", []):
            assert (install.CURR_DIR / value["path"]).is_file(), step.name


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        # playbook step, then the chart step; app_of_apps is argocd only
        (
            "helm",
            [
                ("ansible/playbooks/deploy-manifest.yaml", STEPS[0]),
                ("ansible/playbooks/deploy-helm.yaml", STEPS[3]),
            ],
        ),
        # playbook step, then the App of Apps; chart steps are managed by it
        (
            "argocd",
            [
                ("ansible/playbooks/deploy-manifest.yaml", STEPS[0]),
                ("ansible/playbooks/deploy-argocd.yaml", STEPS[1]),
            ],
        ),
    ],
)
def test_main_runs_enabled_steps_in_order(monkeypatch, method, expected):
    run = run_main(monkeypatch, method, STEPS)
    assert run.call_args_list == [
        call(ansible_command(playbook, step)) for playbook, step in expected
    ]


@pytest.mark.parametrize(
    ("method", "step", "reason"),
    [
        ("argocd", "superset", "managed by the App of Apps"),
        ("helm", "app-of-apps", "argocd mode only"),
    ],
)
def test_main_reports_steps_not_applicable_to_method(
    monkeypatch, capsys, method, step, reason
):
    run_main(monkeypatch, method, STEPS)
    assert f"{step} is not applicable ({reason})... Skipping" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("type_keys", "found"),
    [
        ({}, "none"),
        (
            {"chart": "charts/superset", "app_of_apps": "charts/app-of-apps"},
            "chart, app_of_apps",
        ),
    ],
)
def test_step_must_declare_exactly_one_type(tmp_path, type_keys, found):
    step = {"name": "broken", "description": "broken", "enable": True, **type_keys}
    with pytest.raises(ValueError, match=f"Step 'broken' .*found: {found}$"):
        install.load_from_yaml(write_config(tmp_path, [STEPS[0], step]))


def test_invalid_step_stops_before_any_playbook(monkeypatch, tmp_path):
    step = {"name": "broken", "description": "broken", "enable": True}
    config = write_config(tmp_path, [STEPS[0], step])
    monkeypatch.setattr(install, "OPTIONS_PATH", config)
    with patch.object(install, "run") as run, pytest.raises(ValueError, match="broken"):
        install.main()
    run.assert_not_called()


ARGOCD_FIELDS = {
    "argocd_repo_url": "https://git.example/suite.git",
    "argocd_target_revision": "main",
}


@pytest.mark.parametrize("field", ["argocd_repo_url", "argocd_target_revision"])
@pytest.mark.parametrize("value", ["", "   ", None])
def test_argocd_mode_requires_repository_settings(monkeypatch, tmp_path, field, value):
    fields = {**ARGOCD_FIELDS, field: value}
    config = write_config(tmp_path, STEPS, deployment_method="argocd", **fields)
    monkeypatch.setattr(install, "OPTIONS_PATH", config)
    with (
        patch.object(install, "run") as run,
        pytest.raises(ValueError, match=f"{field} is required"),
    ):
        install.main()
    run.assert_not_called()


@pytest.mark.parametrize("field", ["argocd_repo_url", "argocd_target_revision"])
def test_argocd_mode_requires_present_repository_settings(tmp_path, field):
    fields = {key: value for key, value in ARGOCD_FIELDS.items() if key != field}
    config = write_config(tmp_path, STEPS, deployment_method="argocd", **fields)
    with pytest.raises(ValueError, match=f"{field} is required"):
        install.load_from_yaml(config)


def test_argocd_mode_accepts_repository_settings(tmp_path):
    config = write_config(tmp_path, STEPS, deployment_method="argocd", **ARGOCD_FIELDS)
    assert install.load_from_yaml(config).deployment_method == "argocd"


def test_argocd_mode_without_app_of_apps_does_not_require_repository_settings(
    tmp_path,
):
    steps = [STEPS[0], {**STEPS[1], "enable": False}]
    config = write_config(tmp_path, steps, deployment_method="argocd")
    assert install.load_from_yaml(config).deployment_method == "argocd"


def test_helm_mode_does_not_require_repository_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(install, "OPTIONS_PATH", write_config(tmp_path, STEPS))
    monkeypatch.setattr(install, "prompt_choice", lambda: True)
    monkeypatch.setattr(install, "BECOME_PASSWORD_FILE", Path("/nonexistent"))
    with patch.object(install, "run") as run:
        install.main()
    assert run.call_count == 2


def print_recap(monkeypatch, capsys, method: str, steps: list[dict]) -> str:
    """Return what the installer prints before the user declines to proceed."""
    options = install.InstallOptions(
        steps=[install.parse_step(step) for step in steps],
        deployment_method=method,
    )
    monkeypatch.setattr(install, "load_from_yaml", lambda options_path: options)
    monkeypatch.setattr(install, "prompt_choice", lambda: False)
    with patch.object(install, "run") as run, pytest.raises(SystemExit):
        install.main()
    run.assert_not_called()
    return capsys.readouterr().out


def catalogue_apps_in_recap(recap: str) -> list[str]:
    """Return the applications the recap lists as deployed by the App of Apps."""
    section = recap.split("Applications deployed by the App of Apps")[1]
    return re.findall(r"\t - (\S+)", section.split("\n\n")[0])


@pytest.fixture
def trial_steps(tmp_path) -> list[dict]:
    """STEPS, with an App of Apps step that reads a trial catalogue."""
    chart = tmp_path / "app-of-apps"
    chart.mkdir()
    apps = {
        "db-config": {"enabled": True, "name": "db-config-prod"},
        "db-data": {"enabled": True, "name": "db-data-prod"},
        "superset": {"enabled": True},
        "airflow": {"enabled": True},
        "trino": {"enabled": False},
    }
    catalogue = yaml.safe_dump({"apps": apps}, sort_keys=False)
    (chart / "values-prod.yaml").write_text(catalogue)
    return [STEPS[0], {**STEPS[1], "app_of_apps": str(chart)}, *STEPS[2:]]


def test_recap_in_argocd_mode_lists_catalogue_apps(monkeypatch, capsys, trial_steps):
    recap = print_recap(monkeypatch, capsys, "argocd", trial_steps)
    assert "Deployment method: argocd" in recap
    assert "operator: enabled" in recap
    assert "app-of-apps: enabled" in recap
    assert "superset: not applicable (managed by the App of Apps)" in recap
    assert "trino: not applicable (managed by the App of Apps)" in recap
    assert catalogue_apps_in_recap(recap) == [
        "db-config",
        "db-data",
        "superset",
        "airflow",
    ]


def test_recap_in_helm_mode_skips_app_of_apps(monkeypatch, capsys, trial_steps):
    recap = print_recap(monkeypatch, capsys, "helm", trial_steps)
    assert "app-of-apps: not applicable (argocd mode only)" in recap
    assert "superset: enabled" in recap
    assert "trino: disabled" in recap
    assert "Applications deployed by the App of Apps" not in recap


def test_recap_without_app_of_apps_does_not_list_catalogue(
    monkeypatch, capsys, trial_steps
):
    trial_steps[1] = {**trial_steps[1], "enable": False}
    recap = print_recap(monkeypatch, capsys, "argocd", trial_steps)
    assert "app-of-apps: disabled" in recap
    assert "Applications deployed by the App of Apps" not in recap


def test_deploy_argocd_builds_root_application_from_install_settings():
    playbook = install.CURR_DIR / "ansible" / "playbooks" / "deploy-argocd.yaml"
    tasks = yaml.safe_load(playbook.read_text())[0]["tasks"]
    definitions = [
        task["kubernetes.core.k8s"]["definition"]
        for task in tasks
        if "kubernetes.core.k8s" in task
    ]
    assert len(definitions) == 1
    root = definitions[0]
    assert root["kind"] == "Application"
    assert "finalizers" not in root["metadata"]
    parameters = root["spec"]["source"]["helm"]["parameters"]
    assert all(parameter["forceString"] is True for parameter in parameters)
    values = {parameter["name"]: parameter["value"] for parameter in parameters}
    assert values.keys() == {"repoURL", "targetRevision", "destination.namespace"}
    assert "argocd_repo_url" in values["repoURL"]
    assert "argocd_target_revision" in values["targetRevision"]
    assert "app_namespace" in values["destination.namespace"]


def test_main_stops_after_failed_step(monkeypatch):
    steps = [chart_step("first"), chart_step("second")]
    options = install.InstallOptions(steps=steps, deployment_method="helm")
    monkeypatch.setattr(install, "load_from_yaml", lambda options_path: options)
    monkeypatch.setattr(install, "prompt_choice", lambda: True)
    run = MagicMock(side_effect=SystemExit(3))
    monkeypatch.setattr(install, "run", run)

    with pytest.raises(SystemExit) as error:
        install.main()

    assert error.value.code == 3
    run.assert_called_once()
    assert "ansible/playbooks/deploy-helm.yaml" in run.call_args.args[0]


def test_failed_playbook_aborts(monkeypatch):
    monkeypatch.setattr(
        install.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 3),
    )
    with pytest.raises(SystemExit) as error:
        install.run(["ansible-playbook", "failed.yaml"])
    assert error.value.code == 3


def test_no_enabled_steps_does_not_run_ansible(monkeypatch):
    options = install.InstallOptions(steps=[], deployment_method="helm")
    monkeypatch.setattr(install, "load_from_yaml", lambda options_path: options)
    monkeypatch.setattr(install, "prompt_choice", lambda: True)
    with patch.object(install, "run") as run:
        install.main()
    run.assert_not_called()


def test_invalid_deployment_method_is_rejected(tmp_path):
    config = tmp_path / "install.yaml"
    config.write_text("deployment_method: invalid\ninstall_steps: []\n")
    with pytest.raises(ValueError, match="Unsupported deployment method"):
        install.load_from_yaml(config)
