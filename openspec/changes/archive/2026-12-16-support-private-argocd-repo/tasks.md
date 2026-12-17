# Tasks

## 1. Configuration et validation dans l'installateur

- [x] 1.1 Ajouter `.argocd-repo-credentials.yaml` à `.gitignore`, à côté de `.become-password`, et à `.dockerignore`. Vérifier : après `touch .argocd-repo-credentials.yaml`, `git status --porcelain` ne liste pas le fichier et `git check-ignore -v .argocd-repo-credentials.yaml` cite `.gitignore`. Supprimer ensuite le fichier.
- [x] 1.2 Dans `install.py`, valider `argocd_repo_private` dans `load_from_yaml()`, selon le design D1 :
  - absent ou `null` : `false` ;
  - une valeur qui n'est pas un booléen YAML lève une `ValueError` qui nomme le champ, dans tous les modes.

  Ajouter à `InstallOptions` les champs facultatifs `repo_url`, `target_revision` et `repo_private`, avec des valeurs par défaut. Tests dans `tests/test_install.py` :
  - champ absent : dépôt public ;
  - `"oui"` refusé avant tout `run` ;
  - `true` et `false` acceptés.

  Vérifier : `make test` passe.
- [x] 1.3 Dans `install.py`, ajouter la constante `REPO_CREDENTIALS_FILE` (`CURR_DIR / ".argocd-repo-credentials.yaml"`). Lorsque `bootstraps_app_of_apps` est vrai et le dépôt privé, vérifier, selon le design D3 :
  - que l'URL est en `https://` (casse ignorée) ;
  - que le fichier existe ;
  - que son contenu est un mapping YAML ;
  - que `username` et `token` sont non vides.

  Rattraper `yaml.YAMLError` sans reprendre son message d'origine. Tests (fichier créé dans `tmp_path`, constante remplacée par `monkeypatch`) :
  - fichier absent ;
  - `token` vide ;
  - `username` absent ;
  - YAML invalide contenant un faux jeton : le message ne contient pas le jeton ;
  - URL `git@github.com:org/suite.git` ;
  - dépôt privé valide accepté ;
  - dépôt public sans fichier accepté ;
  - mode `helm` avec `argocd_repo_private: true` sans fichier accepté ;
  - mode `argocd` avec l'étape `app-of-apps` désactivée accepté.

  Vérifier : `make test` passe.
- [x] 1.4 Dans `install.py`, ajouter `argocd_repo_credentials_file` (`str(REPO_CREDENTIALS_FILE)`) au JSON des `--extra-vars` de chaque étape. Mettre à jour `ansible_command()` dans `tests/test_install.py`, et ajouter un test : la commande contient le chemin du fichier, mais jamais la valeur du jeton d'un fichier d'essai. Vérifier : `make test` passe.
- [x] 1.5 Afficher dans le récapitulatif, en mode `argocd` avec l'étape `app_of_apps` activée, une ligne du type `ArgoCD repository: <url> @ <révision> (private|public)`. Tests :
  - dépôt privé : la ligne indique `private`, sans nom d'utilisateur ni jeton ;
  - dépôt public : la ligne indique `public` ;
  - mode `helm` : aucune ligne de dépôt.

  Vérifier : `make test` passe.
- [x] 1.6 Dans `ansible/vars/install.yaml`, ajouter `argocd_repo_private: false` sous `argocd_target_revision`. Ajouter un commentaire en français qui décrit le fichier `.argocd-repo-credentials.yaml` (`username`, `token`), le jeton en lecture seule et l'obligation d'une URL `https://`. Vérifier : `make test` passe, y compris `test_catalogue_is_aligned_with_install_chart_steps`, et `python3 install.py` affiche le récapitulatif avec le dépôt public (répondre « 3 » pour annuler).

- [x] 1.7 Documenter la configuration dans `readme.md`, en français :
  - ajouter `argocd_repo_private` au tableau des champs d'`install.yaml` ;
  - dans « Initialiser le dépôt », renvoyer vers la nouvelle section « Dépôt privé » ;
  - créer cette section. Elle couvre le format de `.argocd-repo-credentials.yaml`, la création d'un jeton en lecture seule (GitHub *fine-grained* avec `Contents: Read-only`, GitLab *deploy token* avec `read_repository`), `chmod 600`, l'URL `https://` obligatoire et les vérifications faites avant toute exécution.

  Dans `AGENTS.md`, ajouter le fichier `.argocd-repo-credentials.yaml` aux « Gotchas » : ignoré par Git, lu seulement en mode `argocd` avec `argocd_repo_private: true`. Vérifier : relire le rendu Markdown ; l'ancre de la nouvelle section figure dans le sommaire et fonctionne.
- [x] 1.8 Ajouter à la racine le modèle versionné `.argocd-repo-credentials.example.yaml` (`username` et `token` vides, commentés en français). Ajouter au `Makefile` la cible `create-repo-credentials`, appelée par `setup-dev-env` : elle copie le modèle en `.argocd-repo-credentials.yaml` avec les droits `600`, sans jamais remplacer un fichier existant. Tests :
  - le modèle contient exactement les clés `username` et `token`, vides ;
  - une copie non renseignée du modèle est refusée avec un dépôt privé (`username is required`) ;
  - Git ignore la copie, mais pas le modèle.

  Documenter la cible dans `readme.md` et `AGENTS.md`. Vérifier : `make test` passe, et deux appels à `make create-repo-credentials` créent puis conservent le fichier.

## 2. Enregistrement du dépôt dans ArgoCD

- [x] 2.1 Dans `ansible/playbooks/deploy-argocd.yaml`, avant la création de l'Application racine, ajouter les tâches du design D4 et D5 :
  - dépôt privé : `include_vars` de `argocd_repo_credentials_file` sous le nom `argocd_repo_credentials`, avec `no_log: true` ;
  - dépôt privé : Secret `{{ install_step.release_name }}-repo` dans `argocd_namespace`, `state: present`, sans `apply`, avec `no_log: true`. Labels `argocd.argoproj.io/secret-type: repository` et `app.kubernetes.io/managed-by: la-suite-donnee-installer`. `stringData` : `type: git`, `url`, `username` et `password` (le jeton) ;
  - dépôt public : même Secret, `state: absent`.

  Vérifier : `ansible-playbook ansible/playbooks/deploy-argocd.yaml --syntax-check` passe.
- [x] 2.2 Adapter `test_deploy_argocd_builds_root_application_from_install_settings` pour qu'il cherche l'Application par `kind`, et non plus par l'unicité des définitions. Ajouter un test de structure du playbook :
  - le Secret porte le label `argocd.argoproj.io/secret-type: repository` ;
  - son `url` vient d'`argocd_repo_url` ;
  - son `password` vient du `token` des identifiants ;
  - toute tâche qui lit les identifiants ou crée le Secret porte `no_log: true` ;
  - aucune tâche n'utilise `apply: true` ;
  - les tâches du Secret précèdent la création de l'Application racine ;
  - la tâche de suppression vise le même nom de Secret.

  Vérifier : `make test` passe.
- [ ] 2.3 Dans le `rescue` de l'attente de `deploy-argocd.yaml`, reprendre dans le message les `message` de `application.resources[0].status.conditions`, s'il y en a. Ajouter une invitation à vérifier `.argocd-repo-credentials.yaml` si le dépôt est privé, et conserver la commande `kubectl get applications`. Vérifier :
  - `--syntax-check` passe ;
  - un test de structure vérifie que le message référence `status.conditions` ;
  - essai sur le cluster avec un jeton invalide et `wait_timeout` court : le message reprend l'erreur d'authentification d'ArgoCD, sans le jeton.
- [ ] 2.4 Essai de bout en bout sur le cluster, avec un dépôt privé et un jeton en lecture seule :
  - première exécution : le Secret `app-of-apps-repo` existe et l'App of Apps devient `Synced` et `Healthy` ;
  - relance après changement du jeton : un seul Secret, mis à jour ;
  - passage à `argocd_repo_private: false` : le Secret est supprimé ;
  - un Secret de dépôt créé à la main avec un autre nom reste en place ;
  - le jeton n'apparaît nulle part dans la sortie de l'installateur.

  Vérifier : consigner les commandes `kubectl get secret -n <argocd_namespace> -l argocd.argoproj.io/secret-type=repository` et leurs résultats dans la PR.

- [x] 2.5 Compléter la section « Dépôt privé » de `readme.md`, en français :
  - le Secret `app-of-apps-repo` créé dans `argocd_namespace` et la permission requise pour le créer ;
  - le renouvellement du jeton : mettre à jour le fichier, puis relancer la seule étape `app-of-apps` ;
  - le passage d'un dépôt privé à un dépôt public ;
  - le message d'échec de l'attente en cas d'accès refusé.

  Compléter « Relancez l'installateur seulement pour... » avec le renouvellement du jeton, et ajouter le Secret `app-of-apps-repo` aux « Gotchas » d'`AGENTS.md`. Vérifier : relecture ; les commandes citées correspondent à celles de l'essai 2.4.

## 3. Suppression de l'étape `argocd-add-repo`

- [x] 3.1 Supprimer :
  - l'étape `argocd-add-repo` d'`ansible/vars/install.yaml` ;
  - `ansible/playbooks/argocd-add-repo.yaml` ;
  - `ansible/roles/apps/argocd-add-repo/` ;
  - la cible `deploy-argocd-add-repo` du `Makefile`.

  Vérifier :
  - `make test` passe, y compris `test_configured_steps_reference_existing_paths` ;
  - `grep -rn "argocd-add-repo\|deploy-argocd-add-repo" --exclude-dir=openspec --exclude-dir=env --exclude-dir=node_modules .` ne trouve plus que la documentation traitée en 3.2.

- [x] 3.2 Retirer `argocd-add-repo` de la documentation :
  - `readme.md` : supprimer la section « Ajouter des dépôts à ArgoCD » ;
  - `readme.md` : ajouter à la section « Dépôt privé » la migration depuis `argocd-add-repo`, selon le Migration Plan du design (lister les Secrets de dépôt, supprimer l'ancien, relancer l'étape `app-of-apps`) ;
  - `readme.md` : retirer l'étape de la procédure de migration vers l'App of Apps et du tableau des commandes `make` ;
  - `AGENTS.md` : retirer `deploy-argocd-add-repo` du tableau des commandes et « ArgoCD repo add » de la description des playbooks.

  Vérifier : `grep -rn "add-repo" readme.md AGENTS.md` ne renvoie que la procédure de migration, et chaque commande `make` citée dans le README existe dans le `Makefile`.

## 4. Vérification d'ensemble

- [x] 4.1 Lancer `make test` et `make run-pre-commit`. Vérifier : les deux se terminent sans erreur.
- [x] 4.2 Lancer `openspec validate support-private-argocd-repo --strict`. Vérifier : la commande signale le changement comme valide.

## Workflow follow-up

- Archiver le changement (`openspec archive support-private-argocd-repo`) une fois la PR relue et fusionnée, puis vérifier que `openspec/specs/installer/spec.md` contient les nouvelles exigences.
