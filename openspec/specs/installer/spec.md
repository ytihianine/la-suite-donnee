# installer Specification

## Purpose

L'installateur (`install.py` et `ansible/vars/install.yaml`) déploie la Suite Donnée selon la méthode choisie. En mode `argocd`, il amorce le pilotage GitOps par l'App of Apps. En mode `helm`, il déploie directement les charts applicatifs.

## Requirements

### Requirement: Types d'étape
Chaque étape d'`install.yaml` MUST être d'un seul type : `playbook` (playbook dédié), `chart` (chart applicatif) ou `app_of_apps` (Application racine). Avant toute exécution, l'installateur MUST refuser une configuration dont une étape n'a aucun type ou en a plusieurs.

#### Scenario: Étape avec plusieurs types
- **WHEN** une étape déclare à la fois `chart` et `app_of_apps`
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message qui nomme l'étape

#### Scenario: Étape sans type
- **WHEN** une étape ne déclare ni `playbook`, ni `chart`, ni `app_of_apps`
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message qui nomme l'étape

### Requirement: Étapes exécutées selon la méthode de déploiement
L'installateur SHALL exécuter les étapes activées dans l'ordre d'`install.yaml`, selon leur type :
- une étape `playbook` s'exécute dans les deux modes ;
- une étape `chart` s'exécute uniquement en mode `helm` ;
- une étape `app_of_apps` s'exécute uniquement en mode `argocd`.

Les étapes non applicables au mode courant SHALL être ignorées et signalées comme telles.

#### Scenario: Mode argocd
- **WHEN** `deployment_method` vaut `argocd` et que les étapes `argocd-cli`, `app-of-apps` et `superset` (de type `chart`) sont activées
- **THEN** l'installateur exécute `argocd-cli`, puis `app-of-apps`
- **AND** il signale `superset` comme gérée par l'App of Apps, sans la déployer

#### Scenario: Mode helm
- **WHEN** `deployment_method` vaut `helm` et que les étapes `app-of-apps` et `superset` sont activées
- **THEN** l'installateur déploie `superset` avec Helm
- **AND** il signale `app-of-apps` comme réservée au mode `argocd`, sans l'exécuter

### Requirement: Amorçage de l'App of Apps
En mode `argocd`, l'étape `app_of_apps` SHALL créer ou mettre à jour une seule Application racine dans `argocd_namespace`. Cette Application lit le chart référencé par l'étape dans le dépôt `argocd_repo_url`, à la révision `argocd_target_revision`. Elle transmet à ce chart, comme identité de déploiement, ce dépôt, cette révision et `app_namespace`.

#### Scenario: Première installation
- **WHEN** l'étape `app-of-apps` s'exécute avec `argocd_repo_url=https://git.example/suite.git`, `argocd_target_revision=main`, `app_namespace=user-demo` et `argocd_namespace=user-demo`
- **THEN** une Application racine qui porte le `release_name` de l'étape existe dans `user-demo`
- **AND** les Applications qu'elle génère lisent `https://git.example/suite.git` à la révision `main` et déploient dans `user-demo`

#### Scenario: Relance de l'installateur
- **WHEN** l'installateur est relancé après une modification de `argocd_target_revision`
- **THEN** l'Application racine existante est mise à jour avec la nouvelle révision, sans être recréée ni dupliquée

### Requirement: Configuration ArgoCD obligatoire
En mode `argocd`, lorsque l'étape `app_of_apps` est activée, l'installateur MUST refuser de démarrer si `argocd_repo_url` ou `argocd_target_revision` est absent ou vide.

#### Scenario: Dépôt non renseigné
- **WHEN** `deployment_method` vaut `argocd`, que l'étape `app-of-apps` est activée et que `argocd_repo_url` est vide
- **THEN** l'installateur s'arrête avant toute exécution, avec un message qui indique le champ à renseigner

#### Scenario: Mode helm sans configuration ArgoCD
- **WHEN** `deployment_method` vaut `helm` et que `argocd_repo_url` est absent
- **THEN** l'installateur démarre normalement

### Requirement: Attente de l'App of Apps
Lorsque l'étape `app_of_apps` demande une attente (`wait`), l'installateur SHALL attendre que l'Application racine soit `Synced` et `Healthy`, dans la limite d'un délai configurable sur l'étape. Si ce délai est dépassé, l'installateur MUST s'arrêter avec un code de sortie non nul.

#### Scenario: Suite déployée à temps
- **WHEN** toutes les Applications générées deviennent `Healthy` avant la fin du délai
- **THEN** l'étape réussit et l'installateur passe à l'étape suivante

#### Scenario: Délai dépassé
- **WHEN** une Application générée reste `Degraded` jusqu'à la fin du délai
- **THEN** l'installateur s'arrête avec un code de sortie non nul
- **AND** il n'exécute pas les étapes suivantes

### Requirement: Récapitulatif avant confirmation
Avant de demander confirmation, l'installateur SHALL afficher la méthode de déploiement et l'état de chaque étape : activée, désactivée ou non applicable dans ce mode. En mode `argocd`, si l'étape `app_of_apps` est activée, il SHALL aussi lister les applications activées dans le catalogue de l'App of Apps.

#### Scenario: Récapitulatif en mode argocd
- **WHEN** l'installateur démarre en mode `argocd` avec un catalogue qui active `db-config`, `db-data`, `superset` et `airflow`
- **THEN** le récapitulatif liste ces quatre applications comme déployées par l'App of Apps
- **AND** il présente les étapes de chart comme gérées par l'App of Apps
