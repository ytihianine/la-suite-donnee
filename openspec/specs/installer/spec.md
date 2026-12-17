# installer Specification

## Purpose

L'installateur (`install.py` et `ansible/vars/install.yaml`) déploie la Suite Donnée selon la méthode choisie. En mode `argocd`, il amorce le pilotage GitOps par l'App of Apps. En mode `helm`, il déploie directement les charts applicatifs.

## Requirements

### Requirement: Types d'étape
Chaque étape d'`install.yaml` MUST être d'un seul type : `playbook` (playbook dédié), `chart` (chart applicatif) ou `app_of_apps` (Application racine). Avant toute exécution, l'installateur MUST refuser une configuration dont une étape n'a aucun type ou en a plusieurs.

#### Scenario: Étape avec plusieurs types
- **WHEN** une étape déclare à la fois `chart` et `app_of_apps`
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message qui nomme l'étape

#### Scenario: Étape sans type
- **WHEN** une étape ne déclare ni `playbook`, ni `chart`, ni `app_of_apps`
- **THEN** l'installateur s'arrête avant de lancer le moindre playbook, avec un message qui nomme l'étape

### Requirement: Étapes exécutées selon la méthode de déploiement
L'installateur SHALL exécuter les étapes activées dans l'ordre d'`install.yaml`, selon leur type :
- une étape `playbook` s'exécute dans les deux modes ;
- une étape `chart` s'exécute uniquement en mode `helm` ;
- une étape `app_of_apps` s'exécute uniquement en mode `argocd`.

Les étapes non applicables au mode courant SHALL être ignorées et signalées comme telles.

#### Scenario: Mode argocd
- **WHEN** `deployment_method` vaut `argocd` et que les étapes `argocd-cli`, `app-of-apps` et `superset` (de type `chart`) sont activées
- **THEN** l'installateur exécute `argocd-cli`, puis `app-of-apps`
- **AND** il signale `superset` comme gérée par l'App of Apps, sans la déployer

#### Scenario: Mode helm
- **WHEN** `deployment_method` vaut `helm` et que les étapes `app-of-apps` et `superset` sont activées
- **THEN** l'installateur déploie `superset` avec Helm
- **AND** il signale `app-of-apps` comme réservée au mode `argocd`, sans l'exécuter

### Requirement: Amorçage de l'App of Apps
En mode `argocd`, l'étape `app_of_apps` SHALL créer ou mettre à jour une seule Application racine dans `argocd_namespace`. Cette Application lit le chart référencé par l'étape dans le dépôt `argocd_repo_url`, à la révision `argocd_target_revision`. Elle transmet à ce chart, comme identité de déploiement, ce dépôt, cette révision et `app_namespace`. L'Application racine SHALL porter le finalizer de suppression en cascade d'ArgoCD, y compris lorsqu'elle existait déjà sans lui.

#### Scenario: Première installation
- **WHEN** l'étape `app-of-apps` s'exécute avec `argocd_repo_url=https://git.example/suite.git`, `argocd_target_revision=main`, `app_namespace=user-demo` et `argocd_namespace=user-demo`
- **THEN** une Application racine qui porte le `release_name` de l'étape existe dans `user-demo`
- **AND** elle porte le finalizer de suppression en cascade
- **AND** les Applications qu'elle génère lisent `https://git.example/suite.git` à la révision `main` et déploient dans `user-demo`

#### Scenario: Relance de l'installateur
- **WHEN** l'installateur est relancé après une modification de `argocd_target_revision`
- **THEN** l'Application racine existante est mise à jour avec la nouvelle révision, sans être recréée ni dupliquée

#### Scenario: Racine créée avant la suppression en cascade
- **WHEN** l'Application racine a été créée sans finalizer par une version précédente de l'installateur, et que l'étape `app-of-apps` est relancée
- **THEN** l'Application racine porte le finalizer de suppression en cascade
- **AND** elle n'est pas recréée, et aucun pod des applications n'est recréé du fait de la relance

### Requirement: Nom de l'Application racine
L'Application racine SHALL porter le `release_name` de l'étape `app_of_apps`. Dans l'`install.yaml` livré, ce nom vaut `la-suite-donnees`. Pour un dépôt privé, les identifiants d'accès d'ArgoCD SHALL être enregistrés dans un Secret nommé `<release_name>-repo`.

#### Scenario: Installation avec l'install.yaml livré
- **WHEN** l'étape `app-of-apps` s'exécute en mode `argocd` avec le `release_name` livré, dans un `argocd_namespace` sans Application racine
- **THEN** l'Application racine `la-suite-donnees` existe dans `argocd_namespace`
- **AND** aucune Application `app-of-apps` n'est créée

#### Scenario: Identifiants d'un dépôt privé
- **WHEN** l'étape `app-of-apps` s'exécute avec le `release_name` livré et `argocd_repo_private: true`
- **THEN** les identifiants du dépôt sont enregistrés dans le Secret `la-suite-donnees-repo` de `argocd_namespace`

### Requirement: Une seule Application racine par App of Apps
Avant de modifier le cluster, l'étape `app_of_apps` MUST vérifier si une Application de `argocd_namespace` déploie déjà le chart référencé par l'étape sous un autre nom que son `release_name`. Dans ce cas, l'installateur MUST s'arrêter avec un code de sortie non nul, sans rien modifier. Son message SHALL nommer cette Application et renvoyer à la procédure de migration.

#### Scenario: Ancienne racine encore présente
- **WHEN** l'Application `app-of-apps`, créée par une version précédente de l'installateur, déploie `charts/app-of-apps` dans `argocd_namespace`, et que l'étape `app-of-apps` s'exécute avec `release_name: la-suite-donnees`
- **THEN** l'installateur s'arrête avec un code de sortie non nul
- **AND** son message nomme l'Application `app-of-apps` et renvoie à la procédure de migration du README
- **AND** aucune Application `la-suite-donnees` n'est créée
- **AND** ni l'Application `app-of-apps`, ni les Applications qu'elle a générées, ni les identifiants du dépôt ne sont modifiés

#### Scenario: Ancienne racine supprimée sans cascade
- **WHEN** l'Application `app-of-apps` a été supprimée sans cascade, que les Applications qu'elle avait générées existent encore, et que l'étape `app-of-apps` est relancée avec `release_name: la-suite-donnees`
- **THEN** l'Application racine `la-suite-donnees` est créée et prend en charge les Applications générées existantes
- **AND** aucun pod des applications n'est recréé du fait du changement de racine

#### Scenario: Relance avec la même racine
- **WHEN** l'Application racine `la-suite-donnees` existe déjà et que l'étape `app-of-apps` est relancée avec le même `release_name`
- **THEN** l'étape met à jour l'Application racine existante, sans s'arrêter

#### Scenario: Application générée qui ne déploie pas le chart racine
- **WHEN** `argocd_namespace` contient les Applications générées `superset` et `airflow`, qui déploient `charts/superset` et `charts/airflow`
- **THEN** l'étape `app-of-apps` ne les considère pas comme des Applications racines et s'exécute normalement

### Requirement: Configuration ArgoCD obligatoire
En mode `argocd`, lorsque l'étape `app_of_apps` est activée, l'installateur MUST refuser de démarrer si `argocd_repo_url` ou `argocd_target_revision` est absent ou vide.

#### Scenario: Dépôt non renseigné
- **WHEN** `deployment_method` vaut `argocd`, que l'étape `app-of-apps` est activée et que `argocd_repo_url` est vide
- **THEN** l'installateur s'arrête avant toute exécution, avec un message qui indique le champ à renseigner

#### Scenario: Mode helm sans configuration ArgoCD
- **WHEN** `deployment_method` vaut `helm` et que `argocd_repo_url` est absent
- **THEN** l'installateur démarre normalement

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
