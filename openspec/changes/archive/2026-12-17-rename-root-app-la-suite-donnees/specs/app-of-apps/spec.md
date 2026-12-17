## ADDED Requirements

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

## MODIFIED Requirements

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
