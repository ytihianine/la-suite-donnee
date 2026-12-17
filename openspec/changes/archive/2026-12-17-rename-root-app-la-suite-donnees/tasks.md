# Tasks

## 1. Renommer l'Application racine et le chart

- [x] 1.1 Avant toute modification, enregistrer le rendu actuel : `helm template la-suite-donnees charts/app-of-apps -f charts/app-of-apps/values-prod.yaml --set repoURL=https://git.example/suite.git --set destination.namespace=ci > <scratchpad>/avant.yaml`. Ensuite :
  - dans `charts/app-of-apps/Chart.yaml`, passer `name` à `la-suite-donnees`, sans accent ;
  - dans `ansible/vars/install.yaml`, passer `release_name` de l'étape `app-of-apps` à `la-suite-donnees` ;
  - dans le commentaire d'en-tête d'`install.yaml`, indiquer que l'étape crée l'Application racine `la-suite-donnees`.

  Le nom de l'étape et le chemin `charts/app-of-apps` ne changent pas (design D1). Vérifier : la même commande produit un rendu identique à `avant.yaml` (`diff` vide), et `helm lint charts/app-of-apps -f charts/app-of-apps/values-prod.yaml --set repoURL=https://git.example/suite.git --set destination.namespace=ci` passe.
- [x] 1.2 Dans `tests/test_app_of_apps.py`, ajouter le test de design D2. Il lit le `name` de `Chart.yaml` et le `release_name` de l'étape de type `app_of_apps` d'`install.yaml` (`install.load_from_yaml`). Il vérifie que les deux sont égaux et que le nom respecte `^[a-z0-9]+(-[a-z0-9]+)*$`. Son message d'échec donne les deux valeurs. Passer à `la-suite-donnees` le nom de release de `helm_template`, ainsi que le `release_name` de l'étape `app-of-apps` de la fixture `STEPS` de `tests/test_install.py`. Vérifier : `make test` passe. Le nouveau test échoue si l'on remet `la-suite-données` dans `Chart.yaml` ou `app-of-apps` dans `install.yaml`.
- [x] 1.3 Dans `readme.md`, remplacer `app-of-apps` par `la-suite-donnees` partout où il désigne l'Application racine. Remplacer de même `app-of-apps-repo` par `la-suite-donnees-repo` pour le Secret. Sont concernés :
  - « Exécution de l'installation » et l'introduction de « App of Apps » ;
  - l'extrait d'`install.yaml` de l'étape `app-of-apps` (`release_name`) ;
  - « Supprimer la Suite Donnée » : interface, `argocd app delete`, `kubectl delete`, `kubectl wait`, Secret ;
  - « Supprimer sans cascade » ;
  - « Enregistrement du dépôt dans ArgoCD », « Renouveler le jeton », « Repasser à un dépôt public » et « Migrer depuis `argocd-add-repo` » ;
  - « Migrer un déploiement existant » : vérification et retour arrière.

  Le nom de l'étape (`app-of-apps`) et le chemin `charts/app-of-apps` restent inchangés. Dans `AGENTS.md`, renommer le Secret en `la-suite-donnees-repo` et nommer la racine `la-suite-donnees` dans la description de `charts/app-of-apps/`. Vérifier : `grep -n "app-of-apps" readme.md AGENTS.md` ne trouve plus que l'étape, le répertoire du chart, la clé `app_of_apps` et la section de migration ajoutée par la tâche 2.3.

## 2. Garde-fou contre une seconde racine et migration

- [x] 2.1 Dans `ansible/playbooks/deploy-argocd.yaml`, ajouter le garde-fou de design D3 en tête des tâches, avant `include_vars` :
  - une tâche `kubernetes.core.k8s_info` liste les `Application` de `argocd_namespace` ;
  - une tâche `ansible.builtin.fail` s'exécute si une Application remplit deux conditions : son nom diffère de `install_step.release_name`, et son `spec.source.path` vaut `install_step.app_of_apps`, sans tenir compte d'une barre oblique finale. Une Application sans `spec.source` est ignorée.

  Le message nomme les Applications trouvées. Il indique qu'il faut les supprimer sans cascade avant de relancer l'étape, et renvoie à la section du README de la tâche 2.3. Vérifier : `ansible-playbook --syntax-check ansible/playbooks/deploy-argocd.yaml` passe.
- [x] 2.2 Dans `tests/test_install.py`, ajouter les tests de design D6 :
  - les tâches du garde-fou précèdent `include_vars` et toute tâche `kubernetes.core.k8s` ;
  - l'expression de filtrage, rendue avec Jinja2 sur des listes d'Applications d'exemple, retient `app-of-apps` (chemin `charts/app-of-apps`, avec ou sans `/` final). Elle écarte `superset` (`charts/superset`), la racine `la-suite-donnees` et une Application sans `spec.source` ;
  - le message de `fail` cite les Applications trouvées et la section du README.

  Vérifier : `make test` passe. Le test d'ordre échoue si l'on déplace le garde-fou après la création du Secret.
- [x] 2.3 Dans `readme.md`, ajouter la section « Mise à niveau vers le nom la-suite-donnees », après « Mise à niveau vers la suppression en cascade ». Elle reprend le Migration Plan du design :
  - sauvegarder ;
  - pousser ;
  - supprimer `app-of-apps` sans cascade, de préférence avec `argocd app delete app-of-apps --cascade=false`. Sinon, utiliser `kubectl patch application app-of-apps -n <argocd_namespace> --type merge -p '{"metadata":{"finalizers":null}}'`, puis `kubectl delete`, avec l'avertissement sur le finalizer ;
  - relancer la seule étape `app-of-apps` ;
  - vérifier ;
  - pour un dépôt privé, supprimer `app-of-apps-repo` ;
  - documenter le retour arrière et l'arrêt par le garde-fou si l'ordre n'est pas respecté.

  Dans « Mise à niveau vers la suppression en cascade », l'étape 3 renvoie à cette nouvelle procédure, puisque la racine à mettre à niveau s'appelle encore `app-of-apps`. Adapter son retour arrière en conséquence. Ajouter l'entrée de la nouvelle section à la table des matières. Dans `AGENTS.md`, ajouter le garde-fou à la description de `deploy-argocd.yaml` ou aux Gotchas. Vérifier : le titre cité par le message de la tâche 2.1 existe dans `readme.md`, et le lien de la table des matières mène à la section.

## 3. Vérification d'ensemble

- [x] 3.1 Lancer `make test`, `make run-pre-commit`, `bash scripts/helm-lint.sh`, `bash scripts/helm-template.sh` et `openspec validate rename-root-app-la-suite-donnees --strict`. Vérifier : tout passe.
- [ ] 3.2 Sur un namespace de test qui a une racine `app-of-apps` et quelques applications déployées, lancer l'installateur avec la seule étape `app-of-apps`. Vérifier qu'il s'arrête sur le garde-fou, sans créer `la-suite-donnees` ni modifier le cluster. Suivre ensuite la procédure de la tâche 2.3. Vérifier : `kubectl get applications -n <argocd_namespace>` montre `la-suite-donnees` `Synced` et `Healthy`, avec le finalizer, et aucune Application `app-of-apps`. L'âge des pods (`kubectl get pods -n <app_namespace>`) est inchangé.
