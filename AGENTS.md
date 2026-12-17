# La Suite Donnée — AGENTS.md

## Setup

1. `make setup-dev-env && source env/bin/activate` (creates venv + installs packages via `uv` + installs pre-commit hooks + copies `.argocd-repo-credentials.example.yaml` to `.argocd-repo-credentials.yaml` if missing)
2. Python 3.12+ required, Node.js 24+ required only for releases (semantic-release)
3. Ansible runs against localhost; adjust `ansible.cfg` `become_exe` if needed

## Commands

| Command | What |
|---|---|
| `make setup-dev-env` | One-shot: create venv, install packages, install pre-commit, create the repo credentials file |
| `make create-repo-credentials` | Copy the credentials template to `.argocd-repo-credentials.yaml` (mode 600), never overwriting an existing file |
| `make test` | Run `pytest` on `tests/` |
| `make run-pre-commit` | Run all pre-commit hooks manually |
| `make install-la-suite-donnee` | Run `install.py` — the main installation entrypoint |
| `make build-trino` / `build-superset` / `build-airflow` / `build-polaris` | Build custom Docker images (accept `*_VERSION` arg) |
| `make deploy-argocd` / `deploy-argocd-cli` | Deploy ArgoCD / its CLI (Ansible playbooks) |
| `make init-databases` | Initialize the config Postgres DB (Ansible playbook) |

## Architecture

- **charts/** — one standalone umbrella chart per app (postgres CNPG and legacy, superset, airflow, renovatebot, polaris, trino), each with `Chart.yaml`, `values-prod.yaml` and optional `templates/`. Each is deployable with Helm alone and holds no ArgoCD definition.
- **charts/app-of-apps/** — the ArgoCD App of Apps (chart and root Application both named `la-suite-donnees`: `Chart.yaml` `name` = `release_name` of the `app-of-apps` step, enforced by `tests/test_app_of_apps.py`), the only source of ArgoCD Applications: one Application per entry enabled in its catalogue (`values-prod.yaml`), ordered by sync waves. The generated Applications and the root Application (created by `deploy-argocd.yaml`) carry the foreground cascade-deletion finalizer `resources-finalizer.argocd.argoproj.io`: deleting the root, or disabling, removing or renaming a catalogue entry, deletes the app's resources, data included. Self-heal restores a generated Application's finalizer if it is removed by hand; only a non-cascading deletion of the root keeps resources (see the README). Repo URL, default revision and app namespace are Helm parameters set by the installer. Catalogue keys, paths, names and injected files must match the chart steps of `ansible/vars/install.yaml` (enforced by `tests/test_app_of_apps.py`). Its templates use Go expressions, so they are excluded from `check-yaml` and yamllint; `helm lint` covers them.
- **images/** — Dockerfiles for custom Superset, Airflow, Trino, and Polaris images.
- **ansible/playbooks/** — localhost playbooks for ArgoCD install, ARGOCD CLI and DB init, plus `deploy-helm.yaml` (installs a chart in helm mode) and `deploy-argocd.yaml` (creates the App of Apps root Application in argocd mode).
- **install.py** — interactive orchestrator that reads `ansible/vars/install.yaml` (deployment method, namespaces, ArgoCD repo and revision, ordered steps). Each step has exactly one type: `playbook` (both modes), `chart` (helm mode only) or `app_of_apps` (argocd mode only).

## Git / Release

- Trunk-based: `main` is production. Short-lived `feat/` and `fix/` branches merged via PR.
- Releases use semantic-release (`.releaserc`) on **both `main` and `next`** branches, triggered manually via GitHub Actions `workflow_dispatch`.
- Needs `GH_TOKEN` secret with `contents`, `issues`, `pull-requests` write permissions.
- Conventional commits with custom release rules: `custom` = patch, `release` = major.
- Upstream remote: `https://github.com/ytihianine/la-suite-donnee.git`

## Gotchas

- **PVCs must be deleted** before re-deploying Postgres with new passwords. Deleting a database now deletes its PVCs, and so its data: CNPG clusters own their PVCs, and the legacy Bitnami charts set `persistentVolumeClaimRetentionPolicy.whenDeleted: Delete`. This applies to disabling the catalogue entry, deleting the App of Apps and `helm uninstall`. Back up first; the README warns explicitly.
- **StatefulSet volumes**: `scripts/helm-template.sh` (Helm Render CI) pipes each rendered app chart to `scripts/check-pvc-retention.py`, which fails on any StatefulSet with `volumeClaimTemplates` whose `persistentVolumeClaimRetentionPolicy.whenDeleted` is not `Delete`. Set it in the chart's `values-prod.yaml` when enabling persistence.
- `install.py` runs `make` subcommands from its own directory (`os.getcwd` is overridden). Do not move it.
- No `.env` file is used (`.env.example` was removed). Docker image build versions are passed as `*_VERSION` make args (e.g. `make build-trino TRINO_VERSION=484`).
- CI lint uses Python 3.14 (not 3.12 as in the README prereqs). The Makefile uses `PYTHON := python3` which resolves to whatever is in the venv.
- **Private deployment repo**: with `argocd_repo_private: true` in `ansible/vars/install.yaml`, `install.py` reads ArgoCD's `username` and `token` from `.argocd-repo-credentials.yaml` (project root, gitignored), copied with empty fields from the versioned template `.argocd-repo-credentials.example.yaml` by `make setup-dev-env`. Fill in the copy, never the template; `tests/test_install.py` keeps the template's keys aligned with the installer's check. The file is only read in argocd mode with the `app-of-apps` step enabled, and the repo URL must be `https://`. Only the file's path is passed to Ansible: never put the token on a command line or in an error message. `deploy-argocd.yaml` writes the credentials to the ArgoCD repository Secret `la-suite-donnees-repo` (`<release_name>-repo`, in `argocd_namespace`, `no_log`, never `apply: true`) before creating the root Application, and deletes that Secret when the repo is public. The Secret is not in Git: re-run the `app-of-apps` step to recreate it or rotate the token.
- **Renaming the root Application**: `deploy-argocd.yaml` first lists the Applications of `argocd_namespace` and fails, before touching the credentials or the cluster, if another Application deploys the `app_of_apps` chart path under a name other than the step's `release_name` (e.g. the former root `app-of-apps`). Two roots would fight over the generated Applications, and deleting one in cascade deletes the apps and their data: delete the old root without cascade first (README « Mise à niveau vers le nom la-suite-donnees »), then delete its `<old name>-repo` Secret by hand. The guard's filter uses core Jinja2 only, so `tests/test_install.py` renders it with `NativeEnvironment`.
- Renovatebot needs a GitHub token secret in `charts/renovatebot/templates/renovatebot-secret.yaml` and matching `values-prod.yaml` config.

## Style

- Python: `ruff` for linting + formatting (replaces black/isort). Pre-commit hooks apply `--fix` automatically.
- YAML: checked by pre-commit. All Helm values are production overrides in `*-values.yaml`.
