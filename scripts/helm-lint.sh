#!/usr/bin/env bash
set -euo pipefail

# Add helm repositories
helm repo add bitnami https://charts.bitnami.com/bitnami
helm repo add apache https://airflow.apache.org
helm repo add apache-superset http://apache.github.io/superset/
helm repo add trinodb https://trinodb.github.io/charts/
helm repo add polaris https://downloads.apache.org/polaris/helm-chart
helm repo add renovatebot https://docs.renovatebot.com/helm-charts
helm repo add cnpg https://cloudnative-pg.github.io/charts
helm repo update

# Lint each Helm chart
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

cleanup() {
  for chart in "${charts[@]}"; do
    rm -rf "$chart/Chart.lock" "$chart/charts"
  done
}
trap cleanup EXIT

for chart in "${charts[@]}"; do
  echo "==> Linting $chart"
  helm dependency build "$chart" >/dev/null
  args=("$chart")
  values_file="$chart/values-prod.yaml"
  if [ -f "$values_file" ]; then
    args+=(-f "$values_file")
  fi
  if [ "$chart" = "charts/app-of-apps" ]; then
    args+=("${app_of_apps_args[@]}")
  fi
  helm lint "${args[@]}"
done
