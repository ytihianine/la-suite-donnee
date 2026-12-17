# argocd-installation Specification

## Purpose

L'installateur déploie et configure ArgoCD dans le namespace de l'utilisateur, pour qu'ArgoCD puisse piloter la Suite Donnée via l'App of Apps.

## Requirements

### Requirement: Namespace d'installation d'ArgoCD
Lancée par l'installateur, l'étape d'installation d'ArgoCD SHALL déployer ArgoCD dans `argocd_namespace`. Lancée seule, sans `install.yaml` (par exemple via `make deploy-argocd`), elle SHALL utiliser le namespace défini dans les variables du rôle ArgoCD.

#### Scenario: Lancement par l'installateur
- **WHEN** l'étape `argocd` s'exécute avec `argocd_namespace=user-demo`
- **THEN** la release Helm d'ArgoCD est installée ou mise à jour dans `user-demo`

#### Scenario: Lancement par make
- **WHEN** `make deploy-argocd` est lancé
- **THEN** ArgoCD est déployé dans le namespace défini dans les variables du rôle ArgoCD

### Requirement: Évaluation de la santé des Applications
L'ArgoCD déployé par l'installateur SHALL évaluer la santé d'une ressource `argoproj.io/Application` à partir du statut de santé de cette Application. Une Application parente reflète ainsi la santé des Applications qu'elle gère.

#### Scenario: Application enfant en cours de déploiement
- **WHEN** une Application générée par l'App of Apps est `Progressing`
- **THEN** l'App of Apps voit cette ressource comme `Progressing`
- **AND** la vague suivante ne démarre pas

#### Scenario: Toutes les Applications enfants sont saines
- **WHEN** toutes les Applications générées sont `Healthy`
- **THEN** l'App of Apps est `Healthy`

### Requirement: Mise à jour d'une installation existante
Relancer l'étape d'installation d'ArgoCD alors qu'ArgoCD est déjà présent dans le namespace cible SHALL mettre à jour la release existante, sans réinstaller ArgoCD ni supprimer les Applications existantes.

#### Scenario: Ajout de l'évaluation de santé sur une installation existante
- **WHEN** l'étape `argocd` est relancée sur un ArgoCD installé avant ce changement
- **THEN** la release est mise à jour et ArgoCD évalue désormais la santé des Applications
- **AND** les Applications existantes restent en place
