# Design

## Context

La motivation est décrite dans proposal.md (section Why). Cette section ne présente que l'état actuel et les contraintes qui orientent l'approche.

**État actuel**

- ArgoCD est installé dans un seul namespace par le rôle `ansible/roles/apps/argocd` : `createClusterRoles: false`, `crds.install: false` (les CRD sont fournies par un administrateur), et `applicationSet.replicas: 0`, donc pas d'ApplicationSet.
- Dans la configuration de référence, ArgoCD et les applications partagent le même namespace (`user-ytihianine`). Le rôle, lui, cible `ytihianine` et ignore `argocd_namespace`.
- `install.py` choisit le playbook `deploy-{deployment_method}.yaml` pour chaque étape sans `playbook`. En mode `argocd`, `deploy-argocd.yaml` applique le `manifest.yaml` de l'étape, puis attend au plus 5 minutes (60 × 5 s) que l'Application soit `Healthy` et `Synced`.
- Les noms d'Application sont égaux aux `release_name` d'`install.yaml`, ce que vérifie `tests/test_install.py`. Ce couplage compte, car les noms de ressources dérivent du nom de release. Les clusters CNPG fixent leur nom par `fullnameOverride` (`db-config-prod`), et Airflow et Superset s'y connectent par `db-config-prod-rw`.
- Les charts CNPG et legacy d'une même base partagent le même nom d'Application (`db-config-prod`, `db-data-prod`) et ne doivent jamais être activés ensemble.
- Les charts applicatifs sont déjà adaptés à ArgoCD : hooks ArgoCD pour les jobs d'Airflow (`useHelmHooks: false`) et pour l'initialisation de Superset.

**Contrainte d'outillage**

- `check-yaml` (pre-commit) et `yamllint` (CI) analysent tous les fichiers YAML. Aucun template existant n'utilise d'expression Go ; le nouveau chart sera le premier.
- Vérifié avec yamllint 1.38 : un template Go fait échouer les deux outils.
- La clé `ignores:` de `.yamllint.yaml` n'est pas reconnue par yamllint (seule `ignore:` l'est), et yamllint l'ignore sans erreur.

## Goals / Non-Goals

**Goals:**
- Une seule Application amorcée à la main ; tout le reste est piloté par un `git push`.
- Une seule déclaration du dépôt, de la révision et des namespaces, au lieu de dix.
- Une migration en place d'un déploiement existant, sans recréer les workloads ni toucher aux données.
- Des charts applicatifs strictement inchangés, toujours déployables avec Helm seul.

**Non-Goals:**
- Changer le mode `helm`. Il garde son fonctionnement actuel, étape par étape ; seule l'étape `app-of-apps` y est ignorée.
- Supprimer automatiquement les ressources d'une application désactivée.
- Lier les versions : épingler la version du chart ArgoCD et versionner l'App of Apps indépendamment du dépôt ne font pas partie de ce changement.

## Decisions

### D1. Un chart Helm dédié qui génère les Applications

`charts/app-of-apps` ne déclare aucune dépendance. Son template parcourt le catalogue `apps` et produit une Application par entrée activée.

```
 installateur (mode argocd)                       Git (révision suivie)
 --------------------------                       ---------------------
 install.yaml ---> Application racine "app-of-apps"   charts/app-of-apps/
   argocd_repo_url        |  paramètres :             values.yaml      (défauts)
   argocd_target_revision |   repoURL, targetRevision, values-prod.yaml (catalogue)
   app_namespace          |   destination.namespace    templates/
                          v
          +---------------+----------------+-------------------+
          v               v                v                   v
   db-config-prod    db-data-prod      superset             airflow      ...
   (vague 0)         (vague 0)         (vague 1)            (vague 1)
          |               |                |                   |
          v               v                v                   v
   charts/postgres/  charts/postgres/  charts/superset     charts/airflow
   config            data              (charts parapluie inchangés)
```

Alternatives écartées :
- **Répertoire de manifests statiques** (app of apps sans Helm) : le dépôt et le namespace resteraient répétés dans chaque fichier.
- **ApplicationSet** : le contrôleur est désactivé et son installation demande un administrateur.
- **Chart parapluie qui embarque les charts applicatifs en dépendances** : on obtiendrait une seule release, impossible de tester un chart isolément, et un échec bloquerait tout. C'est contraire à l'exigence de garder des charts séparés.
- **Kustomize** : un outil de plus dans un projet centré sur Helm.

### D2. L'identité de déploiement vient d'`install.yaml`

`install.yaml` contient déjà `app_namespace` et `argocd_namespace`, et reçoit en plus `argocd_repo_url` et `argocd_target_revision`. L'installateur transmet ces valeurs au chart racine sous forme de `helm.parameters` de l'Application racine, avec `forceString: true` pour qu'une révision comme `1.0` reste une chaîne.

Le partage des rôles est le suivant :
- `install.yaml` décrit **où** déployer : namespace, dépôt, révision. Une modification de ces valeurs demande de relancer l'installateur.
- Le catalogue décrit **quoi** déployer : applications, vagues, fichiers injectés. Une modification se fait par un `git push`.

Le cas courant de test d'une branche passe par la `targetRevision` propre à une entrée du catalogue, donc par Git.

Alternatives écartées :
- **Identité dans `values-prod.yaml` du chart racine et manifest racine statique** : le dépôt serait déclaré dans deux fichiers.
- **`helm.valuesObject`** : il demande une version d'ArgoCD récente, or le chart ArgoCD installé n'est pas épinglé.

### D3. Format du catalogue

Le catalogue est une map dont les clés sont les noms des étapes d'`install.yaml`. Les forks peuvent ainsi surcharger une seule entrée par fusion de values, ce que Helm fait pour les maps et pas pour les listes.

`values.yaml` porte les défauts (`targetRevision: main`, `destination.server`, `project: default`, `syncPolicy`, `apps: {}`). Le catalogue entier vit dans `values-prod.yaml`, comme pour les autres charts. L'installateur peut donc lire la liste des applications activées dans ce seul fichier.

Exemple d'entrée :

```yaml
apps:
  superset:
    enabled: true
    path: charts/superset          # chemin du chart applicatif dans le dépôt
    syncWave: 1                    # 0 par défaut
    # name: superset               # par défaut : la clé ; = release_name d'install.yaml
    # targetRevision: feat-x       # par défaut : la révision globale
    # valueFiles: [values-prod.yaml]
    fileParameters:
      - name: superset.configOverrides.config_override
        path: superset_config_override.py   # relatif au chart applicatif
```

Catalogue livré : il reprend les activations actuelles d'`install.yaml`.

| Vague | Entrées | Activées par défaut |
|---|---|---|
| -1 | `cnpg-operator` | non : il demande des droits cluster-admin et reste présent pour l'alignement avec `install.yaml` |
| 0 | `renovatebot`, `db-config`, `db-data`, `legacy-db-config`, `legacy-db-data` | `db-config`, `db-data` |
| 1 | `superset`, `airflow`, `polaris` | `superset`, `airflow` |
| 2 | `trino` (lit le catalogue Iceberg de Polaris) | non |

Les entrées `legacy-*` gardent les noms `db-config-prod` et `db-data-prod`. Le template refuse, avec `fail`, deux entrées activées portant le même nom. Il exige aussi `repoURL` et `destination.namespace` avec `required`.

### D4. Ordre : vagues, santé des Applications et nouvelles tentatives

Chaque Application générée porte l'annotation `argocd.argoproj.io/sync-wave`. Depuis la version 1.8, ArgoCD n'évalue plus la santé des ressources `argoproj.io/Application` : sans configuration supplémentaire, une vague n'attendrait donc pas la précédente.

Le template de values d'ArgoCD ajoute dans `configs.cm` la personnalisation `resource.customizations.health.argoproj.io_Application`. C'est le script Lua documenté par ArgoCD, qui reprend `status.health` de l'Application.

En filet de sécurité, chaque Application générée a un `syncPolicy.retry` (5 tentatives, 10 s puis délai doublé, au plus 3 min). En effet, ArgoCD ne relance pas de lui-même une synchronisation automatique en échec pour un même commit.

Alternatives écartées :
- **Attente Ansible application par application** : c'est l'ancien modèle, qui ne tient plus quand Git pilote.
- **Retry seul** : on obtiendrait un état final cohérent, mais sans ordre et avec des échecs bruyants.
- **Vagues sans évaluation de santé** : elles n'auraient aucun effet.

### D5. Aucun finalizer de suppression en cascade

Ni l'Application racine ni les Applications générées ne portent `resources-finalizer.argocd.argoproj.io`. C'est déjà le comportement des `manifest.yaml` actuels.

Désactiver une entrée supprime son Application (`prune` de la racine), mais ses ressources restent en place. Pour supprimer volontairement ces ressources, il faut une action explicite, documentée dans le README.

Alternative écartée : un finalizer par défaut avec une exception pour les bases. Une simple faute de frappe dans le catalogue pourrait alors supprimer des données.

### D6. Trois types d'étape dans l'installateur

`install.py` déduit le type d'une étape de sa clé (`playbook`, `chart` ou `app_of_apps`) et refuse au chargement une étape sans type ou avec plusieurs types. L'aiguillage reste celui des playbooks `deploy-*.yaml` :

| Type | Mode `helm` | Mode `argocd` |
|---|---|---|
| `playbook` | lance le playbook | lance le playbook |
| `chart` | `deploy-helm.yaml` | ignorée, « gérée par l'App of Apps » |
| `app_of_apps` | ignorée, « mode argocd uniquement » | `deploy-argocd.yaml` |

La validation au chargement vérifie aussi `argocd_repo_url` et `argocd_target_revision` lorsque le mode est `argocd` et l'étape `app_of_apps` activée.

Le récapitulatif lit `<app_of_apps>/values-prod.yaml` pour lister les applications activées.

Alternatives écartées :
- **Champ générique `deployment_method` par étape** : il faudrait l'ajouter à chaque étape de chart, et l'intention serait moins lisible.
- **Deux listes d'étapes, une par mode** : cela demanderait une restructuration plus lourde d'`install.yaml`.

### D7. L'Application racine est construite par `deploy-argocd.yaml`

Le playbook décrit l'Application racine directement en YAML (`kubernetes.core.k8s` avec `definition`), à partir des variables d'`install.yaml` :
- **Nom** : le `release_name` de l'étape (`app-of-apps`).
- **Namespace** : `argocd_namespace`, où ArgoCD surveille les Applications. Le chart racine est déployé dans ce même namespace (`destination.namespace`), car les Applications générées doivent y vivre.
- **Synchronisation** : automatique, avec `prune` et `selfHeal`.

L'attente utilise un `wait_timeout` en secondes (600 par défaut, 1800 pour l'étape livrée), découpé en tentatives de 10 s. Une fois l'évaluation de santé active (D4), l'Application racine n'est `Healthy` que quand toutes ses Applications le sont. Une seule attente couvre donc toute la suite.

Le chemin fondé sur la clé `manifest` est retiré. `deploy-manifest.yaml` reste disponible pour les étapes personnalisées.

### D8. Garde-fous par les tests et la CI

- **Tests pytest d'alignement** entre le catalogue et les étapes de chart d'`install.yaml` : mêmes clés, `path` égal à `chart`, `name` égal à `release_name`, `fileParameters` équivalents aux `file_values` (chemins relatifs au chart d'un côté, à la racine du dépôt de l'autre).
- **Test de rendu du chart racine** par `helm template`, ignoré si Helm est absent : applications activées seules, noms, vagues, absence de finalizer, `fileParameters`, échecs attendus.
- **CI** : `scripts/helm-lint.sh` et `scripts/helm-template.sh` ajoutent `charts/app-of-apps`, en fournissant `repoURL` et `destination.namespace` par `--set`.
- **Linters YAML** : `charts/app-of-apps/templates/` est exclu de `check-yaml` et de `yamllint` (avec la clé `ignore`, corrigée). L'exclusion est limitée à ce répertoire pour que les templates en YAML pur des autres charts restent vérifiés ; `helm lint` couvre les templates exclus.

### D9. Namespace d'ArgoCD

Le rôle déploie dans `{{ argocd_namespace | default(k8s.namespace) }}`. Lancé par l'installateur, il suit `install.yaml` ; lancé par `make deploy-argocd`, il garde la variable du rôle.

## Risks / Trade-offs

- **ArgoCD non mis à jour** : les vagues n'attendent pas, et l'attente de l'installateur se termine trop tôt. → La migration met ArgoCD à jour en premier ; le `retry` absorbe les échecs dus à l'ordre.
- **Le self-heal annule les modifications manuelles d'une Application**, par exemple un changement de révision pour un test. → On teste par la `targetRevision` d'une entrée (via Git) ou en mode `helm` dans un autre namespace (README).
- **Un test en mode `helm` dans le namespace géré par ArgoCD entre en collision** avec les ressources existantes, puisque les noms de release sont les mêmes. → Le README impose un autre `app_namespace` pour les tests, ou la désactivation préalable de l'application dans le catalogue.
- **Les workloads d'une application désactivée deviennent orphelins.** → Procédure de nettoyage documentée ; réactiver l'entrée les reprend.
- **Une erreur de rendu du chart racine** (doublon, `repoURL` manquant) bloque toute mise à jour. → Le rendu en CI l'intercepte avant la fusion. Côté ArgoCD, elle produit une `ComparisonError` sans aucune suppression.
- **La correction du namespace pourrait installer un second ArgoCD** si l'ArgoCD réel tourne ailleurs que dans `argocd_namespace`. → La première étape de la migration vérifie où tourne ArgoCD.
- **L'ArgoCD d'un seul namespace pourrait ne pas avoir le droit de gérer des `applications.argoproj.io`.** Il gère déjà toutes les ressources de son namespace, ce droit devrait donc être couvert. → À vérifier pendant la migration ; sinon, retour arrière.
- **L'Application racine n'est pas un fichier versionné.** → Ses entrées sont dans `install.yaml`, qui est versionné, et relancer l'installateur la reconstruit.
- **Les secrets restent dans Git en mode `argocd`.** → Ce point est hors périmètre et le comportement est inchangé ; il fera l'objet d'un changement dédié.

## Migration Plan

Pour un déploiement existant, dont les Applications ont été créées par l'ancien installateur :

1. **Préparer.** Fusionner le changement dans la branche suivie. Renseigner `argocd_repo_url` et `argocd_target_revision`. Vérifier que le catalogue active exactement les applications déjà déployées. Une Application existante absente du catalogue n'est ni modifiée ni supprimée, mais reste hors de l'App of Apps.
2. **Localiser ArgoCD.** Avec `helm list -n <namespace>`, vérifier où tourne ArgoCD, puis aligner `argocd_namespace`.
3. **Mettre ArgoCD à jour.** N'activer que l'étape `argocd` et lancer l'installateur. Cela ajoute l'évaluation de santé des Applications.
4. **Amorcer l'App of Apps.** N'activer que l'étape `app-of-apps` (les étapes `argocd-cli` et `argocd-add-repo` ont déjà été faites) et lancer l'installateur en mode `argocd`.
5. **Vérifier.**
   - `kubectl get applications -n <namespace>` : mêmes noms, toutes `Synced` et `Healthy`, et l'Application racine `Healthy`.
   - L'âge des pods est inchangé.
6. **Vérifier le pilotage par Git.** Activer une application non critique dans le catalogue et pousser : son Application apparaît. La désactiver et pousser : son Application disparaît et ses ressources restent. Nettoyer ensuite ces ressources.

**Retour arrière.** `kubectl delete application app-of-apps -n <namespace>`. Faute de finalizer, les Applications générées et leurs workloads restent en place et continuent de se synchroniser. On peut ensuite revenir au commit précédent. Ni la migration ni le retour arrière ne suppriment de ressources.

## Open Questions

- Les réglages fins (nombre et délais du `retry`, `wait_timeout` de l'étape livrée) seront ajustés après une première installation complète. Ils ne changent ni les specs ni le découpage des tâches.
