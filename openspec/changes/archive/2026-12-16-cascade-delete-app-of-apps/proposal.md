# Proposal : supprimer en cascade les ressources de l'App of Apps

## Why

Aujourd'hui, supprimer l'App of Apps dans ArgoCD ne supprime ni les ressources déployées ni, avec `kubectl delete`, les Applications générées : aucune Application ne porte de finalizer de suppression en cascade (décision D5 de `migrate-to-app-of-apps`). Pour retirer une Suite Donnée d'un namespace, il faut donc supprimer chaque Application, puis chaque ressource, à la main. On veut au contraire que la suppression de l'App of Apps retire tout ce qu'elle a déployé, données comprises. Ainsi, le cluster suit Git aussi lors d'une désinstallation.

## What Changes

- **Finalizer de suppression en cascade sur toutes les Applications.** L'Application racine, créée par l'installateur, et chaque Application générée par le chart `app-of-apps` portent le finalizer de suppression en cascade d'ArgoCD. Supprimer la racine, par l'interface d'ArgoCD, par la CLI `argocd` ou par `kubectl`, supprime les Applications générées, puis toutes les ressources qu'elles ont déployées.
- **BREAKING : désactiver une entrée du catalogue supprime ses ressources.** Passer `enabled` à `false`, retirer une entrée ou changer son `name`, puis pousser la modification, supprime l'Application et toutes ses ressources, données comprises (bases CNPG, PVC, Secrets). Avant ce changement, les ressources restaient en place. La protection contre une erreur dans le catalogue disparaît : la documentation demande de sauvegarder les données avant de modifier une entrée de base de données.
- **Volumes des bases legacy supprimés.** Les charts Postgres legacy (Bitnami) suppriment le PVC de leur StatefulSet quand celui-ci est supprimé. Par défaut, Kubernetes le conserve. Ce réglage s'applique aussi en mode `helm` : `helm uninstall` d'une base legacy supprime désormais son PVC. Les PVC des clusters CNPG sont déjà supprimés avec leur cluster.
- **Suppression sans cascade toujours possible.** Une suppression non cascadée (option « Non-cascading » de l'interface, `argocd app delete --cascade=false`, ou retrait du finalizer avant `kubectl delete`) retire l'Application sans toucher à ses ressources. C'est la procédure de retour arrière documentée.
- **Mise à niveau d'un déploiement existant.** Les Applications générées reçoivent le finalizer à la prochaine synchronisation de la racine, sans recréer de pods. Pour que la racine le reçoive aussi, il faut relancer l'étape `app-of-apps` de l'installateur.
- **Documentation** : README (désactivation, suppression complète, suppression sans cascade, retour arrière de la migration, mise à niveau), commentaires du catalogue et du template, AGENTS.md. La procédure de suppression complète indique aussi comment retirer le Secret `app-of-apps-repo` d'un dépôt privé, qui reste en dehors de la cascade.

Hors périmètre :

- **Mode `helm`** : aucune commande de désinstallation n'est ajoutée à l'installateur ; seul le réglage des PVC legacy le concerne.
- **Namespaces** : ils existent avant l'installation et ne sont pas supprimés.
- **Secret `app-of-apps-repo`** : les identifiants d'un dépôt privé ne sont pas gérés par ArgoCD et ne sont pas supprimés avec la racine. Les rattacher à la racine les supprimerait aussi lors d'une suppression sans cascade : les Applications générées ne pourraient alors plus lire le dépôt. La documentation donne la commande pour les supprimer.
- **ArgoCD** : la release Helm d'ArgoCD et sa CLI ne sont pas désinstallées avec l'App of Apps.
- **Opérateur CloudNativePG** : son entrée reste désactivée et réservée à un administrateur du cluster ; aucune exception de cascade n'est ajoutée pour elle.
- **Sauvegarde automatique** des bases avant suppression.

## Capabilities

### New Capabilities

_Aucune._

### Modified Capabilities

- `app-of-apps` :
  - l'exigence « Désactiver une application conserve ses ressources » est retirée ;
  - nouvelles exigences : suppression en cascade depuis la racine, suppression des ressources d'une entrée désactivée, suppression sans cascade, adoption du finalizer par les Applications existantes.
- `installer` : l'exigence « Amorçage de l'App of Apps » crée la racine avec le finalizer de suppression en cascade, et l'ajoute à une racine existante.
- `app-charts` :
  - nouvelle exigence : supprimer une application supprime ses volumes persistants, en mode `argocd` comme en mode `helm`.

## Impact

- **Modifiés** :
  - `charts/app-of-apps/templates/applications.yaml` : finalizer sur chaque Application générée ;
  - `charts/app-of-apps/values-prod.yaml` : commentaires du catalogue (effet de `enabled: false` et d'un changement de `name`) ;
  - `ansible/playbooks/deploy-argocd.yaml` : finalizer sur la racine ;
  - `charts/postgres/legacy/config/values-prod.yaml` et `charts/postgres/legacy/data/values-prod.yaml` : politique de rétention des PVC ;
  - `tests/test_app_of_apps.py`, `tests/test_install.py` : les tests qui vérifient l'absence de finalizer vérifient désormais sa présence ;
  - `readme.md`, `AGENTS.md`.
- **Inchangés** : `install.py`, `ansible/vars/install.yaml`, les charts applicatifs hors Postgres legacy, le rôle `argocd`.
- **Cluster** : la suppression de la racine prend du temps. La racine reste `Terminating` jusqu'à la suppression de toutes les ressources, et ArgoCD doit tourner pendant toute l'opération. Sinon, les Applications restent bloquées en `Terminating`.
- **Données** : toute suppression d'Application, volontaire ou due à une erreur dans le catalogue, supprime les données de l'application. Sauvegardez avant de supprimer la racine ou de modifier une entrée de base de données.
- **Version** : changement de comportement incompatible, à publier comme version majeure.
