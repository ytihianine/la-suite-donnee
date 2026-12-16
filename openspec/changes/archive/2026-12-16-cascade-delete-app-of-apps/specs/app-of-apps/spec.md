## ADDED Requirements

### Requirement: Suppression en cascade depuis l'App of Apps
Supprimer l'Application racine SHALL supprimer toutes les Applications générées, puis toutes les ressources Kubernetes qu'elles ont déployées, données comprises. Cela vaut par l'interface d'ArgoCD, par la CLI `argocd` comme par `kubectl delete`. L'Application racine MUST rester présente, à l'état `Terminating`, jusqu'à ce que les Applications générées et leurs ressources soient supprimées.

#### Scenario: Suppression de la racine avec kubectl
- **WHEN** `db-config`, `db-data`, `superset` et `airflow` sont déployées et que l'on lance `kubectl delete application app-of-apps -n <argocd_namespace>`
- **THEN** les Applications `db-config-prod`, `db-data-prod`, `superset` et `airflow` sont supprimées
- **AND** leurs Deployments, StatefulSets, Services, ConfigMaps et Secrets sont supprimés du namespace des applications

#### Scenario: Données des bases supprimées
- **WHEN** l'Application racine est supprimée alors que les bases CNPG `db-config-prod` et `db-data-prod` sont déployées
- **THEN** les clusters CNPG et leurs PVC sont supprimés

#### Scenario: Fin de la suppression
- **WHEN** l'Application racine est supprimée et que l'Application `airflow` n'a pas encore fini de supprimer ses ressources
- **THEN** l'Application racine existe toujours, à l'état `Terminating`
- **AND** elle disparaît une fois toutes les Applications générées supprimées

### Requirement: Désactiver une application supprime ses ressources
Retirer une entrée du catalogue, la désactiver ou changer son `name`, puis pousser la modification, SHALL supprimer l'Application correspondante et toutes les ressources Kubernetes qu'elle a déployées, données comprises. Chaque Application générée SHALL porter le finalizer de suppression en cascade d'ArgoCD.

#### Scenario: Désactiver Trino
- **WHEN** `trino` passe à `enabled: false` et la modification est poussée
- **THEN** l'Application `trino` est supprimée
- **AND** ses Deployments, Services, ConfigMaps et Secrets sont supprimés

#### Scenario: Désactiver la base de configuration
- **WHEN** `db-config` passe à `enabled: false` et la modification est poussée
- **THEN** l'Application `db-config-prod` est supprimée
- **AND** le cluster CNPG, ses PVC et ses Secrets sont supprimés

#### Scenario: Changer le nom d'une entrée
- **WHEN** l'entrée `airflow` reçoit `name: airflow-v2` et la modification est poussée
- **THEN** l'Application `airflow` et ses ressources sont supprimées
- **AND** une Application `airflow-v2` est créée et déploie de nouvelles ressources

#### Scenario: Le rendu protège contre un catalogue invalide
- **WHEN** une modification poussée active deux entrées qui portent le même nom d'Application
- **THEN** le rendu échoue
- **AND** aucune Application n'est supprimée ni modifiée

### Requirement: Suppression sans cascade
Une suppression non cascadée de l'Application racine SHALL retirer cette Application sans supprimer les Applications générées ni leurs ressources. Les Applications générées SHALL continuer à se synchroniser. Ce mode SHALL être disponible depuis l'interface et la CLI d'ArgoCD, ainsi qu'avec `kubectl`, après le retrait du finalizer de la racine.

#### Scenario: Retour arrière avec la CLI ArgoCD
- **WHEN** on lance `argocd app delete app-of-apps --cascade=false`
- **THEN** l'Application racine est supprimée
- **AND** les Applications générées et leurs ressources restent en place et continuent de se synchroniser

#### Scenario: Retour arrière avec kubectl
- **WHEN** on retire le finalizer de l'Application racine, puis on lance `kubectl delete application app-of-apps -n <argocd_namespace>`
- **THEN** l'Application racine est supprimée
- **AND** les Applications générées et leurs ressources restent en place

### Requirement: Adoption du finalizer par les Applications existantes
Une Application générée existante qui ne porte pas le finalizer de suppression en cascade SHALL le recevoir à la synchronisation suivante de l'App of Apps, sans recréer ses workloads. Un finalizer retiré à la main d'une Application générée SHALL être rétabli par l'App of Apps.

#### Scenario: Mise à niveau d'un déploiement existant
- **WHEN** les Applications `db-config-prod`, `superset` et `airflow` ont été créées sans finalizer, et que le chart `app-of-apps` qui ajoute le finalizer est poussé sur la révision suivie
- **THEN** ces trois Applications portent le finalizer après la synchronisation de l'App of Apps
- **AND** aucun de leurs pods n'est recréé

#### Scenario: Finalizer retiré à la main
- **WHEN** un utilisateur retire le finalizer de l'Application `superset` directement dans le cluster
- **THEN** l'App of Apps le rétablit

## REMOVED Requirements

### Requirement: Désactiver une application conserve ses ressources
**Reason**: Supprimer l'App of Apps doit retirer tout ce qu'elle a déployé. Dans ArgoCD, cela impose un finalizer de suppression en cascade sur les Applications générées. Ce finalizer agit aussi quand la racine supprime l'Application d'une entrée désactivée : les ressources ne peuvent plus être conservées.
**Migration**: Sauvegardez les données d'une application avant de désactiver son entrée, de la retirer ou de changer son `name`. Pour supprimer l'App of Apps en gardant ses ressources, utilisez une suppression sans cascade (exigence « Suppression sans cascade »).
