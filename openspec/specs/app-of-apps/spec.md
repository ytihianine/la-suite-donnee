# app-of-apps Specification

## Purpose

Le chart racine ArgoCD (App of Apps) génère les Applications ArgoCD de la Suite Donnée à partir d'un catalogue versionné dans Git. Ainsi, après l'installation initiale, le cycle de vie des applications est piloté uniquement par Git.

## Requirements

### Requirement: Génération des Applications depuis le catalogue
Le chart `charts/app-of-apps` SHALL générer exactement une Application ArgoCD pour chaque entrée de son catalogue (`apps`) dont `enabled` vaut `true`, et aucune pour les entrées désactivées. Chaque Application générée SHALL avoir pour source le chemin du chart applicatif déclaré dans l'entrée, avec `values-prod.yaml` comme fichier de values par défaut.

#### Scenario: Seules les applications activées sont générées
- **WHEN** le catalogue active `db-config` et `superset`, et désactive `trino`
- **THEN** le rendu du chart contient une Application pour `db-config` et une pour `superset`
- **AND** il ne contient aucune Application pour `trino`

#### Scenario: L'Application référence le chart applicatif par son chemin
- **WHEN** l'entrée `superset` déclare le chemin `charts/superset`
- **THEN** l'Application générée a pour source `charts/superset` dans le dépôt de déploiement, avec le fichier de values `values-prod.yaml`

### Requirement: Nom des Applications générées
Chaque Application générée SHALL porter le `name` de son entrée s'il est défini, et sinon la clé de l'entrée dans le catalogue. ArgoCD SHALL utiliser ce même nom comme nom de release Helm du chart applicatif.

#### Scenario: Nom explicite
- **WHEN** l'entrée `db-config` définit `name: db-config-prod`
- **THEN** l'Application générée s'appelle `db-config-prod`

#### Scenario: Nom par défaut
- **WHEN** l'entrée `airflow` ne définit pas de `name`
- **THEN** l'Application générée s'appelle `airflow`

### Requirement: Noms d'Application uniques
Le rendu du chart MUST échouer, avec un message qui nomme le doublon, lorsque deux entrées activées produisent le même nom d'Application.

#### Scenario: Base CNPG et base legacy activées en même temps
- **WHEN** `db-config` et `legacy-db-config`, toutes deux nommées `db-config-prod`, sont activées
- **THEN** le rendu échoue avec un message qui nomme `db-config-prod`
- **AND** aucune Application n'est créée ni modifiée

### Requirement: Nom du chart racine
Le chart `charts/app-of-apps` SHALL s'appeler `la-suite-donnees`. Son nom MUST être un nom de chart Helm valide : lettres minuscules sans accent, chiffres et tirets. Il MUST être identique au `release_name` de l'étape `app_of_apps` de l'`install.yaml` livré, pour que le chart et l'Application racine portent le même nom.

#### Scenario: Nom livré
- **WHEN** on lit le `name` de `charts/app-of-apps/Chart.yaml`
- **THEN** il vaut `la-suite-donnees`

#### Scenario: Écart avec le nom de l'Application racine
- **WHEN** le `name` du chart racine diffère du `release_name` de l'étape `app-of-apps` d'`install.yaml`
- **THEN** la suite de tests du projet échoue en nommant les deux valeurs

#### Scenario: Nom accentué
- **WHEN** le `name` du chart racine contient un caractère accentué, par exemple `la-suite-données`
- **THEN** la suite de tests du projet échoue

### Requirement: Identité de déploiement
Les Applications générées SHALL tirer des values du chart racine leur dépôt (`repoURL`), leur révision par défaut (`targetRevision`) et leur namespace de destination (`destination.namespace`). Le rendu MUST échouer si `repoURL` ou `destination.namespace` est vide.

#### Scenario: Valeurs injectées
- **WHEN** le chart est rendu avec `repoURL=https://git.example/suite.git`, `targetRevision=main` et `destination.namespace=user-demo`
- **THEN** chaque Application générée lit ce dépôt à la révision `main` et déploie dans `user-demo`

#### Scenario: Dépôt manquant
- **WHEN** le chart est rendu sans `repoURL`
- **THEN** le rendu échoue avec un message indiquant que `repoURL` est obligatoire

### Requirement: Révision propre à une application
Une entrée du catalogue SHALL pouvoir définir sa propre `targetRevision`. Cette révision remplace la révision par défaut pour cette Application uniquement.

#### Scenario: Tester une branche pour une seule application
- **WHEN** l'entrée `superset` définit `targetRevision: feat-x` et la révision par défaut est `main`
- **THEN** l'Application `superset` lit `feat-x`
- **AND** les autres Applications lisent `main`

### Requirement: Fichiers injectés comme paramètres
Une entrée du catalogue SHALL pouvoir déclarer des `fileParameters`, chacun composé d'un nom de value Helm et d'un chemin relatif au chart applicatif. Ces paramètres SHALL être transmis tels quels à l'Application générée.

#### Scenario: Surcharge de configuration de Superset
- **WHEN** l'entrée `superset` déclare le paramètre `superset.configOverrides.config_override` avec le chemin `superset_config_override.py`
- **THEN** l'Application `superset` injecte le contenu de `charts/superset/superset_config_override.py` dans cette value

### Requirement: Ordre de déploiement par vagues
Chaque Application générée SHALL porter la vague de synchronisation ArgoCD définie par le champ `syncWave` de son entrée, `0` par défaut. Lors d'une synchronisation de l'App of Apps, une vague MUST commencer seulement quand toutes les Applications des vagues précédentes sont `Healthy`.

#### Scenario: Les bases de données passent avant les applications
- **WHEN** `db-config` est en vague `0`, `superset` en vague `1`, et l'App of Apps se synchronise pour la première fois
- **THEN** l'Application `superset` est créée seulement après que l'Application `db-config-prod` est `Healthy`

### Requirement: Synchronisation automatique avec nouvelles tentatives
Les Applications générées SHALL se synchroniser automatiquement, avec suppression des ressources retirées (prune) et correction des écarts (self-heal). Une synchronisation en échec MUST être retentée plusieurs fois, avec un délai croissant entre deux tentatives.

#### Scenario: La base n'est pas encore prête
- **WHEN** le job de migration d'Airflow échoue parce que la base de configuration n'accepte pas encore de connexions
- **THEN** ArgoCD relance la synchronisation de l'Application `airflow` après un délai, sans nouveau commit ni action manuelle

### Requirement: Pilotage par Git après l'amorçage
Une fois l'App of Apps amorcée, toute modification du catalogue poussée sur la révision que suit l'App of Apps SHALL être appliquée par ArgoCD sans relancer l'installateur. Une modification faite directement dans le cluster sur une Application générée SHALL être annulée au profit de la définition du catalogue.

#### Scenario: Activer une application
- **WHEN** `trino` passe à `enabled: true` dans le catalogue et la modification est poussée
- **THEN** ArgoCD crée l'Application `trino` sans que l'installateur soit relancé

#### Scenario: Modification manuelle d'une Application générée
- **WHEN** un utilisateur modifie la révision de l'Application `superset` directement dans le cluster
- **THEN** l'App of Apps rétablit la révision définie dans le catalogue

### Requirement: Suppression en cascade depuis l'App of Apps
Supprimer l'Application racine SHALL supprimer toutes les Applications générées, puis toutes les ressources Kubernetes qu'elles ont déployées, données comprises. Cela vaut par l'interface d'ArgoCD, par la CLI `argocd` comme par `kubectl delete`. L'Application racine MUST rester présente, à l'état `Terminating`, jusqu'à ce que les Applications générées et leurs ressources soient supprimées.

#### Scenario: Suppression de la racine avec kubectl
- **WHEN** `db-config`, `db-data`, `superset` et `airflow` sont déployées et que l'on lance `kubectl delete application la-suite-donnees -n <argocd_namespace>`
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
- **WHEN** on lance `argocd app delete la-suite-donnees --cascade=false`
- **THEN** l'Application racine est supprimée
- **AND** les Applications générées et leurs ressources restent en place et continuent de se synchroniser

#### Scenario: Retour arrière avec kubectl
- **WHEN** on retire le finalizer de l'Application racine, puis on lance `kubectl delete application la-suite-donnees -n <argocd_namespace>`
- **THEN** l'Application racine est supprimée
- **AND** les Applications générées et leurs ressources restent en place

### Requirement: Reprise des Applications existantes
Les noms d'Application du catalogue livré SHALL être identiques à ceux des Applications créées par les anciens `manifest.yaml`. Ainsi, l'App of Apps reprend ces Applications sans recréer leurs workloads.

#### Scenario: Migration d'un déploiement existant
- **WHEN** les Applications `db-config-prod`, `db-data-prod`, `superset` et `airflow`, créées par l'ancien installateur, existent déjà, et que l'App of Apps est amorcée avec ces applications activées
- **THEN** l'App of Apps prend en charge ces quatre Applications
- **AND** aucun pod de ces applications n'est recréé du fait de la migration

### Requirement: Adoption du finalizer par les Applications existantes
Une Application générée existante qui ne porte pas le finalizer de suppression en cascade SHALL le recevoir à la synchronisation suivante de l'App of Apps, sans recréer ses workloads. Un finalizer retiré à la main d'une Application générée SHALL être rétabli par l'App of Apps.

#### Scenario: Mise à niveau d'un déploiement existant
- **WHEN** les Applications `db-config-prod`, `superset` et `airflow` ont été créées sans finalizer, et que le chart `app-of-apps` qui ajoute le finalizer est poussé sur la révision suivie
- **THEN** ces trois Applications portent le finalizer après la synchronisation de l'App of Apps
- **AND** aucun de leurs pods n'est recréé

#### Scenario: Finalizer retiré à la main
- **WHEN** un utilisateur retire le finalizer de l'Application `superset` directement dans le cluster
- **THEN** l'App of Apps le rétablit
