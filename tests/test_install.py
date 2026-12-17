import json
import re
import subprocess
import traceback
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import install
import pytest
import yaml
from jinja2.nativetypes import NativeEnvironment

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
        "release_name": "la-suite-donnees",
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
        json.dumps(
            {
                "install_step": step,
                "argocd_repo_credentials_file": str(install.REPO_CREDENTIALS_FILE),
            }
        ),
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


PRIVATE_FIELDS = {**ARGOCD_FIELDS, "argocd_repo_private": True}
# Fake token: a test fails if it shows up in a message or a command
TOKEN = "tok-3f9a-not-a-real-token"


@pytest.fixture
def credentials_file(monkeypatch, tmp_path) -> Path:
    """Valid repository credentials file the installer reads, in tmp_path."""
    path = tmp_path / ".argocd-repo-credentials.yaml"
    path.write_text(yaml.safe_dump({"username": "reader", "token": TOKEN}))
    monkeypatch.setattr(install, "REPO_CREDENTIALS_FILE", path)
    return path


def load_error(tmp_path, steps: list[dict] = STEPS, **fields) -> ValueError:
    """Return the error raised when loading an argocd install.yaml with the fields."""
    config = write_config(tmp_path, steps, deployment_method="argocd", **fields)
    with pytest.raises(ValueError) as error:
        install.load_from_yaml(config)
    return error.value


@pytest.mark.parametrize("fields", [{}, {"argocd_repo_private": None}])
def test_repository_is_public_when_privacy_is_not_set(tmp_path, fields):
    config = write_config(
        tmp_path, STEPS, deployment_method="argocd", **ARGOCD_FIELDS, **fields
    )
    assert install.load_from_yaml(config).repo_private is False


@pytest.mark.parametrize("private", [True, False])
def test_repository_privacy_accepts_booleans(tmp_path, credentials_file, private):
    fields = {**ARGOCD_FIELDS, "argocd_repo_private": private}
    config = write_config(tmp_path, STEPS, deployment_method="argocd", **fields)
    assert install.load_from_yaml(config).repo_private is private


@pytest.mark.parametrize("method", ["helm", "argocd"])
def test_non_boolean_repository_privacy_stops_before_any_playbook(
    monkeypatch, tmp_path, method
):
    fields = {**ARGOCD_FIELDS, "argocd_repo_private": "oui"}
    config = write_config(tmp_path, STEPS, deployment_method=method, **fields)
    monkeypatch.setattr(install, "OPTIONS_PATH", config)
    with (
        patch.object(install, "run") as run,
        pytest.raises(ValueError, match="argocd_repo_private must be true or false"),
    ):
        install.main()
    run.assert_not_called()


def test_private_repository_requires_credentials_file(
    monkeypatch, tmp_path, credentials_file
):
    credentials_file.unlink()
    config = write_config(tmp_path, STEPS, deployment_method="argocd", **PRIVATE_FIELDS)
    monkeypatch.setattr(install, "OPTIONS_PATH", config)
    with (
        patch.object(install, "run") as run,
        pytest.raises(ValueError, match=f"{credentials_file} is required"),
    ):
        install.main()
    run.assert_not_called()


@pytest.mark.parametrize(
    ("credentials", "field"),
    [
        ({"username": "reader", "token": ""}, "token"),
        ({"username": "reader", "token": "   "}, "token"),
        ({"username": "reader", "token": None}, "token"),
        ({"token": TOKEN}, "username"),
    ],
)
def test_private_repository_requires_username_and_token(
    tmp_path, credentials_file, credentials, field
):
    credentials_file.write_text(yaml.safe_dump(credentials))
    error = load_error(tmp_path, **PRIVATE_FIELDS)
    assert str(error) == f"{field} is required in {credentials_file}"


def test_private_repository_credentials_must_be_a_mapping(tmp_path, credentials_file):
    credentials_file.write_text(f"- {TOKEN}\n")
    error = load_error(tmp_path, **PRIVATE_FIELDS)
    assert "must be a mapping with username and token keys" in str(error)
    assert TOKEN not in str(error)


def test_invalid_credentials_yaml_does_not_show_token(tmp_path, credentials_file):
    credentials_file.write_text(f"username: reader\ntoken: {TOKEN}: [\n")
    error = load_error(tmp_path, **PRIVATE_FIELDS)
    assert str(error) == f"{credentials_file} is not valid YAML (line 2)"
    # The PyYAML error, which quotes the line, is not chained to the traceback
    assert TOKEN not in "".join(traceback.format_exception(error))


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:org/suite.git",
        "ssh://git@github.com/org/suite.git",
        "http://git.example/suite.git",
    ],
)
def test_private_repository_requires_https_url(tmp_path, credentials_file, url):
    error = load_error(tmp_path, **{**PRIVATE_FIELDS, "argocd_repo_url": url})
    assert "only supported over HTTPS" in str(error)
    assert url in str(error)


@pytest.mark.parametrize(
    "url", ["https://git.example/suite.git", "HTTPS://git.example/suite.git"]
)
def test_private_repository_accepts_valid_credentials(tmp_path, credentials_file, url):
    fields = {**PRIVATE_FIELDS, "argocd_repo_url": url}
    config = write_config(tmp_path, STEPS, deployment_method="argocd", **fields)
    options = install.load_from_yaml(config)
    assert options.repo_private is True
    assert options.repo_url == url


# Copied to REPO_CREDENTIALS_FILE by `make setup-dev-env`
CREDENTIALS_TEMPLATE = install.CURR_DIR / ".argocd-repo-credentials.example.yaml"


def test_credentials_template_holds_the_fields_the_installer_reads():
    template = yaml.safe_load(CREDENTIALS_TEMPLATE.read_text())
    assert template == {"username": "", "token": ""}


def test_unfilled_credentials_template_is_refused(monkeypatch, tmp_path):
    copy = tmp_path / ".argocd-repo-credentials.yaml"
    copy.write_text(CREDENTIALS_TEMPLATE.read_text())
    monkeypatch.setattr(install, "REPO_CREDENTIALS_FILE", copy)
    error = load_error(tmp_path, **PRIVATE_FIELDS)
    assert str(error) == f"username is required in {copy}"


@pytest.mark.parametrize(
    ("path", "ignored"),
    [(install.REPO_CREDENTIALS_FILE, True), (CREDENTIALS_TEMPLATE, False)],
)
def test_only_the_credentials_copy_is_ignored_by_git(path, ignored):
    check = subprocess.run(
        ["git", "check-ignore", "--quiet", "--no-index", str(path)],
        cwd=install.CURR_DIR,
        check=False,
    )
    assert check.returncode == (0 if ignored else 1)


@pytest.mark.parametrize(
    ("method", "steps", "private"),
    [
        # public repository
        ("argocd", STEPS, False),
        # private repository, but nothing bootstraps the App of Apps
        ("helm", STEPS, True),
        ("argocd", [STEPS[0], {**STEPS[1], "enable": False}], True),
    ],
)
def test_credentials_are_only_required_to_bootstrap_a_private_repository(
    tmp_path, credentials_file, method, steps, private
):
    credentials_file.unlink()
    fields = {**ARGOCD_FIELDS, "argocd_repo_private": private}
    config = write_config(tmp_path, steps, deployment_method=method, **fields)
    assert install.load_from_yaml(config).deployment_method == method


def test_playbooks_get_credentials_path_but_never_token(
    monkeypatch, capsys, tmp_path, credentials_file
):
    config = write_config(tmp_path, STEPS, deployment_method="argocd", **PRIVATE_FIELDS)
    monkeypatch.setattr(install, "OPTIONS_PATH", config)
    monkeypatch.setattr(install, "prompt_choice", lambda: True)
    monkeypatch.setattr(install, "BECOME_PASSWORD_FILE", Path("/nonexistent"))
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    # The real install.run prints each command before running it
    monkeypatch.setattr(install.subprocess, "run", fake_run)
    install.main()

    assert len(commands) == 2
    for command in commands:
        extra_vars = json.loads(command[-1])
        assert extra_vars["argocd_repo_credentials_file"] == str(credentials_file)
        assert not any(TOKEN in arg for arg in command)
    assert TOKEN not in capsys.readouterr().out


def print_recap(
    monkeypatch, capsys, method: str, steps: list[dict], **repository
) -> str:
    """Return what the installer prints before the user declines to proceed.

    The repository fields (repo_url, target_revision, repo_private) are passed
    to InstallOptions.
    """
    options = install.InstallOptions(
        steps=[install.parse_step(step) for step in steps],
        deployment_method=method,
        **repository,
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
    assert "ArgoCD repository" not in recap


def test_recap_shows_public_repository(monkeypatch, capsys, trial_steps):
    recap = print_recap(
        monkeypatch,
        capsys,
        "argocd",
        trial_steps,
        repo_url="https://git.example/suite.git",
        target_revision="main",
    )
    assert "ArgoCD repository: https://git.example/suite.git @ main (public)" in recap


def test_recap_in_helm_mode_does_not_show_repository(monkeypatch, capsys, trial_steps):
    recap = print_recap(
        monkeypatch,
        capsys,
        "helm",
        trial_steps,
        repo_url="https://git.example/suite.git",
        target_revision="main",
        repo_private=True,
    )
    assert "ArgoCD repository" not in recap


def test_recap_shows_private_repository_without_credentials(
    monkeypatch, capsys, tmp_path, trial_steps, credentials_file
):
    fields = {
        "argocd_repo_url": "https://github.com/org/suite.git",
        "argocd_target_revision": "main",
        "argocd_repo_private": True,
    }
    config = write_config(tmp_path, trial_steps, deployment_method="argocd", **fields)
    monkeypatch.setattr(install, "OPTIONS_PATH", config)
    monkeypatch.setattr(install, "prompt_choice", lambda: False)
    with patch.object(install, "run") as run, pytest.raises(SystemExit):
        install.main()
    run.assert_not_called()
    recap = capsys.readouterr().out
    assert (
        "ArgoCD repository: https://github.com/org/suite.git @ main (private)" in recap
    )
    assert "reader" not in recap
    assert TOKEN not in recap


DEPLOY_ARGOCD = install.CURR_DIR / "ansible" / "playbooks" / "deploy-argocd.yaml"
# Ansible variable holding the username and token, not the file path
CREDENTIALS_VAR = re.compile(r"\bargocd_repo_credentials\b(?!_file)")


def deploy_argocd_tasks() -> list[dict]:
    """Return the top-level tasks of the App of Apps bootstrap playbook."""
    return yaml.safe_load(DEPLOY_ARGOCD.read_text())[0]["tasks"]


def flatten(tasks: list[dict]) -> list[dict]:
    """Return the tasks with the ones nested in block, rescue and always."""
    flat = []
    for task in tasks:
        flat.append(task)
        for section in ("block", "rescue", "always"):
            flat.extend(flatten(task.get(section, [])))
    return flat


def k8s_task(tasks: list[dict], state: str, kind: str) -> dict:
    """Return the single kubernetes.core.k8s task applying a state to a kind."""
    (task,) = [
        task
        for task in tasks
        if "kubernetes.core.k8s" in task
        and task["kubernetes.core.k8s"].get("state", "present") == state
        and (
            task["kubernetes.core.k8s"].get("kind")
            or task["kubernetes.core.k8s"]["definition"]["kind"]
        )
        == kind
    ]
    return task


def test_deploy_argocd_builds_root_application_from_install_settings():
    root = k8s_task(deploy_argocd_tasks(), "present", "Application")[
        "kubernetes.core.k8s"
    ]["definition"]
    # Deleting the root, even with kubectl, deletes everything it deployed
    assert root["metadata"]["finalizers"] == ["resources-finalizer.argocd.argoproj.io"]
    parameters = root["spec"]["source"]["helm"]["parameters"]
    assert all(parameter["forceString"] is True for parameter in parameters)
    values = {parameter["name"]: parameter["value"] for parameter in parameters}
    assert values.keys() == {"repoURL", "targetRevision", "destination.namespace"}
    assert "argocd_repo_url" in values["repoURL"]
    assert "argocd_target_revision" in values["targetRevision"]
    assert "app_namespace" in values["destination.namespace"]


def test_deploy_argocd_registers_private_repository_before_root_application():
    tasks = deploy_argocd_tasks()
    (load,) = [task for task in tasks if "ansible.builtin.include_vars" in task]
    register = k8s_task(tasks, "present", "Secret")
    remove = k8s_task(tasks, "absent", "Secret")
    root = k8s_task(tasks, "present", "Application")

    assert load["ansible.builtin.include_vars"] == {
        "file": "{{ argocd_repo_credentials_file }}",
        "name": "argocd_repo_credentials",
    }
    secret = register["kubernetes.core.k8s"]["definition"]
    assert secret["metadata"]["labels"]["argocd.argoproj.io/secret-type"] == (
        "repository"
    )
    assert secret["stringData"]["type"] == "git"
    assert "argocd_repo_url" in secret["stringData"]["url"]
    assert "argocd_repo_credentials.username" in secret["stringData"]["username"]
    assert "argocd_repo_credentials.token" in secret["stringData"]["password"]

    # Registered only for a private repository, removed for a public one
    assert load["when"] == register["when"] == "repo_private | bool"
    assert remove["when"] == "not (repo_private | bool)"
    assert remove["kubernetes.core.k8s"]["name"] == secret["metadata"]["name"]
    assert remove["kubernetes.core.k8s"]["namespace"] == secret["metadata"]["namespace"]

    # The Secret exists before Argo CD first reads the repository
    assert tasks.index(load) < tasks.index(register) < tasks.index(root)
    assert tasks.index(remove) < tasks.index(root)


def test_deploy_argocd_wait_failure_reports_argocd_errors():
    (wait,) = [task for task in deploy_argocd_tasks() if "rescue" in task]
    (report,) = wait["rescue"]
    assert "status.conditions" in report["vars"]["argocd_errors"]
    message = report["ansible.builtin.fail"]["msg"]
    assert "argocd_errors" in message
    assert "argocd_repo_credentials_file" in message
    assert "kubectl get applications" in message


def test_deploy_argocd_never_shows_credentials():
    tasks = flatten(deploy_argocd_tasks())
    reading = [task for task in tasks if CREDENTIALS_VAR.search(yaml.safe_dump(task))]
    assert len(reading) == 2  # loading the file and creating the Secret
    for task in reading:
        assert task.get("no_log") is True, task["name"]
    for task in tasks:
        if "kubernetes.core.k8s" in task:
            # apply would copy the token into the last-applied annotation
            assert not task["kubernetes.core.k8s"].get("apply"), task["name"]


def root_guard(tasks: list[dict]) -> tuple[dict, dict]:
    """Return the tasks listing the Applications and refusing a second root."""
    (listing,) = [task for task in tasks if "kubernetes.core.k8s_info" in task]
    (guard,) = [task for task in tasks if "ansible.builtin.fail" in task]
    return listing, guard


def test_deploy_argocd_checks_for_another_root_before_any_change():
    tasks = deploy_argocd_tasks()
    listing, guard = root_guard(tasks)
    (load,) = [task for task in tasks if "ansible.builtin.include_vars" in task]
    changes = [task for task in tasks if "kubernetes.core.k8s" in task]

    assert listing["kubernetes.core.k8s_info"] == {
        "api_version": "argoproj.io/v1alpha1",
        "kind": "Application",
        "namespace": "{{ argocd_namespace }}",
    }
    assert listing["register"] in guard["vars"]["other_roots"]
    # Neither the credentials nor the cluster are touched before the check
    assert tasks.index(listing) < tasks.index(guard) < tasks.index(load)
    assert all(tasks.index(guard) < tasks.index(task) for task in changes)


def application(name: str, path: str | None = None) -> dict:
    """Return an Application as listed by k8s_info, from a single source or not."""
    if path is None:
        return {"metadata": {"name": name}, "spec": {"sources": []}}
    source = {"repoURL": "https://git.example/suite.git", "path": path}
    return {"metadata": {"name": name}, "spec": {"source": source}}


def other_roots(applications: list[dict], app_of_apps: str) -> list[str]:
    """Return the Applications the guard reports, rendering its own expressions."""
    _, guard = root_guard(deploy_argocd_tasks())
    env = NativeEnvironment()
    context = {
        "install_step": {
            "app_of_apps": app_of_apps,
            "release_name": "la-suite-donnees",
        },
        "argocd_applications": {"resources": applications},
    }
    context["root_chart_path"] = env.from_string(
        guard["vars"]["root_chart_path"]
    ).render(context)
    found = env.from_string(guard["vars"]["other_roots"]).render(context)
    fails = env.from_string("{{ " + guard["when"] + " }}").render(
        context | {"other_roots": found}
    )
    assert fails is bool(found)
    return found


@pytest.mark.parametrize(
    ("applications", "app_of_apps", "expected"),
    [
        # Root created under the former release_name, next to an app chart
        (
            [
                application("app-of-apps", "charts/app-of-apps"),
                application("superset", "charts/superset"),
            ],
            "charts/app-of-apps",
            ["app-of-apps"],
        ),
        (
            [application("app-of-apps", "charts/app-of-apps/")],
            "charts/app-of-apps",
            ["app-of-apps"],
        ),
        (
            [application("app-of-apps", "charts/app-of-apps")],
            "charts/app-of-apps/",
            ["app-of-apps"],
        ),
        # The root of this release_name is updated, not refused
        (
            [application("la-suite-donnees", "charts/app-of-apps")],
            "charts/app-of-apps",
            [],
        ),
        ([application("superset", "charts/superset")], "charts/app-of-apps", []),
        ([application("multi-source")], "charts/app-of-apps", []),
        ([], "charts/app-of-apps", []),
    ],
)
def test_deploy_argocd_refuses_another_root(applications, app_of_apps, expected):
    assert other_roots(applications, app_of_apps) == expected


def test_deploy_argocd_refusal_explains_the_migration():
    _, guard = root_guard(deploy_argocd_tasks())
    message = guard["ansible.builtin.fail"]["msg"]
    assert "other_roots" in message
    assert "--cascade=false" in message
    assert "readme.md" in message
    # The cited section exists, listed in the table of contents
    (section,) = re.findall(r'"([^"]+)" of readme.md', message)
    assert section == "Mise à niveau vers le nom la-suite-donnees"
    readme = (install.CURR_DIR / "readme.md").read_text().splitlines()
    assert f"## {section}" in readme
    anchor = section.lower().replace(" ", "-")
    assert f"  - [{section}](#{anchor})" in readme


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
