# Proposal : nommer l'App of Apps `la-suite-donnees`

## Why

Dans ArgoCD, l'Application racine s'appelle `app-of-apps`. Ce nom décrit le mécanisme et non ce qui est déployé : l'utilisateur doit y reconnaître la Suite Donnée. Le commit `0bea0fe` a renommé le chart racine en `la-suite-données`, mais l'Application racine porte toujours un autre nom. De plus, ce nom contient un accent, alors que Helm demande des noms de chart en minuscules ASCII, chiffres et tirets.

## What Changes

- **Application racine nommée `la-suite-donnees`.** Le `release_name` de l'étape `app-of-apps` d'`ansible/vars/install.yaml` passe de `app-of-apps` à `la-suite-donnees`. C'est le nom de l'Application racine dans ArgoCD, dans l'interface comme pour la CLI `argocd` et pour `kubectl`.
- **Chart racine nommé `la-suite-donnees`.** Le `name` de `charts/app-of-apps/Chart.yaml` perd son accent. Un test vérifie que ce nom est identique au `release_name` de l'étape `app-of-apps`.
- **Secret du dépôt privé renommé.** Le nom du Secret des identifiants d'un dépôt privé est dérivé du nom de la racine : il devient `la-suite-donnees-repo`.
- **BREAKING : un déploiement existant doit être migré.** Il a une racine `app-of-apps`. Relancer l'installateur sans précaution créerait une seconde racine qui génère les mêmes Applications. Les deux racines se disputeraient alors ces Applications, et supprimer l'ancienne en cascade pourrait supprimer des applications et leurs données.
- **Garde-fou dans l'installateur.** Avant toute modification du cluster, l'étape `app-of-apps` refuse de continuer si une autre Application de `argocd_namespace` déploie déjà le chart de l'App of Apps. Son message nomme cette Application et renvoie à la procédure de migration.
- **Procédure de migration documentée.** Supprimer l'ancienne racine sans cascade, relancer l'étape `app-of-apps`, puis supprimer l'ancien Secret `app-of-apps-repo` si le dépôt est privé. Les Applications générées sont reprises en place, sans recréer de pods.
- **Documentation** : README (toutes les commandes qui nomment la racine ou le Secret, nouvelle section de migration), commentaires d'`install.yaml`, AGENTS.md.

Hors périmètre :

- **Répertoire `charts/app-of-apps`**, nom de l'étape `app-of-apps` et clé de type `app_of_apps` : ils ne changent pas. Les scripts de CI, les linters et les chemins des tests restent les mêmes.
- **Applications générées** : leurs noms ne changent pas (`db-config-prod`, `superset`, etc.).
- **Migration automatique** : l'installateur ne supprime ni l'ancienne racine ni l'ancien Secret. Il refuse seulement de créer une seconde racine.

## Capabilities

### New Capabilities

_Aucune._

### Modified Capabilities

- `installer` :
  - nouvelle exigence : nom de l'Application racine livrée (`la-suite-donnees`) et nom du Secret des identifiants, dérivé de ce nom ;
  - nouvelle exigence : refus de créer une seconde Application racine pour le même chart d'App of Apps.
- `app-of-apps` :
  - nouvelle exigence : nom du chart racine, identique à celui de l'Application racine ;
  - les exigences « Suppression en cascade depuis l'App of Apps » et « Suppression sans cascade » nomment la racine `la-suite-donnees` dans leurs scénarios.

## Impact

- **Modifiés** :
  - `charts/app-of-apps/Chart.yaml` : `name: la-suite-donnees` ;
  - `ansible/vars/install.yaml` : `release_name: la-suite-donnees` ;
  - `ansible/playbooks/deploy-argocd.yaml` : garde-fou contre une seconde racine, en première tâche ;
  - `tests/test_install.py`, `tests/test_app_of_apps.py` : garde-fou, alignement du nom du chart et du nom de la racine, nom de release dans les fixtures ;
  - `readme.md`, `AGENTS.md`.
- **Inchangés** : `install.py`, le template et le catalogue de `charts/app-of-apps`, les charts applicatifs, `scripts/helm-lint.sh`, `scripts/helm-template.sh`, la configuration des linters.
- **Cluster** : un déploiement existant passe par la procédure de migration. Pendant celle-ci, aucune racine n'applique le catalogue. Les Applications générées continuent de se synchroniser.
- **Données** : la migration ne supprime aucune ressource si l'ordre est respecté. Le garde-fou empêche de créer la nouvelle racine tant que l'ancienne existe.
- **Version** : changement incompatible pour les déploiements existants, à publier comme version majeure.
