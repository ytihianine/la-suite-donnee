## MODIFIED Requirements

### Requirement: Amorçage de l'App of Apps
En mode `argocd`, l'étape `app_of_apps` SHALL créer ou mettre à jour une seule Application racine dans `argocd_namespace`. Cette Application lit le chart référencé par l'étape dans le dépôt `argocd_repo_url`, à la révision `argocd_target_revision`. Elle transmet à ce chart, comme identité de déploiement, ce dépôt, cette révision et `app_namespace`. L'Application racine SHALL porter le finalizer de suppression en cascade d'ArgoCD, y compris lorsqu'elle existait déjà sans lui.

#### Scenario: Première installation
- **WHEN** l'étape `app-of-apps` s'exécute avec `argocd_repo_url=https://git.example/suite.git`, `argocd_target_revision=main`, `app_namespace=user-demo` et `argocd_namespace=user-demo`
- **THEN** une Application racine qui porte le `release_name` de l'étape existe dans `user-demo`
- **AND** elle porte le finalizer de suppression en cascade
- **AND** les Applications qu'elle génère lisent `https://git.example/suite.git` à la révision `main` et déploient dans `user-demo`

#### Scenario: Relance de l'installateur
- **WHEN** l'installateur est relancé après une modification de `argocd_target_revision`
- **THEN** l'Application racine existante est mise à jour avec la nouvelle révision, sans être recréée ni dupliquée

#### Scenario: Racine créée avant la suppression en cascade
- **WHEN** l'Application racine a été créée sans finalizer par une version précédente de l'installateur, et que l'étape `app-of-apps` est relancée
- **THEN** l'Application racine porte le finalizer de suppression en cascade
- **AND** elle n'est pas recréée, et aucun pod des applications n'est recréé du fait de la relance
