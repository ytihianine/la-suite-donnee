# Tasks

## 1. Cascade sur les Applications générées

- [x] 1.1 Dans `charts/app-of-apps/templates/applications.yaml`, ajouter `metadata.finalizers: [resources-finalizer.argocd.argoproj.io]` à chaque Application générée (design D1, D2) et réécrire le commentaire d'en-tête : désactiver une entrée supprime l'Application et ses ressources. Vérifier : `helm template t charts/app-of-apps -f charts/app-of-apps/values-prod.yaml --set repoURL=https://git.example/suite.git --set destination.namespace=ci` affiche ce finalizer sur chaque Application, et `bash scripts/helm-lint.sh` passe.
- [x] 1.2 Dans `tests/test_app_of_apps.py`, remplacer `test_applications_have_no_finalizers` par un test qui exige exactement `["resources-finalizer.argocd.argoproj.io"]` sur chaque Application générée (design D8). Vérifier : `make test` passe, et le test échoue si l'on retire le finalizer du template.
- [x] 1.3 Dans `charts/app-of-apps/values-prod.yaml`, mettre à jour les commentaires du catalogue :
  - `enabled: false` supprime l'Application et ses ressources, données comprises ;
  - changer `name` supprime l'Application et en crée une nouvelle ;
  - sauvegarder avant de modifier une entrée de base ;
  - l'entrée `cnpg-operator`, si elle est activée, supprimerait l'opérateur pour tout le cluster.

  Vérifier : `make run-pre-commit` passe et `bash scripts/helm-template.sh` rend le catalogue livré.
- [x] 1.4 Dans `readme.md`, section « Désactiver une application » :
  - annoncer la suppression des ressources et des données, y compris lors d'un changement de `name` ;
  - retirer la procédure « Supprimer volontairement les ressources d'une application » et la phrase sur la suppression de la racine sans effet.

  Dans `AGENTS.md`, remplacer « without cascade-deletion finalizer » par la cascade, sur la racine comme sur les Applications générées. Vérifier : `grep -n -i "finalizer" readme.md AGENTS.md charts/app-of-apps` ne trouve plus de texte qui promet de conserver les ressources.

## 2. Cascade depuis l'Application racine

- [x] 2.1 Dans `ansible/playbooks/deploy-argocd.yaml`, ajouter `metadata.finalizers: [resources-finalizer.argocd.argoproj.io]` à la définition de l'Application racine, avec un commentaire : la cascade couvre aussi `kubectl delete`, et une racine existante reçoit le finalizer sans être recréée (design D3). Vérifier : `ansible-playbook --syntax-check ansible/playbooks/deploy-argocd.yaml` passe.
- [x] 2.2 Dans `tests/test_install.py`, faire vérifier par `test_deploy_argocd_builds_root_application_from_install_settings` que `root["metadata"]["finalizers"] == ["resources-finalizer.argocd.argoproj.io"]`, au lieu de son absence. Vérifier : `make test` passe.
- [x] 2.3 Dans `readme.md`, section App of Apps, ajouter « Supprimer la Suite Donnée » :
  1. sauvegarder ;
  2. supprimer la racine avec `argocd app delete app-of-apps` ou `kubectl delete application app-of-apps -n <argocd_namespace>` ;
  3. attendre avec `kubectl wait --for=delete application/app-of-apps -n <argocd_namespace> --timeout=30m`, sans arrêter ArgoCD ni réinstaller avant la fin ;
  4. vérifier avec `kubectl get all,pvc,secret,configmap -n <app_namespace>` ;
  5. pour un dépôt privé, supprimer le Secret `app-of-apps-repo` (design D6) ;
  6. retirer les finalizers d'une Application bloquée en `Terminating`.

  Vérifier : chaque commande de la section est syntaxiquement valide (`kubectl ... --dry-run=client` lorsque c'est possible).
- [x] 2.4 Dans `readme.md`, ajouter « Supprimer sans cascade » (design D7) :
  - pour la racine : interface, `argocd app delete --cascade=false`, ou retrait du finalizer suivi de `kubectl delete` ;
  - pour retirer une application du catalogue en gardant ses ressources : la marche en quatre étapes ;
  - pourquoi retirer à la main le finalizer d'une Application générée ne suffit pas : le self-heal le rétablit.

  Vérifier : relecture croisée avec le scénario « Retour arrière avec kubectl » de `specs/app-of-apps/spec.md`.
- [x] 2.5 Dans `readme.md`, procédure de migration vers l'App of Apps : le retour arrière passe par une suppression sans cascade. Ajouter une section « Mise à niveau vers la suppression en cascade » qui reprend le Migration Plan du design : sauvegarder, pousser, relancer l'étape `app-of-apps`, vérifier les finalizers, et le retour arrière avec le retrait manuel du finalizer de la racine. Vérifier : `grep -n "kubectl delete application" readme.md` ne montre plus de retour arrière sans retrait du finalizer ou sans `--cascade=false`.

## 3. Volumes persistants supprimés avec leur application

- [x] 3.1 Créer `scripts/check-pvc-retention.py` (design D5). Il lit sur l'entrée standard le rendu multi-documents d'un chart, reçoit le nom du chart en argument, et sort en erreur en nommant le chart et chaque StatefulSet qui a des `volumeClaimTemplates` sans `spec.persistentVolumeClaimRetentionPolicy.whenDeleted: Delete`. L'appeler depuis `scripts/helm-template.sh` pour chaque chart sauf `charts/app-of-apps`. Dans `.github/workflows/helm-render.yaml`, installer Python et PyYAML avant le rendu. Vérifier : avant la tâche 3.2, `bash scripts/helm-template.sh` échoue en nommant `charts/postgres/legacy/config` et son StatefulSet.
- [x] 3.2 Dans `charts/postgres/legacy/config/values-prod.yaml` et `charts/postgres/legacy/data/values-prod.yaml`, régler `postgresql.primary.persistentVolumeClaimRetentionPolicy` à `enabled: true`, `whenDeleted: Delete`, `whenScaled: Retain` (design D4). Vérifier : le rendu de ces deux charts contient la politique sur le StatefulSet `*-main`, et `bash scripts/helm-template.sh` ne signale plus ces charts.
- [x] 3.3 Corriger tout autre chart applicatif signalé par la vérification, par exemple un Redis amont avec persistance, avec le même réglage dans son `values-prod.yaml`. Vérifier : `bash scripts/helm-template.sh` passe sur tous les charts.
- [x] 3.4 Documentation des volumes :
  - `readme.md`, section Bases de données : `helm uninstall` d'une base legacy et la suppression de son Application suppriment son PVC. L'avertissement de bascule legacy vers CNPG précise que la bascule supprime le PVC Bitnami : la sauvegarde est la seule voie de retour.
  - `AGENTS.md`, gotcha « PVCs must be deleted » : désinstaller une base supprime désormais ses PVC, et la vérification CI des StatefulSets est ajoutée.
  - `docs/guides/developpement.md`, s'il décrit les vérifications CI.

  Vérifier : `make run-pre-commit` passe.

## 4. Vérification en cluster

- [ ] 4.1 Mise à niveau d'un déploiement existant, dans un namespace de test amorcé avec la version actuelle (Applications sans finalizer) : pousser le changement sur la révision suivie, puis relancer l'étape `app-of-apps`. Vérifier : la commande `custom-columns` du design montre le finalizer sur la racine et sur chaque Application générée, et l'âge des pods est inchangé.
- [ ] 4.2 Désactivation : désactiver une application non critique (par exemple `polaris` ou `trino`, après l'avoir activée) et pousser. Vérifier : son Application, ses Deployments, Services, ConfigMaps et Secrets disparaissent ; les autres applications ne sont pas touchées.
- [ ] 4.3 Suppression sans cascade : `argocd app delete app-of-apps --cascade=false`. Vérifier : les Applications générées et leurs pods restent en place et `Synced`. Relancer ensuite l'étape `app-of-apps`. Vérifier : la racine reprend les Applications sans recréer de pods.
- [ ] 4.4 Suppression complète : `kubectl delete application app-of-apps -n <argocd_namespace>`. Vérifier :
  - la racine reste `Terminating` jusqu'à la fin ;
  - `kubectl get all,pvc,secret,configmap -n <app_namespace>` ne montre plus rien de la Suite Donnée, clusters CNPG et PVC compris.

  Noter si des ressources de hook subsistent : c'est la question ouverte du design. Le cas échéant, compléter la vérification de la section « Supprimer la Suite Donnée » du README.
- [x] 4.5 Lancer `make test` et `make run-pre-commit`. Vérifier : les deux passent.

## Workflow follow-up

- Publier ce changement comme version majeure : commit conventionnel avec un pied `BREAKING CHANGE:` décrivant la suppression des ressources à la désactivation d'une entrée.
- Archiver le change après revue et fusion, puis vérifier que `openspec/specs/app-of-apps/spec.md` ne contient plus l'exigence « Désactiver une application conserve ses ressources ».
