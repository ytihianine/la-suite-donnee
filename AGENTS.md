# La Suite Donnée — AGENTS.md

## Setup

1. `make setup-dev-env && source env/bin/activate` (creates venv + installs packages via `uv` + installs pre-commit hooks)
2. Python 3.12+ required, Node.js 24+ required only for releases (semantic-release)
3. Ansible runs against localhost; adjust `ansible.cfg` `become_exe` if needed

## Commands

| Command | What |
|---|---|
| `make setup-dev-env` | One-shot: create venv, install packages, install pre-commit |
| `make test` | Run `pytest` on `tests/` |
| `make run-pre-commit` | Run all pre-commit hooks manually |
| `make install-la-suite-donnee` | Run `install.py` — the main installation entrypoint |
| `make build-trino` / `build-superset` / `build-airflow` / `build-polaris` | Build custom Docker images (accept `*_VERSION` arg) |
| `make deploy-argocd` / `deploy-argocd-cli` / `deploy-argocd-add-repo` | Deploy ArgoCD / its CLI / add git repos (Ansible playbooks) |
| `make init-databases` | Initialize the config Postgres DB (Ansible playbook) |

## Architecture

- **charts/** — one standalone umbrella chart per app (postgres CNPG and legacy, superset, airflow, renovatebot, polaris, trino), each with `Chart.yaml`, `values-prod.yaml` and optional `templates/`. Each is deployable with Helm alone and holds no ArgoCD definition.
- **charts/app-of-apps/** — the ArgoCD App of Apps, the only source of ArgoCD Applications: one Application per entry enabled in its catalogue (`values-prod.yaml`), ordered by sync waves, without cascade-deletion finalizer. Repo URL, default revision and app namespace are Helm parameters set by the installer. Catalogue keys, paths, names and injected files must match the chart steps of `ansible/vars/install.yaml` (enforced by `tests/test_app_of_apps.py`). Its templates use Go expressions, so they are excluded from `check-yaml` and yamllint; `helm lint` covers them.
- **images/** — Dockerfiles for custom Superset, Airflow, Trino, and Polaris images.
- **ansible/playbooks/** — localhost playbooks for ArgoCD install, ARGOCD CLI, ArgoCD repo add, and DB init, plus `deploy-helm.yaml` (installs a chart in helm mode) and `deploy-argocd.yaml` (creates the App of Apps root Application in argocd mode).
- **install.py** — interactive orchestrator that reads `ansible/vars/install.yaml` (deployment method, namespaces, ArgoCD repo and revision, ordered steps). Each step has exactly one type: `playbook` (both modes), `chart` (helm mode only) or `app_of_apps` (argocd mode only).

## Git / Release

- Trunk-based: `main` is production. Short-lived `feat/` and `fix/` branches merged via PR.
- Releases use semantic-release (`.releaserc`) on **both `main` and `next`** branches, triggered manually via GitHub Actions `workflow_dispatch`.
- Needs `GH_TOKEN` secret with `contents`, `issues`, `pull-requests` write permissions.
- Conventional commits with custom release rules: `custom` = patch, `release` = major.
- Upstream remote: `https://github.com/ytihianine/la-suite-donnee.git`

## Gotchas

- **PVCs must be deleted** before re-deploying Postgres with new passwords. Data loss risk — the README warns explicitly.
- `install.py` runs `make` subcommands from its own directory (`os.getcwd` is overridden). Do not move it.
- No `.env` file is used (`.env.example` was removed). Docker image build versions are passed as `*_VERSION` make args (e.g. `make build-trino TRINO_VERSION=484`).
- CI lint uses Python 3.14 (not 3.12 as in the README prereqs). The Makefile uses `PYTHON := python3` which resolves to whatever is in the venv.
- Renovatebot needs a GitHub token secret in `charts/renovatebot/templates/renovatebot-secret.yaml` and matching `values-prod.yaml` config.

## Style

- Python: `ruff` for linting + formatting (replaces black/isort). Pre-commit hooks apply `--fix` automatically.
- YAML: checked by pre-commit. All Helm values are production overrides in `*-values.yaml`.
