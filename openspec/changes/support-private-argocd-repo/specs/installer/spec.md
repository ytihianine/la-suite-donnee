## ADDED Requirements

### Requirement: Visibilité du dépôt de déploiement
Le champ `argocd_repo_private` d'`install.yaml` SHALL indiquer si le dépôt `argocd_repo_url` est privé (`true`) ou public (`false`). Absent, il SHALL valoir `false`. Avant toute exécution, l'installateur MUST refuser une valeur qui n'est pas un booléen, avec un message qui nomme le champ.

#### Scenario: Champ absent
- **WHEN** `install.yaml` ne définit pas `argocd_repo_private`
- **THEN** l'installateur traite le dépôt comme public
- **AND** il ne demande aucun identifiant

#### Scenario: Valeur non booléenne
- **WHEN** `argocd_repo_private` vaut la chaîne `"oui"`
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message qui nomme `argocd_repo_private`

### Requirement: Identifiants du dépôt privé
En mode `argocd`, si l'étape `app_of_apps` est activée et le dépôt privé, l'installateur MUST refuser de démarrer dans trois cas : le fichier `.argocd-repo-credentials.yaml` à la racine du projet est absent ; il ne fournit pas de `username` et de `token` non vides ; `argocd_repo_url` n'est pas une URL `https://`. Le message nomme le fichier, le champ ou l'URL en cause, sans afficher le jeton.

#### Scenario: Fichier d'identifiants absent
- **WHEN** `deployment_method` vaut `argocd`, que l'étape `app-of-apps` est activée, que `argocd_repo_private` vaut `true` et que `.argocd-repo-credentials.yaml` n'existe pas
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message qui nomme ce fichier

#### Scenario: Jeton vide
- **WHEN** le dépôt est privé et que le fichier d'identifiants définit `username` mais un `token` vide
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message qui nomme le champ `token`

#### Scenario: URL SSH
- **WHEN** le dépôt est privé et que `argocd_repo_url` vaut `git@github.com:org/suite.git`
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message indiquant que seule une URL `https://` est prise en charge

#### Scenario: Dépôt public sans fichier d'identifiants
- **WHEN** `deployment_method` vaut `argocd`, que l'étape `app-of-apps` est activée, que `argocd_repo_private` vaut `false` et que le fichier d'identifiants n'existe pas
- **THEN** l'installateur démarre normalement

#### Scenario: Mode helm avec un dépôt privé
- **WHEN** `deployment_method` vaut `helm`, que `argocd_repo_private` vaut `true` et que le fichier d'identifiants n'existe pas
- **THEN** l'installateur démarre normalement

### Requirement: Enregistrement du dépôt privé dans ArgoCD
En mode `argocd`, si le dépôt est privé, l'étape `app_of_apps` SHALL créer ou mettre à jour, dans `argocd_namespace`, les identifiants d'accès d'ArgoCD à `argocd_repo_url`, avant de créer ou de mettre à jour l'Application racine. L'Application racine et toutes les Applications générées SHALL lire le dépôt avec ces identifiants.

#### Scenario: Première installation avec un dépôt privé
- **WHEN** l'étape `app-of-apps` s'exécute avec `argocd_repo_private: true`, l'URL `https://github.com/org/suite.git` et des identifiants valides
- **THEN** ArgoCD dispose d'identifiants pour `https://github.com/org/suite.git` dans `argocd_namespace`
- **AND** l'Application racine et les Applications générées se synchronisent depuis ce dépôt

#### Scenario: Renouvellement du jeton
- **WHEN** l'installateur est relancé après un changement de `token` dans le fichier d'identifiants
- **THEN** ArgoCD utilise le nouveau jeton
- **AND** une seule entrée d'identifiants existe pour ce dépôt

### Requirement: Retrait des identifiants d'un dépôt public
En mode `argocd`, si le dépôt est public, l'étape `app_of_apps` SHALL supprimer les identifiants qu'elle a enregistrés lors d'une exécution précédente, s'il y en a. Elle MUST NOT modifier ni supprimer un dépôt enregistré dans ArgoCD par un autre moyen.

#### Scenario: Passage d'un dépôt privé à un dépôt public
- **WHEN** le dépôt a été enregistré comme privé, que `argocd_repo_private` passe à `false` et que l'installateur est relancé
- **THEN** les identifiants enregistrés par l'installateur sont supprimés d'ArgoCD
- **AND** l'Application racine continue de lire le dépôt sans identifiants

#### Scenario: Dépôt enregistré à la main
- **WHEN** un dépôt a été enregistré avec `argocd repo add` et que l'étape `app-of-apps` s'exécute avec un dépôt public
- **THEN** ce dépôt reste enregistré dans ArgoCD

### Requirement: Confidentialité du jeton
Le jeton d'accès au dépôt MUST NOT être versionné, ni apparaître dans la sortie de l'installateur. Cette règle couvre aussi les commandes affichées et la sortie d'Ansible. Le fichier d'identifiants SHALL être ignoré par Git.

#### Scenario: Installation avec un dépôt privé
- **WHEN** l'installateur s'exécute en mode `argocd` avec un dépôt privé
- **THEN** la valeur de `token` n'apparaît nulle part dans sa sortie

#### Scenario: Fichier d'identifiants créé dans le projet
- **WHEN** l'utilisateur crée `.argocd-repo-credentials.yaml` à la racine du projet
- **THEN** `git status` ne propose pas ce fichier à l'ajout

## MODIFIED Requirements

### Requirement: Attente de l'App of Apps
Lorsque l'étape `app_of_apps` demande une attente (`wait`), l'installateur SHALL attendre que l'Application racine soit `Synced` et `Healthy`, dans la limite d'un délai configurable sur l'étape. Si ce délai est dépassé, l'installateur MUST s'arrêter avec un code de sortie non nul. Son message SHALL reprendre les erreurs qu'ArgoCD signale sur l'Application racine, s'il y en a.

#### Scenario: Suite déployée à temps
- **WHEN** toutes les Applications générées deviennent `Healthy` avant la fin du délai
- **THEN** l'étape réussit et l'installateur passe à l'étape suivante

#### Scenario: Délai dépassé
- **WHEN** une Application générée reste `Degraded` jusqu'à la fin du délai
- **THEN** l'installateur s'arrête avec un code de sortie non nul
- **AND** il n'exécute pas les étapes suivantes

#### Scenario: Dépôt inaccessible
- **WHEN** le dépôt est privé, que le jeton a été révoqué et que l'étape `app-of-apps` attend l'App of Apps
- **THEN** l'installateur s'arrête avec un code de sortie non nul à la fin du délai
- **AND** son message reprend l'erreur d'accès au dépôt signalée par ArgoCD sur l'Application racine

### Requirement: Récapitulatif avant confirmation
Avant de demander confirmation, l'installateur SHALL afficher la méthode de déploiement et l'état de chaque étape : activée, désactivée ou non applicable dans ce mode. En mode `argocd`, si l'étape `app_of_apps` est activée, il SHALL aussi afficher le dépôt, la révision suivie et la visibilité (public ou privé) du dépôt, et lister les applications activées dans le catalogue de l'App of Apps.

#### Scenario: Récapitulatif en mode argocd
- **WHEN** l'installateur démarre en mode `argocd` avec un catalogue qui active `db-config`, `db-data`, `superset` et `airflow`
- **THEN** le récapitulatif liste ces quatre applications comme déployées par l'App of Apps
- **AND** il présente les étapes de chart comme gérées par l'App of Apps

#### Scenario: Récapitulatif avec un dépôt privé
- **WHEN** l'installateur démarre en mode `argocd`, avec l'étape `app-of-apps` activée, `argocd_repo_url=https://github.com/org/suite.git`, `argocd_target_revision=main` et `argocd_repo_private: true`
- **THEN** le récapitulatif affiche ce dépôt et la révision `main`, et indique que le dépôt est privé
- **AND** il n'affiche ni le nom d'utilisateur ni le jeton
