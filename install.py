import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from subprocess import CompletedProcess

import yaml

# ==============================
# Variables
# ==============================
# Colors
Color_Off = "\033[0m"
Red = "\033[0;31m"
Green = "\033[0;32m"
Yellow = "\033[0;33m"

# Options
CURR_DIR = Path(__file__).resolve().parent
OPTIONS_PATH = CURR_DIR / "ansible" / "vars" / "install.yaml"
VENV_BIN = CURR_DIR / "env" / ("Scripts" if os.name == "nt" else "bin")
BECOME_PASSWORD_FILE = CURR_DIR / ".become-password"
# Username and token ArgoCD reads a private repository with, ignored by Git
REPO_CREDENTIALS_FILE = CURR_DIR / ".argocd-repo-credentials.yaml"

# A step's type is the single one of these keys it declares
STEP_TYPES = ("playbook", "chart", "app_of_apps")
# Why a step type does not apply to a deployment method
NOT_APPLICABLE = {
    ("chart", "argocd"): "managed by the App of Apps",
    ("app_of_apps", "helm"): "argocd mode only",
}


@dataclass(frozen=True)
class Options:
    name: str
    description: str
    enable: bool
    step_type: str
    data: dict


@dataclass(frozen=True)
class InstallOptions:
    steps: list[Options]
    deployment_method: str
    # Repository ArgoCD reads the App of Apps from, shown in the recap
    repo_url: str = ""
    target_revision: str = ""
    repo_private: bool = False


def parse_step(step: dict) -> Options:
    """Build an install step from its install.yaml entry.

    Raises:
        ValueError: if the entry declares no type key or several of them.
    """
    types = [key for key in STEP_TYPES if key in step]
    if len(types) != 1:
        raise ValueError(
            f"Step '{step['name']}' must declare exactly one of "
            f"{', '.join(STEP_TYPES)}, found: {', '.join(types) or 'none'}"
        )
    return Options(
        name=step["name"],
        description=step["description"],
        enable=step["enable"],
        step_type=types[0],
        data=step,
    )


def parse_repo_private(value: object) -> bool:
    """Return whether the repository ArgoCD reads is private, absent meaning public.

    Raises:
        ValueError: if the value is set but is not a YAML boolean.
    """
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ValueError(f"argocd_repo_private must be true or false, found: {value!r}")
    return value


def check_repo_credentials(repo_url: str, credentials_path: Path) -> None:
    """Check that ArgoCD can be given credentials to read a private repository.

    Messages name the URL, the file or the field at fault, never the token.

    Raises:
        ValueError: if the URL is not an https:// one, or if the credentials
            file is missing, is not a YAML mapping, or lacks a username or a
            token.
    """
    if not repo_url.lower().startswith("https://"):
        raise ValueError(
            "a private repository is only supported over HTTPS: argocd_repo_url "
            f"must be an https:// URL, found: {repo_url}"
        )
    if not credentials_path.is_file():
        raise ValueError(
            f"{credentials_path} is required to read a private repository: "
            "create it with the username and token ArgoCD reads it with"
        )
    try:
        credentials = yaml.safe_load(credentials_path.read_text())
    except yaml.YAMLError as error:
        # PyYAML quotes the faulty line, which may hold the token
        mark = getattr(error, "problem_mark", None)
        where = f" (line {mark.line + 1})" if mark is not None else ""
        raise ValueError(f"{credentials_path} is not valid YAML{where}") from None
    if not isinstance(credentials, dict):
        raise ValueError(
            f"{credentials_path} must be a mapping with username and token keys"
        )
    for field in ("username", "token"):
        if not str(credentials.get(field) or "").strip():
            raise ValueError(f"{field} is required in {credentials_path}")


def load_from_yaml(options_path: Path) -> InstallOptions:
    with options_path.open("r") as f:
        _options = yaml.safe_load(stream=f)

    deployment_method = _options["deployment_method"]
    if deployment_method not in ("helm", "argocd"):
        raise ValueError(f"Unsupported deployment method: {deployment_method}")

    steps = [parse_step(step) for step in _options["install_steps"]]
    repo_private = parse_repo_private(_options.get("argocd_repo_private"))

    bootstraps_app_of_apps = deployment_method == "argocd" and any(
        step.enable and step.step_type == "app_of_apps" for step in steps
    )
    if bootstraps_app_of_apps:
        # Repository and revision ArgoCD reads the App of Apps from
        for field in ("argocd_repo_url", "argocd_target_revision"):
            if not str(_options.get(field) or "").strip():
                raise ValueError(
                    f"{field} is required to bootstrap the App of Apps: "
                    f"set it in {options_path}"
                )
        if repo_private:
            check_repo_credentials(
                str(_options["argocd_repo_url"]).strip(), REPO_CREDENTIALS_FILE
            )

    return InstallOptions(
        steps=steps,
        deployment_method=deployment_method,
        repo_url=str(_options.get("argocd_repo_url") or ""),
        target_revision=str(_options.get("argocd_target_revision") or ""),
        repo_private=repo_private,
    )


def get_skip_reason(step: Options, deployment_method: str) -> str | None:
    """Return why a step does not apply to the deployment method, or None if it does."""
    return NOT_APPLICABLE.get((step.step_type, deployment_method))


def get_playbook(step: Options, deployment_method: str) -> str:
    """Return the playbook that runs a step applicable to the deployment method."""
    if step.step_type == "playbook":
        return step.data["playbook"]
    return f"ansible/playbooks/deploy-{deployment_method}.yaml"


def describe_step(step: Options, deployment_method: str) -> str:
    """Return the recap state of a step: enabled, disabled or not applicable."""
    reason = get_skip_reason(step, deployment_method)
    if reason is not None:
        return f"not applicable ({reason}) {Yellow}-{Color_Off}"
    if step.enable:
        return f"enabled {Green}✔{Color_Off}"
    return f"disabled {Red}✖{Color_Off}"


def describe_repository(options: InstallOptions) -> str:
    """Return the recap line of the repository ArgoCD reads, without credentials."""
    visibility = "private" if options.repo_private else "public"
    return (
        f"ArgoCD repository: {options.repo_url} "
        f"@ {options.target_revision} ({visibility})"
    )


def get_catalogue_apps(app_of_apps: str) -> list[str]:
    """Return the applications enabled in the catalogue of an App of Apps chart."""
    with (CURR_DIR / app_of_apps / "values-prod.yaml").open("r") as f:
        catalogue = yaml.safe_load(f) or {}
    apps = catalogue.get("apps") or {}
    return [name for name, app in apps.items() if (app or {}).get("enabled")]


# ==============================
# Helpers
# ==============================
def build_env() -> dict[str, str]:
    """Return a copy of the environment with the local venv bin dir first in PATH.

    This ensures commands like `ansible-playbook` resolve to the venv ones
    even when the venv is not activated in the calling shell.
    """
    env = os.environ.copy()
    if VENV_BIN.is_dir():
        env["PATH"] = os.pathsep.join((str(VENV_BIN), env.get("PATH", "")))
    if BECOME_PASSWORD_FILE.is_file():
        env["ANSIBLE_BECOME_ASK_PASS"] = "false"
    return env


def run(cmd: Sequence[str], check: bool = True) -> CompletedProcess[str]:
    print(f"$ {' '.join(cmd)}")
    result = subprocess.run(  # noqa: PLW1510
        cmd,
        cwd=CURR_DIR,  # Force execution from current py script location
        env=build_env(),  # Use the local venv for child processes
        text=True,
    )
    if check and result.returncode != 0:
        sys.exit(result.returncode)
    return result


def prompt_choice() -> bool:
    while True:
        print("Do you wish to proceed with the installation?")
        print("1) Yes")
        print("2) No")
        print("3) Cancel")

        choice = input("> ").strip().lower()

        if choice in ("1", "yes"):
            return True

        if choice in ("2", "no", "3", "cancel"):
            return False

        print("Invalid option. Please select 1, 2, or 3.")


# ==============================
# Main
# ==============================
def main() -> None:
    user_options = load_from_yaml(options_path=OPTIONS_PATH)

    print()
    print(
        "This script will install la Suite Donnée with the following installation options:"
    )
    print()
    print(f"Deployment method: {user_options.deployment_method}")
    for step in user_options.steps:
        print(f"\t {step.name}: {describe_step(step, user_options.deployment_method)}")
    for step in user_options.steps:
        bootstrapped = step.step_type == "app_of_apps" and step.enable
        if (
            bootstrapped
            and get_skip_reason(step, user_options.deployment_method) is None
        ):
            app_of_apps = step.data["app_of_apps"]
            print()
            print(describe_repository(user_options))
            print()
            print(
                "Applications deployed by the App of Apps "
                f"({app_of_apps}/values-prod.yaml):"
            )
            for app in get_catalogue_apps(app_of_apps):
                print(f"\t - {app}")
    print()

    choice = prompt_choice()

    if choice:
        print("Proceeding with the installation...")
    else:
        print("Installation aborted by the user.")
        sys.exit(0)

    # ==============================
    # Install la Suite Donnée
    # ==============================
    print("Install la Suite Donnée using the modular method...")

    total = len(user_options.steps)
    for i, step in enumerate(user_options.steps, start=1):
        print(f"[Etape {i}/{total}] [{step.name.upper()}] - {step.description}")
        reason = get_skip_reason(step, user_options.deployment_method)
        if reason is not None:
            print(
                f"{Yellow}{step.name} is not applicable ({reason})... Skipping{Color_Off}"
            )
            continue
        if not step.enable:
            print(f"{Yellow}{step.name} is disabled... Skipping{Color_Off}")
            continue
        become_args = (
            ["--become-password-file", str(BECOME_PASSWORD_FILE)]
            if BECOME_PASSWORD_FILE.is_file()
            else []
        )
        run(
            [
                "ansible-playbook",
                "-i",
                "localhost,",
                *become_args,
                get_playbook(step, user_options.deployment_method),
                "--extra-vars",
                f"@{OPTIONS_PATH}",
                "--extra-vars",
                json.dumps(
                    {
                        "install_step": step.data,
                        # Only the path: the playbook reads the token itself
                        "argocd_repo_credentials_file": str(REPO_CREDENTIALS_FILE),
                    }
                ),
            ]
        )


if __name__ == "__main__":
    main()
