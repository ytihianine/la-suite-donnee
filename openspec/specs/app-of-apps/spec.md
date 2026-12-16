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

### Requirement: Désactiver une application conserve ses ressources
Retirer ou désactiver une entrée du catalogue SHALL supprimer l'Application correspondante sans supprimer les ressources Kubernetes qu'elle a déployées. Ni les Applications générées ni l'App of Apps MUST NOT porter de finalizer de suppression en cascade.

#### Scenario: Désactiver la base de configuration
- **WHEN** `db-config` passe à `enabled: false` et la modification est poussée
- **THEN** l'Application `db-config-prod` est supprimée
- **AND** le cluster CNPG, ses PVC et ses Secrets restent en place

#### Scenario: Supprimer l'App of Apps
- **WHEN** l'Application racine est supprimée
- **THEN** les Applications générées et les ressources qu'elles ont déployées restent en place

### Requirement: Reprise des Applications existantes
Les noms d'Application du catalogue livré SHALL être identiques à ceux des Applications créées par les anciens `manifest.yaml`. Ainsi, l'App of Apps reprend ces Applications sans recréer leurs workloads.

#### Scenario: Migration d'un déploiement existant
- **WHEN** les Applications `db-config-prod`, `db-data-prod`, `superset` et `airflow`, créées par l'ancien installateur, existent déjà, et que l'App of Apps est amorcée avec ces applications activées
- **THEN** l'App of Apps prend en charge ces quatre Applications
- **AND** aucun pod de ces applications n'est recréé du fait de la migration
