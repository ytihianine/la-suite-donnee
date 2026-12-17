import posixpath
import re
import shutil
import subprocess
from pathlib import Path

import install
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
CHART = REPO_ROOT / "charts" / "app-of-apps"
CATALOGUE = CHART / "values-prod.yaml"
# Helm chart names: lowercase ASCII letters and digits, words separated by dashes
HELM_CHART_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

REPO_URL = "https://git.example/suite.git"
APP_NAMESPACE = "user-demo"
ARGOCD_NAMESPACE = "argocd-demo"
IDENTITY = {"repoURL": REPO_URL, "destination.namespace": APP_NAMESPACE}

SUPERSET_FILE_PARAMETERS = [
    {
        "name": "superset.configOverrides.config_override",
        "path": "superset_config_override.py",
    }
]
TEST_CATALOGUE = {
    "targetRevision": "main",
    "apps": {
        "db-config": {
            "enabled": True,
            "name": "db-config-prod",
            "path": "charts/postgres/config",
        },
        "superset": {
            "enabled": True,
            "path": "charts/superset",
            "syncWave": 1,
            "fileParameters": SUPERSET_FILE_PARAMETERS,
        },
        "airflow": {
            "enabled": True,
            "path": "charts/airflow",
            "syncWave": 1,
            "targetRevision": "feat-x",
        },
        "trino": {"enabled": False, "path": "charts/trino", "syncWave": 2},
    },
}

requires_helm = pytest.mark.skipif(
    shutil.which("helm") is None, reason="helm is not in PATH"
)


def helm_template(
    *args: str, identity: dict[str, str] = IDENTITY
) -> subprocess.CompletedProcess[str]:
    """Render the App of Apps chart with `helm template` and the given identity."""
    set_args = [f"--set={key}={value}" for key, value in identity.items()]
    return subprocess.run(
        [
            "helm",
            "template",
            "la-suite-donnees",
            str(CHART),
            "--namespace",
            ARGOCD_NAMESPACE,
            *set_args,
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def parse_applications(manifests: str) -> dict[str, dict]:
    """Return the rendered Applications, indexed by name."""
    documents = [doc for doc in yaml.safe_load_all(manifests) if doc]
    assert all(doc["kind"] == "Application" for doc in documents)
    return {doc["metadata"]["name"]: doc for doc in documents}


@pytest.fixture
def applications(tmp_path: Path) -> dict[str, dict]:
    """Applications rendered from TEST_CATALOGUE, indexed by name."""
    values = tmp_path / "values.yaml"
    values.write_text(yaml.safe_dump(TEST_CATALOGUE))
    result = helm_template("-f", str(values))
    assert result.returncode == 0, result.stderr
    return parse_applications(result.stdout)


@requires_helm
def test_only_enabled_entries_are_rendered(applications):
    assert sorted(applications) == ["airflow", "db-config-prod", "superset"]


@requires_helm
def test_application_name_defaults_to_entry_key(applications):
    assert "db-config-prod" in applications  # explicit name
    assert "db-config" not in applications
    assert "superset" in applications  # entry key


@requires_helm
def test_applications_use_deployment_identity(applications):
    for app in applications.values():
        assert app["metadata"]["namespace"] == ARGOCD_NAMESPACE
        assert app["spec"]["project"] == "default"
        assert app["spec"]["source"]["repoURL"] == REPO_URL
        assert app["spec"]["source"]["helm"]["valueFiles"] == ["values-prod.yaml"]
        assert app["spec"]["destination"] == {
            "server": "https://kubernetes.default.svc",
            "namespace": APP_NAMESPACE,
        }
    assert applications["superset"]["spec"]["source"]["path"] == "charts/superset"


@requires_helm
def test_entry_target_revision_overrides_default(applications):
    assert applications["airflow"]["spec"]["source"]["targetRevision"] == "feat-x"
    assert applications["superset"]["spec"]["source"]["targetRevision"] == "main"
    assert applications["db-config-prod"]["spec"]["source"]["targetRevision"] == "main"


@requires_helm
def test_file_parameters_are_passed_through(applications):
    superset_helm = applications["superset"]["spec"]["source"]["helm"]
    assert superset_helm["fileParameters"] == SUPERSET_FILE_PARAMETERS
    assert "fileParameters" not in applications["airflow"]["spec"]["source"]["helm"]


@requires_helm
def test_sync_wave_annotation_defaults_to_zero(applications):
    waves = {
        name: app["metadata"]["annotations"]["argocd.argoproj.io/sync-wave"]
        for name, app in applications.items()
    }
    assert waves == {"db-config-prod": "0", "superset": "1", "airflow": "1"}


@requires_helm
def test_applications_delete_their_resources_in_cascade(applications):
    # Foreground variant: an Application disappears only after its resources
    for app in applications.values():
        assert app["metadata"]["finalizers"] == [
            "resources-finalizer.argocd.argoproj.io"
        ]


@requires_helm
def test_sync_policy_is_automated_with_retry(applications):
    for app in applications.values():
        assert app["spec"]["syncPolicy"] == {
            "automated": {"prune": True, "selfHeal": True},
            "retry": {
                "limit": 5,
                "backoff": {"duration": "10s", "factor": 2, "maxDuration": "3m"},
            },
        }


@requires_helm
def test_shipped_catalogue_renders_its_enabled_entries():
    apps = yaml.safe_load(CATALOGUE.read_text())["apps"]
    expected = sorted(
        entry.get("name", key) for key, entry in apps.items() if entry.get("enabled")
    )
    result = helm_template("-f", str(CATALOGUE))
    assert result.returncode == 0, result.stderr
    assert sorted(parse_applications(result.stdout)) == expected


@requires_helm
@pytest.mark.parametrize("missing", ["repoURL", "destination.namespace"])
def test_missing_deployment_identity_fails(missing):
    identity = {key: value for key, value in IDENTITY.items() if key != missing}
    result = helm_template("-f", str(CATALOGUE), identity=identity)
    assert result.returncode != 0
    assert f"{missing} est obligatoire" in result.stderr


@requires_helm
def test_cnpg_and_legacy_databases_enabled_together_fail():
    result = helm_template(
        "-f",
        str(CATALOGUE),
        "--set=apps.db-config.enabled=true",
        "--set=apps.legacy-db-config.enabled=true",
    )
    assert result.returncode != 0
    assert "nom d'Application en double : db-config-prod" in result.stderr


def alignment_errors(apps: dict[str, dict], chart_steps: dict[str, dict]) -> list[str]:
    """List the differences between the catalogue and the chart steps of install.yaml.

    Both sides must declare the same charts, under the same keys, with the same
    name (Application and Helm release) and the same injected files. Catalogue
    file paths are relative to the chart, install.yaml ones to the repository.
    Each message names the entry and the chart concerned.
    """
    errors = []
    for key in sorted(chart_steps.keys() - apps.keys()):
        chart = chart_steps[key]["chart"]
        errors.append(f"{key}: chart {chart} is in install.yaml, not in the catalogue")
    for key in sorted(apps.keys() - chart_steps.keys()):
        chart = apps[key].get("path")
        errors.append(f"{key}: chart {chart} is in the catalogue, not in install.yaml")
    for key in sorted(apps.keys() & chart_steps.keys()):
        entry, step = apps[key], chart_steps[key]
        if entry.get("path") != step["chart"]:
            errors.append(
                f"{key}: catalogue path {entry.get('path')} "
                f"!= install.yaml chart {step['chart']}"
            )
        name = entry.get("name", key)
        if name != step.get("release_name"):
            errors.append(
                f"{key} ({step['chart']}): Application name {name} "
                f"!= install.yaml release_name {step.get('release_name')}"
            )
        chart_dir = entry.get("path", "")
        file_parameters = sorted(
            (p["name"], posixpath.normpath(posixpath.join(chart_dir, p["path"])))
            for p in entry.get("fileParameters", [])
        )
        file_values = sorted(
            (v["name"], posixpath.normpath(v["path"]))
            for v in step.get("file_values", [])
        )
        if file_parameters != file_values:
            errors.append(
                f"{key} ({step['chart']}): catalogue fileParameters "
                f"{file_parameters} != install.yaml file_values {file_values}"
            )
    return errors


def test_catalogue_is_aligned_with_install_chart_steps():
    apps = yaml.safe_load(CATALOGUE.read_text())["apps"]
    options = install.load_from_yaml(install.OPTIONS_PATH)
    chart_steps = {
        step.name: step.data for step in options.steps if step.step_type == "chart"
    }
    errors = alignment_errors(apps, chart_steps)
    assert not errors, "\n".join(errors)


def aligned_configuration() -> tuple[dict, dict]:
    """Return an aligned catalogue and chart steps, to be altered by a test."""
    apps = {
        "db-config": {
            "enabled": True,
            "name": "db-config-prod",
            "path": "charts/postgres/config",
        },
        "superset": {
            "enabled": False,
            "path": "charts/superset",
            "fileParameters": SUPERSET_FILE_PARAMETERS,
        },
    }
    chart_steps = {
        "db-config": {
            "chart": "charts/postgres/config",
            "release_name": "db-config-prod",
        },
        "superset": {
            "chart": "charts/superset",
            "release_name": "superset",
            "file_values": [
                {
                    "name": "superset.configOverrides.config_override",
                    "path": "charts/superset/superset_config_override.py",
                }
            ],
        },
    }
    return apps, chart_steps


def test_alignment_accepts_aligned_configuration():
    assert alignment_errors(*aligned_configuration()) == []


def test_alignment_reports_release_name_mismatch():
    apps, chart_steps = aligned_configuration()
    chart_steps["db-config"]["release_name"] = "db-config"
    (error,) = alignment_errors(apps, chart_steps)
    assert error.startswith("db-config (charts/postgres/config): Application name")


@pytest.mark.parametrize(
    ("removed_from", "expected"),
    [
        (
            "install.yaml",
            "superset: chart charts/superset is in the catalogue, not in install.yaml",
        ),
        (
            "catalogue",
            "superset: chart charts/superset is in install.yaml, not in the catalogue",
        ),
    ],
)
def test_alignment_reports_chart_on_one_side_only(removed_from, expected):
    apps, chart_steps = aligned_configuration()
    del (chart_steps if removed_from == "install.yaml" else apps)["superset"]
    assert alignment_errors(apps, chart_steps) == [expected]


def test_alignment_reports_chart_path_mismatch():
    apps, chart_steps = aligned_configuration()
    apps["db-config"]["path"] = "charts/postgres/legacy/config"
    (error,) = alignment_errors(apps, chart_steps)
    assert error.startswith("db-config: catalogue path charts/postgres/legacy/config")


def test_alignment_reports_file_parameters_mismatch():
    apps, chart_steps = aligned_configuration()
    chart_steps["superset"]["file_values"][0]["path"] = "superset_config_override.py"
    (error,) = alignment_errors(apps, chart_steps)
    assert error.startswith("superset (charts/superset): catalogue fileParameters")


def root_name_errors(chart_name: str, release_name: str) -> list[str]:
    """List the problems with the names of the App of Apps chart and root Application.

    The chart is named like the root Application it is deployed as (the
    release_name of the app_of_apps step of install.yaml), with a valid Helm
    chart name. Each message gives the values concerned.
    """
    errors = []
    if chart_name != release_name:
        errors.append(
            f"Chart.yaml name {chart_name} "
            f"!= install.yaml app_of_apps release_name {release_name}"
        )
    if not HELM_CHART_NAME.fullmatch(chart_name):
        errors.append(
            f"Chart.yaml name {chart_name} is not a valid Helm chart name: "
            "lowercase ASCII letters, digits and dashes only"
        )
    return errors


def test_root_application_is_named_like_the_chart():
    chart_name = yaml.safe_load((CHART / "Chart.yaml").read_text())["name"]
    options = install.load_from_yaml(install.OPTIONS_PATH)
    (step,) = [step for step in options.steps if step.step_type == "app_of_apps"]
    errors = root_name_errors(chart_name, step.data["release_name"])
    assert not errors, "\n".join(errors)
    assert chart_name == "la-suite-donnees"


def test_root_name_reports_mismatch_with_both_values():
    (error,) = root_name_errors("la-suite-donnees", "app-of-apps")
    assert error == (
        "Chart.yaml name la-suite-donnees "
        "!= install.yaml app_of_apps release_name app-of-apps"
    )


@pytest.mark.parametrize("name", ["la-suite-données", "La-Suite-Donnees", "suite_"])
def test_root_name_rejects_invalid_helm_chart_name(name):
    (error,) = root_name_errors(name, name)
    assert error.startswith(f"Chart.yaml name {name} is not a valid Helm chart name")
