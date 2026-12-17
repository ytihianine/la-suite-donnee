# Design

## Context

La motivation est dans proposal.md (section Why), les exigences dans `specs/installer` et `specs/app-of-apps`. Cette section ne présente que l'état actuel et les contraintes qui orientent l'approche.

**État actuel**

- `ansible/playbooks/deploy-argocd.yaml` nomme déjà tout à partir de l'étape : l'Application racine s'appelle `install_step.release_name`, le Secret des identifiants `{{ install_step.release_name }}-repo`, et l'attente puis le message d'échec lisent ce même nom. Ni le playbook, ni `install.py`, ni le template du chart n'écrivent `app-of-apps` en dur.
- `ansible/vars/install.yaml` livre l'étape `app-of-apps` avec `release_name: app-of-apps`.
- `charts/app-of-apps/Chart.yaml` déclare `name: la-suite-données` depuis le commit `0bea0fe`. Le template n'utilise pas `.Chart.Name`, et ArgoCD prend le nom de l'Application comme nom de release Helm : le nom du chart n'a aucun effet sur le rendu. `helm lint` 3.17 accepte l'accent, mais les conventions de Helm demandent des minuscules ASCII, des chiffres et des tirets.
- La racine et les Applications générées portent le finalizer de suppression en cascade. Les Applications générées sont des ressources de la racine, synchronisées avec `prune` et `selfHeal`.
- `tests/test_install.py` analyse `deploy-argocd.yaml` de façon statique : ordre des tâches, `no_log`, absence d'`apply`. `tests/test_app_of_apps.py` vérifie déjà l'alignement du catalogue avec les étapes de chart d'`install.yaml`.

**Pourquoi deux racines sont dangereuses**

Si l'installateur crée `la-suite-donnees` alors que `app-of-apps` existe encore, les deux racines rendent les mêmes Applications générées. ArgoCD n'attribue chaque ressource qu'à une seule Application, par un label ou une annotation de suivi selon sa version. Avec `selfHeal`, chaque racine réécrit ce suivi à son profit : les deux racines restent `OutOfSync` et ArgoCD signale des ressources partagées. Si l'on supprime ensuite l'ancienne racine en cascade, ArgoCD supprime les Applications générées qu'elle suit à ce moment-là. Leur propre finalizer supprime alors leurs workloads et leurs PVC. La nouvelle racine recrée les Applications, mais les données sont perdues.

## Goals / Non-Goals

**Goals:**

- Renommer la racine en ne changeant que la configuration livrée. Le playbook dérive déjà tous les noms du `release_name`.
- Rendre impossible, par l'installateur, la coexistence de deux racines pour le même chart.
- Migrer un déploiement existant sans recréer de pods ni perdre de données.

**Non-Goals:**

- Détecter deux racines créées hors de l'installateur dans des namespaces ArgoCD différents.
- Renommer le répertoire `charts/app-of-apps`, l'étape `app-of-apps` ou la clé `app_of_apps` (voir proposal.md, Hors périmètre).

## Decisions

### D1. Le nom vient du seul `release_name`

Seul `release_name` passe à `la-suite-donnees` dans `ansible/vars/install.yaml`. Le playbook, `install.py` et le template ne changent pas pour le renommage. Le nom de l'Application racine, celui du Secret (`la-suite-donnees-repo`), l'attente et les messages suivent.

Alternative écartée : écrire `la-suite-donnees` en dur dans le playbook. Le nom serait défini à deux endroits, et `release_name` n'aurait plus d'effet sur l'étape `app_of_apps`.

### D2. Nom du chart aligné sur la racine, vérifié par un test

`Chart.yaml` déclare `name: la-suite-donnees`. Un test de `tests/test_app_of_apps.py` lit ce nom et le `release_name` de l'étape de type `app_of_apps` d'`install.yaml`. Il vérifie que les deux sont égaux et que le nom respecte `^[a-z0-9]+(-[a-z0-9]+)*$`. En cas d'écart, son message donne les deux valeurs.

Le changement de nom du chart ne modifie pas le rendu : aucune Application générée ne change.

Alternative écartée : vérifier seulement la valeur littérale `la-suite-donnees` dans les deux fichiers. L'égalité suffit pour éviter un nouvel écart comme celui de `0bea0fe`. Le test du nom livré couvre déjà la valeur attendue.

### D3. Garde-fou en tête de `deploy-argocd.yaml`

La première tâche du playbook liste les Applications de `argocd_namespace` (`kubernetes.core.k8s_info`). Une tâche `ansible.builtin.fail` s'arrête si l'une d'elles remplit deux conditions : son `spec.source.path` est le chemin `install_step.app_of_apps`, et son nom diffère de `install_step.release_name`. Le message nomme ces Applications et renvoie à la section de migration du README. La vérification précède le chargement des identifiants et toute écriture dans le cluster.

Le critère porte sur le chemin seul, sans `repoURL`. Ainsi, un changement de dépôt fait en même temps que le renommage ne contourne pas le garde-fou. Aucune Application générée ne pointe vers le chart racine : le test d'alignement impose que les chemins du catalogue soient ceux des étapes de chart. La comparaison ignore une barre oblique finale.

Il n'y a déjà qu'une Suite Donnée par namespace ArgoCD : deux suites y produiraient les mêmes noms d'Applications générées. Le garde-fou ne bloque donc aucun usage existant.

Alternatives écartées :

- Placer la vérification dans `install.py`. La validation d'`install.py` n'accède pas au cluster, alors que le playbook dispose déjà de `kubernetes.core`.
- Faire supprimer l'ancienne racine sans cascade par l'installateur. Une erreur dans le retrait du finalizer ou dans l'ordre des opérations supprimerait tout. Une suppression reste une décision de l'utilisateur, avec la procédure documentée et ses vérifications.
- Laisser coexister les deux racines et documenter seulement la migration. Un oubli dans la procédure mènerait au scénario décrit dans Context.

### D4. Le Secret suit le nom de la racine, l'ancien est supprimé à la main

Le Secret garde le nom dérivé `<release_name>-repo` et devient `la-suite-donnees-repo`. La procédure de migration supprime `app-of-apps-repo` une fois le nouveau Secret créé.

Alternatives écartées :

- Figer le nom `app-of-apps-repo` : il ne correspondrait plus à aucune Application.
- Supprimer automatiquement les autres Secrets de dépôt qui portent le label `app.kubernetes.io/managed-by: la-suite-donnee-installer`. Cela ajouterait une suppression par label à l'installateur pour un seul passage de migration.

### D5. Les Applications générées sont reprises en place

La nouvelle racine rend exactement les mêmes Applications générées que l'ancienne. À sa première synchronisation, seules leurs métadonnées de suivi changent. Leur `spec` ne bouge pas, et leurs workloads restent suivis par leur propre nom (`superset`, `db-config-prod`...) : aucun pod n'est recréé. C'est le même mécanisme que la reprise des Applications des anciens `manifest.yaml`.

### D6. Tests

- `tests/test_install.py` :
  - le garde-fou est la première tâche du playbook, avant `include_vars` et toute tâche `kubernetes.core.k8s` ;
  - l'expression de filtrage est rendue avec Jinja2 sur des listes d'Applications d'exemple : l'ancienne racine `app-of-apps` est détectée, avec ou sans barre oblique finale, mais pas `superset` ni la racine qui porte le `release_name` ;
  - le message cite l'Application trouvée et la section du README.
- `tests/test_app_of_apps.py` : le test de D2. Le nom de release passé à `helm template` devient `la-suite-donnees`, par cohérence et sans effet sur le rendu.

## Risks / Trade-offs

- [Le garde-fou ne voit pas une ancienne racine dont le `spec.source.path` a été modifié à la main] → Cas hors installateur. La procédure de migration fait vérifier la liste des Applications avant de relancer l'étape.
- [Pendant la migration, aucune racine n'applique le catalogue] → La fenêtre se limite à la relance de l'étape. Les Applications générées continuent de se synchroniser depuis Git. La procédure demande de ne pas modifier le catalogue pendant la migration.
- [Retrait du finalizer oublié avant `kubectl delete` de l'ancienne racine] → Suppression de toute la suite. La procédure privilégie `argocd app delete app-of-apps --cascade=false`, qui retire le finalizer lui-même. Elle reprend l'avertissement de la section « Supprimer sans cascade ».
- [Le patch JSON `remove` des finalizers échoue sur une racine sans finalizer, amorcée avant la suppression en cascade] → La procédure utilise un merge patch (`{"metadata":{"finalizers":null}}`), qui réussit dans les deux cas.
- [Dépôt privé : `app-of-apps-repo` oublié] → ArgoCD dispose de deux Secrets pour la même URL et peut lire le dépôt avec un jeton périmé après un renouvellement. La procédure de migration et la section « Renouveler le jeton » indiquent de supprimer l'ancien Secret.
- [Un utilisateur garde `release_name: app-of-apps` dans un `install.yaml` modifié localement] → La racine garde son ancien nom et rien ne change dans le cluster. Le test d'alignement de D2 signale l'écart dans la CI du dépôt.

## Migration Plan

Nouvelle section du README pour un déploiement dont la racine s'appelle `app-of-apps` :

1. **Sauvegarder** les bases, par précaution.
2. **Pousser** cette version sur la révision suivie. Le rendu de l'App of Apps ne change pas.
3. **Supprimer l'ancienne racine sans cascade**, de préférence avec `argocd app delete app-of-apps --cascade=false`. Sinon, retirer son finalizer par un merge patch, puis la supprimer avec `kubectl delete application app-of-apps -n <argocd_namespace>`. Vérifier que `app-of-apps` a disparu et que les Applications générées sont toujours là.
4. **Relancer l'installateur** avec la seule étape `app-of-apps` activée et `release_name: la-suite-donnees`. La racine `la-suite-donnees` est créée avec son finalizer et reprend les Applications générées.
5. **Vérifier** que `la-suite-donnees` est `Synced` et `Healthy` et porte le finalizer, que l'âge des pods n'a pas changé, et qu'aucune Application `app-of-apps` n'existe.
6. **Dépôt privé** : supprimer `app-of-apps-repo` (`kubectl delete secret app-of-apps-repo -n <argocd_namespace>`).

Si l'étape 4 est lancée avant l'étape 3, le garde-fou arrête l'installateur sans rien modifier.

Ce passage remplace aussi l'étape 3 de « Mise à niveau vers la suppression en cascade » pour un déploiement qui n'a pas encore fait cette mise à niveau. La nouvelle racine est créée avec le finalizer.

**Retour arrière** : supprimer `la-suite-donnees` sans cascade, revenir au commit précédent (`release_name: app-of-apps`), puis relancer l'étape `app-of-apps`. Pour un dépôt privé, supprimer ensuite `la-suite-donnees-repo`. L'installateur précédent n'a pas de garde-fou : la suppression sans cascade doit précéder la relance.
