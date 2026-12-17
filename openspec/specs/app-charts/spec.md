# app-charts Specification

## Purpose

Chaque application de la Suite Donnée reste un chart parapluie autonome. On peut le déployer avec Helm seul, par exemple pour un test, ou via ArgoCD, et le résultat est le même dans les deux cas.

## Requirements

### Requirement: Chart applicatif autonome
Chaque chart applicatif SHALL pouvoir être déployé avec Helm seul, à partir de son répertoire et de son `values-prod.yaml`. Ce déploiement MUST fonctionner sans ArgoCD, sans ses CRD et sans le chart `app-of-apps`.

#### Scenario: Déploiement manuel de Superset pour un test
- **WHEN** un utilisateur construit les dépendances de `charts/superset`, puis l'installe avec Helm dans un namespace sans ArgoCD, avec `values-prod.yaml` et le fichier `superset_config_override.py`
- **THEN** l'installation réussit
- **AND** elle ne crée aucune ressource du groupe `argoproj.io`

### Requirement: Aucune définition ArgoCD dans les charts applicatifs
Les répertoires des charts applicatifs MUST NOT contenir de définition d'Application ArgoCD. Le catalogue de l'App of Apps SHALL être la seule source des Applications ArgoCD de la Suite Donnée.

#### Scenario: Recherche des définitions d'Application
- **WHEN** on recherche les objets `kind: Application` versionnés sous `charts/`
- **THEN** seuls les templates de `charts/app-of-apps` en produisent

### Requirement: Même chart, même résultat dans les deux modes
Pour chaque chart applicatif, l'entrée du catalogue de l'App of Apps et l'étape de chart d'`install.yaml` SHALL référencer le même chemin de chart, le même nom (nom d'Application et nom de release Helm) et les mêmes fichiers injectés. Les ressources produites portent ainsi les mêmes noms dans les deux modes.

#### Scenario: Superset déployé par ArgoCD ou par Helm
- **WHEN** Superset est déployé une fois par l'App of Apps et une fois par l'installateur en mode `helm`
- **THEN** le nom de release est `superset` dans les deux cas
- **AND** le fichier `superset_config_override.py` est injecté dans `superset.configOverrides.config_override` dans les deux cas

#### Scenario: Écart de nom détecté par les tests
- **WHEN** le `release_name` d'une étape de chart d'`install.yaml` diffère du nom de l'Application correspondante dans le catalogue
- **THEN** la suite de tests du projet échoue en nommant l'application concernée

#### Scenario: Chart présent d'un seul côté
- **WHEN** un chart applicatif est référencé par une étape d'`install.yaml` mais absent du catalogue, ou l'inverse
- **THEN** la suite de tests du projet échoue en nommant le chart concerné

### Requirement: Vérification continue des charts
La CI SHALL linter et rendre chaque chart applicatif indépendamment, avec son `values-prod.yaml`. Elle SHALL aussi linter et rendre le chart `app-of-apps` avec le catalogue livré.

#### Scenario: Chart applicatif invalide
- **WHEN** une modification rend `charts/airflow` invalide pour Helm
- **THEN** les workflows Helm Lint et Helm Render échouent sur ce chart

#### Scenario: Catalogue invalide
- **WHEN** le catalogue livré active deux entrées qui portent le même nom d'Application
- **THEN** le workflow Helm Render échoue

### Requirement: Volumes supprimés avec l'application
Supprimer une application déployée par un chart applicatif, que ce soit par ArgoCD ou par `helm uninstall`, SHALL supprimer les volumes persistants (PVC) créés pour ses StatefulSets et ses clusters de base de données. Chaque StatefulSet rendu par un chart applicatif avec son `values-prod.yaml` et qui demande des volumes MUST déclarer que ses PVC sont supprimés avec lui.

#### Scenario: Base legacy supprimée par ArgoCD
- **WHEN** l'entrée `legacy-db-data` est activée puis désactivée dans le catalogue, et la modification est poussée
- **THEN** le StatefulSet de la base et son PVC sont supprimés

#### Scenario: Base legacy supprimée par Helm
- **WHEN** `charts/postgres/legacy/config` est installé avec Helm, puis désinstallé avec `helm uninstall db-config-prod`
- **THEN** le PVC de la base est supprimé

#### Scenario: Base CNPG supprimée
- **WHEN** l'Application `db-config-prod` d'une base CNPG est supprimée
- **THEN** les PVC du cluster CNPG sont supprimés

#### Scenario: StatefulSet qui conserverait ses volumes
- **WHEN** une modification d'un chart applicatif rend un StatefulSet qui demande des volumes sans déclarer leur suppression avec lui
- **THEN** le workflow Helm Render échoue en nommant le chart et le StatefulSet
