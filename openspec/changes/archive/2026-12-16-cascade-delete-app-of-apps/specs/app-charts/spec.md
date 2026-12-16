## ADDED Requirements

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
