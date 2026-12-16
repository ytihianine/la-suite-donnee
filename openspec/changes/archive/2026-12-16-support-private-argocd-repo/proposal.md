# Proposal : permettre à ArgoCD de lire un dépôt de déploiement privé

## Why

Le README demande de créer un dépôt Git **privé** pour héberger sa Suite Donnée, et ce dépôt contient les secrets des charts, poussés dans Git en mode `argocd`. Pourtant, l'amorçage de l'App of Apps suppose qu'ArgoCD lit `argocd_repo_url` sans identifiants. La seule solution actuelle, l'étape `argocd-add-repo`, a trois défauts :

- elle stocke le nom d'utilisateur et le mot de passe en clair dans un fichier versionné (`ansible/roles/apps/argocd-add-repo/vars/main.yaml`) ;
- elle passe toujours `--username` et `--password` à `argocd repo add`, même pour un dépôt public ;
- elle est indépendante d'`argocd_repo_url` : rien ne garantit que le dépôt enregistré est celui que lit l'App of Apps.

Il faut pouvoir choisir dans `install.yaml` entre un dépôt public et un dépôt privé, sans jamais versionner d'identifiants.

## What Changes

- **Nouveau champ `argocd_repo_private`** dans `ansible/vars/install.yaml`, `false` par défaut. Absent, il vaut `false` : les configurations existantes gardent leur comportement (dépôt public).
- **Identifiants dans un fichier local ignoré par Git.** Pour un dépôt privé, l'installateur lit un nom d'utilisateur et un jeton d'accès dans `.argocd-repo-credentials.yaml`, à la racine du projet, comme pour `.become-password`. Le jeton n'apparaît ni dans un fichier versionné, ni dans la sortie de l'installateur.
- **Accès HTTPS par jeton uniquement.** Un dépôt privé doit avoir une URL `https://`. Les clés SSH ne sont pas prises en charge.
- **Validation avant toute exécution.** En mode `argocd`, avec l'étape `app-of-apps` activée et `argocd_repo_private: true`, l'installateur refuse de démarrer si le fichier d'identifiants est absent ou incomplet, ou si l'URL n'est pas en `https://`.
- **Enregistrement déclaratif du dépôt.** L'étape `app-of-apps` crée ou met à jour un Secret de dépôt ArgoCD pour `argocd_repo_url` avant l'Application racine. Ce Secret sert aussi à toutes les Applications générées, qui lisent le même dépôt. Si le dépôt est public, l'étape supprime ce Secret s'il existe. Pour changer de jeton, il suffit de relancer l'installateur.
- **Diagnostic d'accès.** Si l'attente de l'App of Apps échoue, le message de l'installateur reprend l'erreur qu'ArgoCD signale sur l'Application racine, par exemple un échec d'authentification.
- **Récapitulatif.** En mode `argocd`, le récapitulatif affiche le dépôt, la révision suivie et la visibilité (public ou privé).
- **BREAKING** : suppression de l'étape `argocd-add-repo`, de son playbook, de son rôle et de la cible `make deploy-argocd-add-repo`. Les dépôts déjà enregistrés par cette étape restent dans ArgoCD. La documentation explique comment retirer l'ancienne entrée lors du passage au nouveau mécanisme.
- **Documentation** : README et AGENTS.md (champ `argocd_repo_private`, format du fichier d'identifiants, jeton à créer pour GitHub et GitLab, migration).

Hors périmètre :

- **Authentification SSH** et GitHub App.
- **Autres dépôts privés** (dépôts Helm privés, plusieurs dépôts Git) : les dépendances des charts viennent toutes de dépôts Helm publics.
- **Certificats** : autorité de certification privée ou serveur Git auto-hébergé en HTTPS non standard.
- **Gestion des Secrets par ArgoCD** : le Secret du dépôt est créé par l'installateur et n'est pas versionné dans Git.
- **CLI ArgoCD** : l'étape `argocd-cli` est conservée, même si aucune étape n'en dépend plus.

## Capabilities

### New Capabilities

_Aucune._

### Modified Capabilities

- `installer` :
  - nouvelles exigences sur la visibilité du dépôt de déploiement, la validation des identifiants et l'enregistrement du dépôt dans ArgoCD par l'étape `app_of_apps` ;
  - l'exigence « Attente de l'App of Apps » reprend l'erreur d'ArgoCD dans le message d'échec ;
  - l'exigence « Récapitulatif avant confirmation » affiche le dépôt, la révision et la visibilité.

## Impact

- **Modifiés** :
  - `install.py` : validation et chemin du fichier d'identifiants transmis aux playbooks ;
  - `ansible/vars/install.yaml` : champ `argocd_repo_private`, étape `argocd-add-repo` retirée ;
  - `ansible/playbooks/deploy-argocd.yaml` : Secret de dépôt et message d'échec de l'attente ;
  - `.gitignore`, `Makefile`, `tests/test_install.py`, `readme.md`, `AGENTS.md`.
- **Supprimés** : `ansible/playbooks/argocd-add-repo.yaml` et `ansible/roles/apps/argocd-add-repo/`.
- **Inchangés** : le chart `charts/app-of-apps`, les charts applicatifs, le mode `helm` et le rôle `argocd`.
- **Cluster** : un Secret `app-of-apps-repo`, portant le label `argocd.argoproj.io/secret-type: repository`, est créé dans `argocd_namespace` lorsque le dépôt est privé. L'utilisateur qui lance l'installateur doit pouvoir créer des Secrets dans ce namespace. C'est déjà le cas lorsqu'il y installe ArgoCD.
- **Forks** : un fork qui utilisait `argocd-add-repo` renseigne `argocd_repo_private: true`, crée le fichier d'identifiants et retire l'ancien dépôt enregistré.
