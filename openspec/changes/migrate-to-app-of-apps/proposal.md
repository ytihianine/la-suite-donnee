# Proposal : migrer le déploiement ArgoCD vers une App of Apps

## Why

En mode `argocd`, l'installateur applique aujourd'hui une Application ArgoCD par chart, à partir de dix `manifest.yaml` maintenus à la main. Le namespace, le dépôt et la révision y sont répétés à chaque fois. Après la première installation, ArgoCD synchronise bien le contenu des charts depuis Git. En revanche, la liste des applications, leur révision et leur destination restent pilotées par l'installateur : pour activer une application ou changer de branche, il faut modifier un fichier puis relancer l'installateur. Le passage de relais vers GitOps n'est donc que partiel. Une App of Apps permet de le terminer : l'installateur ne sert plus qu'à amorcer, et tout le reste passe par un `git push`.

## What Changes

- **Nouveau chart `charts/app-of-apps`.** Il est déployé comme une Application racine qui génère une Application ArgoCD pour chaque application activée dans son catalogue (`values-prod.yaml`). Activer ou désactiver une application, ou la faire pointer vers une autre révision, se fait par un simple `git push`.
- **Charts applicatifs inchangés.** `charts/superset`, `charts/airflow`, etc. restent des charts parapluie indépendants, que l'on peut déployer avec Helm seul pour les tester. L'App of Apps les référence par leur chemin, sans les intégrer.
- **BREAKING** : suppression des dix fichiers `charts/**/manifest.yaml`. Le catalogue de l'App of Apps devient la seule définition des Applications ArgoCD. Les noms d'Application actuels sont conservés, ce qui permet à l'App of Apps de reprendre les Applications existantes sans redéployer les workloads.
- **BREAKING** : en mode `argocd`, l'installateur ne déploie plus les charts un par un. Il amorce l'App of Apps (une seule Application racine) et ignore les étapes de chart. En mode `helm`, il continue de déployer chaque chart et ignore l'étape App of Apps.
- **BREAKING** : `ansible/vars/install.yaml` gagne les champs `argocd_repo_url` et `argocd_target_revision` (le dépôt et la révision lus par ArgoCD) ainsi qu'une étape `app-of-apps`. Les clés `manifest` disparaissent des étapes.
- **Ordre de déploiement par vagues de synchronisation.** L'ordre est porté par des sync waves : les bases de données d'abord, puis Superset, Airflow et Polaris, puis Trino. ArgoCD est configuré pour évaluer la santé des Applications, afin que chaque vague attende que la précédente soit en bonne santé. Des tentatives automatiques (`retry`) servent de filet de sécurité.
- **Protection des bases de données.** Désactiver une application supprime son Application ArgoCD, jamais les ressources qu'elle a déployées.
- **Namespace d'ArgoCD.** L'étape d'installation d'ArgoCD utilise `argocd_namespace`. Aujourd'hui, le rôle installe ArgoCD dans `ytihianine`, alors que les Applications sont créées dans `user-ytihianine`.
- **Outillage.**
  - Le nouveau chart est rendu et linté en CI.
  - Ses templates, qui contiennent des expressions Go, sont exclus de `check-yaml` et de `yamllint`.
  - La clé `ignores` de `.yamllint.yaml` est corrigée en `ignore` : yamllint ne reconnaît pas `ignores` et l'ignore sans erreur.
- **Documentation.** Le README et AGENTS.md sont mis à jour, avec une procédure de migration d'un déploiement existant et une section « Tester un chart sans ArgoCD ».

Hors périmètre :

- **Secrets** : ils restent dans les templates des charts. En mode `argocd`, il faut toujours les pousser dans Git.
- **ArgoCD qui se gère lui-même** : ses values ne sont pas déplacées dans un chart `charts/argocd`.
- **Enregistrement du dépôt** : la CLI ArgoCD et la commande `argocd repo add` ne sont pas remplacées par un Secret déclaratif.
- **ApplicationSet** : il est désactivé dans l'installation ArgoCD actuelle.

## Capabilities

### New Capabilities

- `app-of-apps` : le chart racine ArgoCD qui génère les Applications à partir d'un catalogue versionné. Il couvre l'injection de l'identité de déploiement, l'ordre par vagues, la synchronisation automatique et les garde-fous contre la suppression.
- `app-charts` : les charts applicatifs autonomes, déployables avec Helm sans ArgoCD, et leur alignement avec le catalogue de l'App of Apps (mêmes chemins, mêmes noms de release, mêmes fichiers injectés).
- `installer` : le comportement de l'installateur (`install.py` et `install.yaml`) selon la méthode de déploiement. Il couvre les types d'étapes, l'amorçage de l'App of Apps, l'attente, la validation de la configuration et le récapitulatif.
- `argocd-installation` : le déploiement d'ArgoCD dans le namespace par l'installateur, y compris le namespace cible et l'évaluation de la santé des Applications.

### Modified Capabilities

_Aucune : le projet n'a pas encore de spec._

## Impact

- **Nouveau** : `charts/app-of-apps/` (`Chart.yaml`, `values.yaml`, `values-prod.yaml`, `templates/`).
- **Supprimés** : les dix fichiers `charts/**/manifest.yaml`.
- **Modifiés** :
  - `install.py`, `ansible/vars/install.yaml`, `ansible/playbooks/deploy-argocd.yaml` ;
  - `ansible/roles/apps/argocd/` (variables et template de values) ;
  - `tests/test_install.py` et de nouveaux tests ;
  - `scripts/helm-lint.sh`, `scripts/helm-template.sh`, `.pre-commit-config.yaml`, `.yamllint.yaml` ;
  - `readme.md`, `AGENTS.md`.
- **Inchangés** : le contenu des charts applicatifs (`Chart.yaml`, `values-prod.yaml`, `templates/`), `deploy-helm.yaml` et `deploy-manifest.yaml`.
- **Cluster** :
  - ArgoCD est mis à jour par l'étape `argocd` (`helm upgrade`), qui ajoute l'évaluation de la santé des Applications.
  - L'App of Apps reprend les Applications existantes (`db-config-prod`, `db-data-prod`, `superset`, `airflow`, etc.) sans redéployer les workloads.
- **Forks** : les personnalisations faites dans les `manifest.yaml` (namespace, dépôt, révision) migrent vers `install.yaml` et vers le catalogue de l'App of Apps.
