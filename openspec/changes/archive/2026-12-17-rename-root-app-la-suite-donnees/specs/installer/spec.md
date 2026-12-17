## ADDED Requirements

### Requirement: Nom de l'Application racine
L'Application racine SHALL porter le `release_name` de l'étape `app_of_apps`. Dans l'`install.yaml` livré, ce nom vaut `la-suite-donnees`. Pour un dépôt privé, les identifiants d'accès d'ArgoCD SHALL être enregistrés dans un Secret nommé `<release_name>-repo`.

#### Scenario: Installation avec l'install.yaml livré
- **WHEN** l'étape `app-of-apps` s'exécute en mode `argocd` avec le `release_name` livré, dans un `argocd_namespace` sans Application racine
- **THEN** l'Application racine `la-suite-donnees` existe dans `argocd_namespace`
- **AND** aucune Application `app-of-apps` n'est créée

#### Scenario: Identifiants d'un dépôt privé
- **WHEN** l'étape `app-of-apps` s'exécute avec le `release_name` livré et `argocd_repo_private: true`
- **THEN** les identifiants du dépôt sont enregistrés dans le Secret `la-suite-donnees-repo` de `argocd_namespace`

### Requirement: Une seule Application racine par App of Apps
Avant de modifier le cluster, l'étape `app_of_apps` MUST vérifier si une Application de `argocd_namespace` déploie déjà le chart référencé par l'étape sous un autre nom que son `release_name`. Dans ce cas, l'installateur MUST s'arrêter avec un code de sortie non nul, sans rien modifier. Son message SHALL nommer cette Application et renvoyer à la procédure de migration.

#### Scenario: Ancienne racine encore présente
- **WHEN** l'Application `app-of-apps`, créée par une version précédente de l'installateur, déploie `charts/app-of-apps` dans `argocd_namespace`, et que l'étape `app-of-apps` s'exécute avec `release_name: la-suite-donnees`
- **THEN** l'installateur s'arrête avec un code de sortie non nul
- **AND** son message nomme l'Application `app-of-apps` et renvoie à la procédure de migration du README
- **AND** aucune Application `la-suite-donnees` n'est créée
- **AND** ni l'Application `app-of-apps`, ni les Applications qu'elle a générées, ni les identifiants du dépôt ne sont modifiés

#### Scenario: Ancienne racine supprimée sans cascade
- **WHEN** l'Application `app-of-apps` a été supprimée sans cascade, que les Applications qu'elle avait générées existent encore, et que l'étape `app-of-apps` est relancée avec `release_name: la-suite-donnees`
- **THEN** l'Application racine `la-suite-donnees` est créée et prend en charge les Applications générées existantes
- **AND** aucun pod des applications n'est recréé du fait du changement de racine

#### Scenario: Relance avec la même racine
- **WHEN** l'Application racine `la-suite-donnees` existe déjà et que l'étape `app-of-apps` est relancée avec le même `release_name`
- **THEN** l'étape met à jour l'Application racine existante, sans s'arrêter

#### Scenario: Application générée qui ne déploie pas le chart racine
- **WHEN** `argocd_namespace` contient les Applications générées `superset` et `airflow`, qui déploient `charts/superset` et `charts/airflow`
- **THEN** l'étape `app-of-apps` ne les considère pas comme des Applications racines et s'exécute normalement
