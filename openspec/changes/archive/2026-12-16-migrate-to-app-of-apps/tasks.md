# Tasks

## 1. Chart App of Apps

- [x] 1.1 Créer `charts/app-of-apps/Chart.yaml` (chart `app-of-apps`, sans dépendance) et `values.yaml`, qui ne contient que des défauts : `repoURL: ""`, `targetRevision: main`, `destination.server: https://kubernetes.default.svc`, `destination.namespace: ""`, `project: default`, `syncPolicy` (automated prune/selfHeal, retry de 5 tentatives à 10 s, facteur 2, au plus 3 min) et `apps: {}`. Vérifier : `helm lint charts/app-of-apps --set repoURL=https://git.example/suite.git --set destination.namespace=ci` passe.
- [x] 1.2 Écrire `charts/app-of-apps/templates/applications.yaml` (et `_helpers.tpl` si utile), selon le design D1, D3, D4 et D5 :
  - une Application par entrée dont `enabled` vaut `true` ;
  - nom : `name` de l'entrée, sinon sa clé ;
  - source : `repoURL`, `targetRevision` de l'entrée sinon globale, `path`, `valueFiles` (par défaut `[values-prod.yaml]`), `fileParameters` ;
  - destination ;
  - annotation `argocd.argoproj.io/sync-wave` (`syncWave`, 0 par défaut) ;
  - `syncPolicy` ;
  - aucun `metadata.finalizers` ;
  - `required` sur `repoURL` et `destination.namespace` ;
  - `fail` qui nomme le doublon si deux entrées activées produisent le même nom.

  Vérifier : `helm template` avec un catalogue d'essai produit les Applications attendues et échoue sur un doublon.
- [x] 1.3 Écrire le catalogue `charts/app-of-apps/values-prod.yaml` selon le design D3 :
  - entrées `cnpg-operator`, `renovatebot`, `db-config`, `db-data`, `legacy-db-config`, `legacy-db-data`, `superset`, `airflow`, `polaris` et `trino` ;
  - mêmes noms et chemins que les anciens `manifest.yaml`, vagues -1 à 2, `fileParameters` de Superset ;
  - commentaires en français sur `cnpg-operator` (droits cluster-admin) et sur l'exclusion mutuelle des bases legacy et CNPG.

  Vérifier : `helm template charts/app-of-apps -f charts/app-of-apps/values-prod.yaml --set repoURL=... --set destination.namespace=...` produit exactement `db-config-prod`, `db-data-prod`, `superset` et `airflow`.
- [x] 1.4 Exclure `charts/app-of-apps/templates/` des linters YAML :
  - dans `.pre-commit-config.yaml`, exclure le répertoire du hook `check-yaml` ;
  - dans `.yamllint.yaml`, remplacer la clé `ignores` par `ignore` et y ajouter le répertoire.

  Vérifier : `git ls-files '*.yaml' '*.yml' | xargs env/bin/yamllint -c .yamllint.yaml` et `pre-commit run check-yaml --all-files` se terminent sans erreur.
- [x] 1.5 Ajouter `charts/app-of-apps` à `scripts/helm-lint.sh` et `scripts/helm-template.sh`, avec `--set repoURL=...` et `--set destination.namespace=...` pour ce seul chart. Vérifier : `bash scripts/helm-lint.sh` et `bash scripts/helm-template.sh` passent en local.
- [x] 1.6 Créer `tests/test_app_of_apps.py` : des tests de rendu par `helm template`, ignorés si `helm` est absent du PATH. Ils couvrent :
  - seules les entrées activées sont rendues ;
  - le nom explicite et le nom par défaut ;
  - la révision propre à une entrée ;
  - les `fileParameters` ;
  - l'annotation de vague ;
  - l'absence de finalizers ;
  - la `syncPolicy` avec retry ;
  - les échecs attendus : `repoURL` manquant, `destination.namespace` manquant, `db-config` et `legacy-db-config` activées ensemble.

  Vérifier : `make test` passe.
- [x] 1.7 Documenter l'App of Apps dans `readme.md`, en français :
  - arborescence (`charts/app-of-apps`) ;
  - format du catalogue, activation d'une application, vagues, révision propre à une entrée ;
  - désactiver une application conserve ses ressources, avec la procédure de nettoyage volontaire.

  Vérifier : relire le rendu Markdown et vérifier que les clés citées existent dans `values-prod.yaml`.

## 2. Installation d'ArgoCD

- [x] 2.1 Dans `ansible/roles/apps/argocd/tasks/main.yaml`, déployer dans `{{ argocd_namespace | default(k8s.namespace) }}`. Vérifier : `ansible-playbook ansible/playbooks/argocd.yaml --syntax-check` passe, et l'expression donne `user-demo` avec `-e argocd_namespace=user-demo`, sinon la valeur du rôle (contrôle par une tâche `debug` temporaire ou par `ansible localhost -m debug`).
- [x] 2.2 Dans `ansible/roles/apps/argocd/templates/values.yaml.jinja`, ajouter sous `configs.cm` la personnalisation `resource.customizations.health.argoproj.io_Application`, avec le script Lua documenté par ArgoCD. Vérifier : rendre le template, puis `helm template argo/argo-cd -f <values rendues>` produit une ConfigMap `argocd-cm` qui contient la clé.
- [x] 2.3 Mettre à jour la section ArgoCD de `readme.md`, en français :
  - namespace tiré d'`argocd_namespace`, avec la variable du rôle en repli pour `make deploy-argocd` ;
  - évaluation de la santé des Applications ;
  - nécessité de relancer l'étape `argocd` sur une installation existante.

  Vérifier : relecture, et les commandes citées existent dans le `Makefile`.

## 3. Installateur

- [x] 3.1 Dans `install.py`, déduire le type de chaque étape (`playbook`, `chart` ou `app_of_apps`) et le valider au chargement : une étape sans type ou avec plusieurs types déclenche une erreur qui nomme l'étape. Aiguiller les étapes selon la matrice du design D6, en indiquant la raison de chaque étape ignorée. Mettre à jour `test_main_runs_enabled_steps_in_order` et ajouter des tests :
  - étape avec plusieurs types refusée, étape sans type refusée ;
  - mode `argocd` : étape `chart` ignorée, étape `app_of_apps` lancée avec `deploy-argocd.yaml`, étape `playbook` lancée ;
  - mode `helm` : étape `app_of_apps` ignorée.

  Vérifier : `make test` passe.
- [x] 3.2 Dans `install.py`, refuser de démarrer si `argocd_repo_url` ou `argocd_target_revision` est absent ou vide, lorsque le mode est `argocd` et que l'étape `app_of_apps` est activée. Tests : champ vide en mode `argocd`, erreur avant toute exécution ; champ absent en mode `helm`, démarrage normal. Vérifier : `make test` passe.
- [x] 3.3 Dans `install.py`, afficher dans le récapitulatif l'état de chaque étape (activée, désactivée, ou non applicable avec sa raison). En mode `argocd`, y lister aussi les applications activées dans `<app_of_apps>/values-prod.yaml`. Test avec un catalogue d'essai. Vérifier : `make test` passe.
- [x] 3.4 Réécrire `ansible/playbooks/deploy-argocd.yaml` selon le design D7 :
  - Application racine décrite directement en YAML : nom = `release_name`, namespace = `argocd_namespace` ;
  - source : `argocd_repo_url`, `argocd_target_revision`, `install_step.app_of_apps`, `values-prod.yaml` ;
  - `helm.parameters` `repoURL`, `targetRevision` et `destination.namespace`, avec `forceString: true` ;
  - destination `argocd_namespace`, `syncPolicy` automated prune/selfHeal, sans finalizer ;
  - attente bornée par `wait_timeout` (600 s par défaut, tentatives de 10 s), avec un message d'échec qui renvoie vers `kubectl get applications` ;
  - retrait de l'ancien chemin fondé sur `manifest`.

  Ajouter un test statique qui lit le playbook et vérifie l'absence de finalizers, les trois paramètres et `forceString`. Vérifier : `ansible-playbook ansible/playbooks/deploy-argocd.yaml --syntax-check` et `make test` passent.
- [x] 3.5 Dans `ansible/vars/install.yaml` :
  - ajouter `argocd_repo_url` et `argocd_target_revision`, avec des commentaires en français ;
  - ajouter l'étape `app-of-apps` (`app_of_apps: charts/app-of-apps`, `release_name: app-of-apps`, `wait: true`, `wait_timeout: 1800`) après les étapes ArgoCD ;
  - mettre à jour le commentaire de `deployment_method`.

  Vérifier : `make test` passe ; `load_from_yaml` et les tests de configuration acceptent le fichier.
- [x] 3.6 Mettre à jour `readme.md`, en français :
  - TL;DR et « Configuration des applications » : méthodes de déploiement, nouveaux champs, types d'étape et matrice ;
  - « Exécution de l'installation » : amorçage, puis pilotage par Git. Corriger la phrase sur la commande Ansible unique et la mention du dossier `argocd/` ;
  - nouvelle section « Migrer un déploiement existant », qui reprend le plan de migration et le retour arrière du design.

  Vérifier : chaque commande et chaque chemin cités existent.

## 4. Charts autonomes et retrait des manifests par application

- [x] 4.1 Supprimer les dix fichiers `charts/**/manifest.yaml` et les clés `manifest` d'`install.yaml`. Remplacer `test_configured_apps_have_charts_and_matching_manifests` par un test de chemins : chart et `values-prod.yaml`, `file_values`, playbooks, répertoire `app_of_apps`. Vérifier : `make test` passe, et `git grep -l "kind: Application" -- charts/` ne liste que le template de l'App of Apps.
- [x] 4.2 Ajouter à `tests/test_app_of_apps.py` un test d'alignement entre le catalogue et les étapes de chart d'`install.yaml` :
  - mêmes clés ;
  - `path` égal à `chart` ;
  - nom d'Application égal à `release_name` ;
  - `fileParameters` équivalents aux `file_values`, après conversion des chemins ;
  - message d'échec qui nomme l'écart.

  Vérifier : `make test` passe, et une divergence introduite volontairement le fait échouer.
- [x] 4.3 Dans `scripts/helm-template.sh`, faire échouer le rendu d'un chart applicatif si sa sortie contient une ressource `apiVersion: argoproj.io/...`. Les annotations `argocd.argoproj.io/*` restent autorisées. Vérifier : `bash scripts/helm-template.sh` passe, et échoue si l'on ajoute temporairement une Application dans un chart applicatif.
- [x] 4.4 Mettre à jour `readme.md`, en français :
  - remplacer les sous-sections « Configurer le manifest » de chaque application par un renvoi au catalogue ;
  - ajouter « Tester un chart sans ArgoCD » : mode `helm` de l'installateur avec un autre `app_namespace`, et commandes Helm manuelles (`helm dependency build`, `helm upgrade --install -f values-prod.yaml`, `--set-file` pour Superset) ;
  - avertir des collisions avec les ressources gérées par ArgoCD dans le même namespace.

  Vérifier : les commandes documentées fonctionnent sur `charts/superset` (au moins jusqu'à `helm template`).
- [x] 4.5 Mettre à jour la section Architecture d'`AGENTS.md` : `charts/app-of-apps`, plus de `manifest.yaml` par chart, configuration dans `ansible/vars/install.yaml` au lieu de `install_options.yaml`. Garder la langue actuelle du fichier, l'anglais. Vérifier : relecture, aucune mention restante de `manifest.yaml` ni d'`install_options.yaml`.

## 5. Vérifications d'intégration sur le cluster

- [ ] 5.1 Vérifier où tourne ArgoCD (`helm list -n <namespace>`) et aligner `argocd_namespace`. Relancer seule l'étape `argocd`. Vérifier : `argocd-cm` contient la personnalisation de santé, et les Applications existantes sont intactes.
- [ ] 5.2 Pousser la branche, puis lancer l'installateur en mode `argocd` avec la seule étape `app-of-apps` activée. Vérifier :
  - mêmes noms d'Application qu'avant (`kubectl get applications`), toutes `Synced` et `Healthy`, et l'Application racine `Healthy` ;
  - âge des pods inchangé ;
  - l'installateur se termine avec le code 0.
- [ ] 5.3 Activer, puis désactiver, une application non critique dans le catalogue par `git push`. Vérifier : son Application est créée sans relancer l'installateur, puis supprimée, et ses ressources restent en place. Nettoyer ensuite.
- [ ] 5.4 Lancer l'installateur en mode `helm` sur un chart, dans un namespace de test ou après avoir désactivé l'application dans le catalogue. Vérifier : la release Helm est créée, aucune Application ArgoCD n'apparaît, et l'étape `app-of-apps` est signalée comme ignorée.

## Workflow follow-up

- Archiver le changement une fois la migration validée sur le cluster, puis vérifier les specs créées sous `openspec/specs/` (`app-of-apps`, `app-charts`, `installer`, `argocd-installation`).
- Changements à proposer ensuite :
  - gestion des secrets hors de Git ;
  - ArgoCD géré par lui-même (`charts/argocd`) ;
  - Secret déclaratif pour l'enregistrement du dépôt, à la place de la CLI.
