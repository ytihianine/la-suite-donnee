# Design

## Context

La motivation est décrite dans proposal.md (section Why) et les exigences dans `specs/installer/spec.md`. Cette section ne présente que l'état actuel et les contraintes qui orientent l'approche.

**État actuel**

- `install.py` passe deux `--extra-vars` à chaque playbook : `@ansible/vars/install.yaml`, puis un JSON `{"install_step": ...}`. La fonction `run()` affiche chaque commande avant de la lancer. Une valeur passée en ligne de commande serait donc affichée, et visible dans la liste des processus.
- `load_from_yaml()` valide déjà `argocd_repo_url` et `argocd_target_revision` lorsque le mode est `argocd` et que l'étape `app_of_apps` est activée (`bootstraps_app_of_apps`).
- `deploy-argocd.yaml` crée l'Application racine avec `kubernetes.core.k8s`. Si `wait` est activé, il attend ensuite `Synced` et `Healthy`. En cas d'échec, le message ne donne que la commande `kubectl get applications`.
- Toutes les Applications générées par `charts/app-of-apps` utilisent le `repoURL` de l'Application racine : aucune entrée du catalogue ne peut le remplacer. Un seul jeu d'identifiants suffit donc pour toute la suite.
- ArgoCD tourne dans `argocd_namespace`, limité à ce namespace (`--namespace $(KUBERNETES_NAMESPACE)`, sans ClusterRole). Il lit les dépôts dans les Secrets de son namespace qui portent le label `argocd.argoproj.io/secret-type: repository`.
- L'étape `argocd-add-repo` utilise la CLI (`argocd repo add`, après `argocd login --core`). Cette commande crée un Secret de dépôt au nom généré (`repo-<hash>`). Les identifiants sont lus dans `ansible/roles/apps/argocd-add-repo/vars/main.yaml`, un fichier versionné.
- `tests/test_install.py` contient deux tests à adapter :
  - `test_deploy_argocd_builds_root_application_from_install_settings` vérifie que le playbook ne contient qu'une seule définition `kubernetes.core.k8s` ;
  - `ansible_command()` reconstruit la commande exacte lancée pour une étape.

## Goals / Non-Goals

**Goals:**

- Un seul réglage (`argocd_repo_private`) et un seul fichier local suffisent pour passer d'un dépôt public à un dépôt privé, dans les deux sens.
- Le jeton ne quitte le fichier local que pour aller dans le Secret Kubernetes. Il n'apparaît ni dans une commande, ni dans un message d'erreur, ni dans la sortie d'Ansible.
- Une erreur de configuration est signalée avant toute exécution. Une erreur d'accès au dépôt est signalée avec le message d'ArgoCD.

**Non-Goals:**

- Vérifier le jeton auprès du serveur Git avant l'amorçage : un `git ls-remote` exposerait le jeton dans la ligne de commande ou dans l'URL. L'erreur d'ArgoCD, reprise dans le message de l'attente, suffit.
- Détecter un autre Secret de dépôt déclarant la même URL : le cas est traité par la procédure de migration.
- Contrôler les permissions du fichier d'identifiants : la documentation recommande `chmod 600`, comme pour `.become-password`.

## Decisions

### D1. Un booléen explicite plutôt que la présence du fichier

`argocd_repo_private: true | false`, `false` si le champ est absent ou vide. On aurait pu déduire la visibilité de la présence du fichier d'identifiants. Mais un fichier oublié ferait alors basculer le dépôt en public sans prévenir, et l'erreur n'apparaîtrait qu'à la fin de l'attente. Avec un booléen, l'installateur peut refuser de démarrer et nommer le fichier manquant.

La valeur doit être un vrai booléen YAML : une chaîne comme `"oui"` est refusée. Le filtre Ansible `bool` la convertirait en `false` sans prévenir. Cette vérification s'applique dans tous les modes, car elle ne coûte rien. Les identifiants, eux, ne sont vérifiés que lorsque l'App of Apps est amorcée.

### D2. Fichier `.argocd-repo-credentials.yaml` avec `username` et `token`

```yaml
username: mon-utilisateur
token: github_pat_xxx
```

- **Emplacement** : à la racine du projet, ignoré par Git (`.gitignore`) et exclu du contexte de build Docker (`.dockerignore`), sur le modèle de `.become-password`.
- **Clé `token` plutôt que `password`** : le nom indique qu'il faut un jeton d'accès. GitHub refuse les mots de passe en HTTPS. Le playbook écrit ce jeton dans le champ `password` du Secret ArgoCD.
- **Alternatives écartées** :
  - variables d'environnement, à redéfinir à chaque session ;
  - saisie interactive, qui empêche une exécution sans surveillance ;
  - Ansible Vault, qui ajoute un mot de passe à gérer pour un seul secret.

### D3. Validation dans `load_from_yaml()`, sans jamais afficher le contenu du fichier

`install.py` définit une constante `REPO_CREDENTIALS_FILE`, que les tests peuvent remplacer. Lorsque `bootstraps_app_of_apps` est vrai et le dépôt privé, l'installateur vérifie, dans l'ordre :

1. que l'URL commence par `https://`, sans tenir compte de la casse ;
2. que le fichier existe ;
3. que son contenu est un mapping YAML ;
4. que `username` et `token` sont non vides après `str().strip()`.

Chaque erreur lève une `ValueError` qui nomme le fichier ou le champ.

Une `yaml.YAMLError` est rattrapée et remplacée par un message qui ne donne que le nom du fichier, et la ligne si elle est connue. Le message d'origine de PyYAML cite la ligne fautive, qui peut contenir le jeton.

`InstallOptions` reçoit trois champs facultatifs : `repo_url`, `target_revision` et `repo_private`. Le récapitulatif peut ainsi afficher le dépôt, la révision et la visibilité. Ces champs ont une valeur par défaut, pour que les tests qui construisent `InstallOptions(steps=..., deployment_method=...)` restent valides.

### D4. Le playbook lit le fichier lui-même ; seul le chemin transite

`install.py` ajoute `argocd_repo_credentials_file`, le chemin absolu du fichier, au JSON des `--extra-vars`, pour toutes les étapes. C'est un chemin, pas un secret : il peut être affiché.

Dans `deploy-argocd.yaml`, lorsque `argocd_repo_private | default(false) | bool` est vrai, une tâche `include_vars` charge le fichier sous le nom `argocd_repo_credentials`, avec `no_log: true`. Le nom `argocd_repo_credentials` isole les clés `username` et `token` des autres variables.

Alternatives écartées :

- **`--extra-vars @.argocd-repo-credentials.yaml`** : les clés `username` et `token` deviendraient des variables globales, trop génériques.
- **Calculer le chemin dans le playbook** à partir de `playbook_dir` : le nom du fichier serait défini à deux endroits.

### D5. Secret de dépôt déclaratif à nom fixe, créé avant l'Application racine

Deux tâches sont ajoutées avant « Create or update the root Application » :

- **Dépôt privé** : `kubernetes.core.k8s`, `state: present`, avec `no_log: true`.
  - Secret `{{ install_step.release_name }}-repo` (`app-of-apps-repo`) dans `argocd_namespace`.
  - Labels : `argocd.argoproj.io/secret-type: repository` et `app.kubernetes.io/managed-by: la-suite-donnee-installer`.
  - `stringData` : `type: git`, `url: argocd_repo_url`, `username` et `password` (le jeton).
- **Dépôt public** : `kubernetes.core.k8s`, `state: absent`, sur le même nom.

Choix et alternatives :

- **Nom fixe** : relancer l'installateur met à jour le Secret au lieu d'en créer un second. En mode public, la suppression ne vise que ce nom : un dépôt enregistré par `argocd repo add`, au nom `repo-<hash>`, n'est jamais touché.
- **Secret plutôt que CLI** : un Secret déclaratif ne dépend pas de la CLI ni d'une session `argocd login`. Il est idempotent avec `kubernetes.core.k8s`, et son contenu ne passe pas en ligne de commande. La CLI (`argocd repo add --upsert`) mettrait le jeton dans les arguments du processus.
- **Mode de mise à jour** : le mode par défaut du module (patch) est conservé. Avec `apply: true`, le Secret porterait une annotation `last-applied-configuration` qui recopierait le jeton en clair dans ses métadonnées.
- **Secret `repository` plutôt que `repo-creds`** : un modèle d'identifiants (`repo-creds`) s'applique à toutes les URL qui commencent par un préfixe donné. Il n'y a qu'un dépôt : l'entrée `repository`, liée à une URL exacte, est plus simple et ne déborde pas sur d'autres dépôts.
- **Ordre** : créé avant l'Application racine, le Secret existe dès la première comparaison d'ArgoCD. Il n'y a donc pas d'erreur `authentication required` transitoire.

### D6. Message d'échec de l'attente enrichi par les conditions de l'Application racine

Dans le `rescue` de l'attente, le message reprend les `message` de `application.resources[0].status.conditions`, s'il y en a. Il conserve la commande `kubectl get applications`.

Lorsqu'ArgoCD ne peut pas lire le dépôt, l'Application racine porte une condition `ComparisonError`, par exemple `authentication required` ou `repository not found`. Ces messages ne contiennent pas le jeton : il n'est pas dans l'URL, et ArgoCD le transmet à Git séparément. Si le dépôt est privé, le message invite aussi à vérifier `.argocd-repo-credentials.yaml`.

### D7. Suppression complète de `argocd-add-repo`

Sont supprimés :

- l'étape d'`install.yaml` ;
- `ansible/playbooks/argocd-add-repo.yaml` ;
- `ansible/roles/apps/argocd-add-repo/` ;
- la cible `make deploy-argocd-add-repo` ;
- les mentions dans `readme.md` et `AGENTS.md`.

Conserver l'étape laisserait deux mécanismes concurrents pour la même URL, et un fichier versionné prévu pour des identifiants en clair. `test_configured_steps_reference_existing_paths` garantit qu'aucune étape ne référence encore le playbook supprimé.

## Risks / Trade-offs

- **[Deux Secrets de dépôt pour la même URL]** Un fork qui a enregistré son dépôt avec `argocd-add-repo` garde un Secret `repo-<hash>`. ArgoCD n'en utilise qu'un, sans garantie sur lequel. → La procédure de migration fait supprimer l'ancien Secret avant de relancer l'installateur. Le README donne la commande pour lister les Secrets de dépôt.
- **[`no_log` masque aussi les erreurs utiles]** Si la création du Secret échoue, par exemple faute de droits, Ansible n'affiche que « output has been hidden ». → Les tâches portent un `name` explicite. Le README indique la permission requise : créer des Secrets dans `argocd_namespace`.
- **[Le Secret n'est pas dans Git]** L'App of Apps ne recrée pas le Secret s'il est supprimé à la main. → C'est voulu : le jeton ne doit pas être versionné. Relancer l'installateur avec la seule étape `app-of-apps` activée recrée le Secret.
- **[Jeton expiré]** Un jeton GitHub à durée limitée expire, et la synchronisation s'arrête sans que l'installateur soit relancé. → Le README explique comment renouveler le jeton : mettre à jour le fichier, puis relancer l'étape `app-of-apps`. Le message d'échec de l'attente reprend l'erreur d'ArgoCD.
- **[Jeton en clair sur le disque local]** → Le fichier est ignoré par Git et exclu du contexte Docker. Le README recommande `chmod 600` et un jeton en lecture seule limité au dépôt : jeton GitHub *fine-grained* avec `Contents: Read-only`, ou *deploy token* GitLab avec `read_repository`.

## Migration Plan

1. **Dépôt public (cas par défaut)** : aucune action. `argocd_repo_private` est absent et vaut `false`. Au premier passage, l'étape `app-of-apps` tente de supprimer un Secret `app-of-apps-repo` qui n'existe pas : c'est sans effet.
2. **Dépôt privé, nouvelle installation** :
   - créer un jeton en lecture seule et écrire `.argocd-repo-credentials.yaml` ;
   - renseigner `argocd_repo_private: true` et une URL `https://` ;
   - lancer l'installateur.
3. **Dépôt privé déjà enregistré par `argocd-add-repo`** :
   - lister les Secrets de dépôt : `kubectl get secret -n <argocd_namespace> -l argocd.argoproj.io/secret-type=repository` ;
   - supprimer celui qui déclare `argocd_repo_url` (`argocd repo rm <url>` ou `kubectl delete secret`) ;
   - appliquer l'étape 2 en n'activant que l'étape `app-of-apps`.

   Entre la suppression et la relance, ArgoCD ne peut plus lire le dépôt. Les workloads continuent de tourner : seule la synchronisation est suspendue.
4. **Retour arrière** : repasser `argocd_repo_private` à `false` et relancer l'étape `app-of-apps` supprime le Secret `app-of-apps-repo`. Si le dépôt est réellement privé, réenregistrer le dépôt à la main avec `argocd repo add`.
