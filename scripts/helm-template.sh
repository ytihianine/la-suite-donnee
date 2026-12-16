#!/usr/bin/env bash
set -euo pipefail


# Render each umbrella chart independently with its production values
charts=(
  charts/app-of-apps
  charts/superset
  charts/airflow
  charts/trino
  charts/polaris
  charts/renovatebot
  charts/postgres/config
  charts/postgres/data
  charts/postgres/legacy/config
  charts/postgres/legacy/data
)

# Deployment identity of the App of Apps, provided by the installer at deploy time
app_of_apps_args=(--set repoURL=https://git.example/suite.git --set destination.namespace=ci)

# A rendered resource of the argoproj.io API group (Application, AppProject...),
# quoted or not, top-level or list item. Annotations such as
# argocd.argoproj.io/hook do not match.
argoproj_resource='^[[:space:]-]*apiVersion:[[:space:]]*["'\'']?argoproj\.io/'

cleanup() {
  for chart in "${charts[@]}"; do
    rm -rf "$chart/Chart.lock" "$chart/charts"
  done
}
trap cleanup EXIT

for chart in "${charts[@]}"; do
  echo "==> Rendering $chart"
  helm dependency build "$chart" >/dev/null
  args=("render-${chart//\//}" "$chart" --namespace default)
  values_file="$chart/values-prod.yaml"
  if [ -f "$values_file" ]; then
    args+=(-f "$values_file")
  fi
  if [ "$chart" = "charts/app-of-apps" ]; then
    args+=("${app_of_apps_args[@]}")
  fi
  rendered=$(helm template "${args[@]}")
  # Only the App of Apps may define Argo CD resources
  if [ "$chart" != "charts/app-of-apps" ] && grep -E "$argoproj_resource" <<<"$rendered"; then
    echo "ERROR: $chart renders an argoproj.io resource:" \
      "only charts/app-of-apps may define Argo CD Applications" >&2
    exit 1
  fi
  # Deleting an application must delete its volumes: every StatefulSet that
  # requests PVCs deletes them along with it
  if [ "$chart" != "charts/app-of-apps" ]; then
    python3 scripts/check-pvc-retention.py "$chart" <<<"$rendered"
  fi
done
