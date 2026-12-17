# La Suite Donnée

La Suite Donnée est un ensemble d'outils qui permettent de faire du traitement de données bout en bout (récolte, traitement, documentation, dataviz ...).
Ce dépôt est un guide d'installation de l'ensemble des outils qui composent la Suite Donnée.

## Table des matières

- [La Suite Donnée](#la-suite-donnée)
  - [Table des matières](#table-des-matières)
  - [Pré-requis](#pré-requis)
  - [Structure](#structure)
  - [Installation du projet](#installation-du-projet)
    - [Initialiser le dépôt](#initialiser-le-dépôt)
    - [Configuration de l'installation](#configuration-de-linstallation)
      - [TL;DR](#tldr)
      - [Configuration de l'environnement](#configuration-de-lenvironnement)
      - [Configuration des applications](#configuration-des-applications)
    - [Exécution de l'installation](#exécution-de-linstallation)
  - [App of Apps](#app-of-apps)
    - [Format du catalogue](#format-du-catalogue)
    - [Activer une application](#activer-une-application)
    - [Ordre de déploiement](#ordre-de-déploiement)
    - [Tester une branche pour une seule application](#tester-une-branche-pour-une-seule-application)
    - [Désactiver une application](#désactiver-une-application)
    - [Supprimer la Suite Donnée](#supprimer-la-suite-donnée)
    - [Supprimer sans cascade](#supprimer-sans-cascade)
  - [Dépôt privé](#dépôt-privé)
    - [Configurer l'accès](#configurer-laccès)
    - [Enregistrement du dépôt dans ArgoCD](#enregistrement-du-dépôt-dans-argocd)
    - [Renouveler le jeton](#renouveler-le-jeton)
    - [Repasser à un dépôt public](#repasser-à-un-dépôt-public)
    - [Migrer depuis `argocd-add-repo`](#migrer-depuis-argocd-add-repo)
  - [Tester un chart sans ArgoCD](#tester-un-chart-sans-argocd)
  - [Migrer un déploiement existant](#migrer-un-déploiement-existant)
  - [Mise à niveau vers la suppression en cascade](#mise-à-niveau-vers-la-suppression-en-cascade)
  - [Mise à niveau vers le nom la-suite-donnees](#mise-à-niveau-vers-le-nom-la-suite-donnees)
  - [Commandes disponibles](#commandes-disponibles)
  - [Guides complémentaires](#guides-complémentaires)

## Pré-requis

- Kubernetes*
- `kubectl`
- `helm` (pour les installations Helm, y compris ArgoCD)
- Docker (pour le build des images personnalisées)
- Python 3.12+
- Node.js 24+ (optionnel, uniquement pour la CI git)
- `make`

*Seul un accès à un namespace est nécessaire. Certaines ressources nécessiteront des droits d'admin du cluster.

## Structure

```
.
├── .github/
│    ├── workflows: workflows github
│    └── skills: skills copilot
├── ansible/        # Playbooks, rôles et variables d'installation
│    ├── playbooks/
│    ├── roles/
│    └── vars/install.yaml
├── charts/         # Charts Helm
│    ├── app-of-apps/   # App of Apps ArgoCD et catalogue des applications
│    └── <application>/ # Charts parapluie applicatifs (superset, airflow, postgres...)
├── images/         # Dockerfile & build des images personnalisées
├── scripts/        # Scripts utilitaires
├── docs/           # Documentation complementaire
└── install.py      # Orchestrateur d'installation interactif
```

## Installation du projet

### Initialiser le dépôt
1. Créer et cloner votre dépôt

* Créez un nouveau dépôt Git privé vide. En mode `argocd`, ArgoCD aura besoin d'un jeton pour le lire (voir [Dépôt privé](#dépôt-privé)).
* Clonez-le sur votre machine puis placez-vous dans le dossier du projet :

```bash
git clone votre_depot/
cd votre_depot/
```

2. Ajouter le dépôt source (upstream)

Ajoutez le dépôt de référence comme dépôt *upstream* :

```bash
git remote add upstream https://github.com/ytihianine/la-suite-donnee.git
# Pour vérifier
git remote -v
```

3. Récupérer le projet

Importez le contenu du dépôt source :

```bash
git pull upstream main
```

4. Publier sur votre dépôt

Envoyez le code sur votre dépôt :

```bash
git push
# cela revient à faire git push origin main
```

5. Mettre à jour ultérieurement

Pour récupérer les dernières modifications du dépôt source :

```bash
git pull upstream main
```

> L'opération met à jour le code du projet sans modifier votre configuration personnelle.  
> Si vous venez de cloner de nouveau votre dépôt, il faudra répéter les étapes à partir de la 2ème



### Configuration de l'installation

#### TL;DR

1. Configurer l'environnement python

```bash
make setup-dev-env
source env/bin/activate
```

2. Configurer les playbooks Ansible

Les playbooks Ansible sont situés dans le dossier `ansible/`.  
Les fichiers `ansible/**/vars/main.yaml` sont à adapter. Ils permettent de configurer les différentes applications (ArgoCD, initialisation de la base de données et de gérer d'autres composants nécessaires à la suite de données).  
Le fichier [install.yaml](ansible/vars/install.yaml) contient les étapes d'exécutions.

3. Choisir la méthode de déploiement et les applications

Dans [install.yaml](ansible/vars/install.yaml), choisissez `deployment_method` :
- `argocd` : l'installateur amorce l'App of Apps, puis ArgoCD déploie depuis Git les applications activées dans le catalogue [values-prod.yaml](charts/app-of-apps/values-prod.yaml). Renseignez `argocd_repo_url` et `argocd_target_revision` avec votre dépôt et sa révision. Si ce dépôt est privé, renseignez aussi `argocd_repo_private: true` et le fichier d'identifiants (voir [Dépôt privé](#dépôt-privé)).
- `helm` : l'installateur installe avec Helm chaque chart dont l'étape est activée dans `install.yaml`.

Chaque application se configure dans son chart, sous `charts/` (values et secrets).

4. Lancer l'installation

En mode `argocd`, poussez d'abord votre configuration sur votre dépôt (`git push`), puis :

```bash
make install-la-suite-donnee
```

#### Configuration de l'environnement

**1. Configurer l'environnement Python**

```bash
make setup-dev-env
source env/bin/activate
```

La commande `make setup-dev-env` exécute `create-py-env`, `install-py-packages`, `install-pre-commit` et `create-repo-credentials`. Cette dernière copie le modèle [.argocd-repo-credentials.example.yaml](.argocd-repo-credentials.example.yaml) en `.argocd-repo-credentials.yaml`, lisible par votre seul utilisateur, s'il n'existe pas encore. Ce fichier n'est utilisé qu'avec un dépôt privé (voir [Dépôt privé](#dépôt-privé)).

**2. Configurer Ansible**

La configuration d'Ansible est disponible dans le fichier [ansible.cfg](ansible.cfg).  
L'option `become_exe` est à ajuster selon votre environnement Unix (exemple ci-dessous).

```bash
# become_exe = sudo.ws
```

#### Configuration des applications

Chaque application est un chart parapluie sous `charts/`, configuré par son fichier `values-prod.yaml`.

**Choisir la méthode de déploiement**

Le fichier de variables Ansible [install.yaml](ansible/vars/install.yaml) définit la méthode de déploiement, les namespaces et les étapes d'installation :

| Champ | Description |
|---|---|
| `deployment_method` | `argocd` : l'installateur amorce l'App of Apps, qui déploie ensuite les applications depuis Git. `helm` : l'installateur installe chaque chart activé avec Helm |
| `app_namespace` | Namespace des applications |
| `argocd_namespace` | Namespace d'ArgoCD, où vivent les Applications ArgoCD |
| `argocd_repo_url` | Mode `argocd` : dépôt Git lu par ArgoCD, c'est-à-dire votre dépôt |
| `argocd_target_revision` | Mode `argocd` : révision suivie par défaut (branche, tag ou commit) |
| `argocd_repo_private` | Mode `argocd` : `true` si le dépôt est privé, `false` (par défaut) s'il est public. Voir [Dépôt privé](#dépôt-privé) |

Ces namespaces doivent déjà exister. En mode `argocd`, lorsque l'étape `app-of-apps` est activée, l'installateur refuse de démarrer si `argocd_repo_url` ou `argocd_target_revision` est vide, ou si le dépôt est privé et que ses identifiants sont absents ou incomplets.

**Choisir les étapes à exécuter**

Les étapes d'`install_steps` s'exécutent dans l'ordre du fichier : conservez l'ordre des dépendances. Renseignez `enable: true` pour activer une étape. Chaque étape a un seul type, donné par sa clé :

| Type | Clé | Rôle | Mode `helm` | Mode `argocd` |
|---|---|---|---|---|
| Playbook | `playbook` | Lance un playbook dédié (ArgoCD, CLI, dépôts, initialisation des bases...) | exécutée | exécutée |
| Chart | `chart` | Installe un chart applicatif | installée avec Helm (`deploy-helm.yaml`) | ignorée : gérée par l'App of Apps |
| App of Apps | `app_of_apps` | Amorce l'App of Apps | ignorée : mode `argocd` uniquement | exécutée (`deploy-argocd.yaml`) |

L'installateur refuse de démarrer si une étape n'a aucun type ou en a plusieurs. Avant de demander confirmation, il affiche l'état de chaque étape : activée, désactivée, ou non applicable dans ce mode. En mode `argocd`, il liste aussi les applications activées dans le catalogue de l'App of Apps : c'est ce catalogue, et non l'option `enable` des étapes de chart, qui décide des applications déployées (voir [App of Apps](#app-of-apps)).

Une étape de chart déclare le chart, le nom de la release Helm et, si besoin, des fichiers injectés dans une value Helm (`file_values`, chemins relatifs à la racine du dépôt). Avec `wait: true`, l'installateur attend que le chart soit prêt avant de continuer :

```yaml
  - name: db-config
    description: "Déployer le cluster CNPG (app config)"
    enable: true
    chart: charts/postgres/config
    release_name: db-config-prod
    wait: true
```

L'étape `app-of-apps` déclare le chart de l'App of Apps et, avec `release_name`, le nom de l'Application racine : `la-suite-donnees`, identique au `name` de [Chart.yaml](charts/app-of-apps/Chart.yaml). Avec `wait: true`, l'installateur attend que l'App of Apps soit `Synced` et `Healthy`, c'est-à-dire que toutes les applications du catalogue le soient, dans la limite de `wait_timeout` secondes (600 par défaut). Passé ce délai, il s'arrête avec un code de sortie non nul :

```yaml
  - name: app-of-apps
    description: "Amorcer l'App of Apps (applications de son catalogue)"
    enable: true
    app_of_apps: charts/app-of-apps
    release_name: la-suite-donnees
    wait: true
    wait_timeout: 1800 # secondes
```

Pour un opérateur ou une autre ressource sans chart Helm, ajoutez une étape de type playbook à l'endroit approprié dans `install_steps` :

```yaml
  - name: mon-operateur
    description: "Déployer l'opérateur"
    enable: false
    playbook: ansible/playbooks/deploy-manifest.yaml
    manifest: chemin/vers/operateur.yaml
```

Le manifest peut contenir plusieurs documents Kubernetes. Les ressources cluster nécessitent les droits correspondants. Si l'opérateur nécessite une attente de disponibilité ou des étapes supplémentaires, utilisez un playbook dédié dans `playbook`.

**ArgoCD**

L'installation d'ArgoCD est réalisée via un playbook Ansible qui déploie le chart Helm `argo-cd`.  
Pour l'installer, renseignez `enable: true` pour l'étape `argocd` dans votre fichier [install.yaml](ansible/vars/install.yaml).

1. Choisir le namespace

Lancée par l'installateur, l'étape `argocd` déploie ArgoCD dans le namespace `argocd_namespace` de [install.yaml](ansible/vars/install.yaml). Lancée seule avec `make deploy-argocd`, sans `install.yaml`, elle utilise le `namespace` défini dans [main.yaml](ansible/roles/apps/argocd/vars/main.yaml). Gardez les deux valeurs identiques.

2. Configurer les values

Mettre à jour le template [values.yaml.jinja](ansible/roles/apps/argocd/templates/values.yaml.jinja).  
Toutes les options de configuration du chart Helm sont disponibles ici [https://github.com/argoproj/argo-helm/blob/main/charts/argo-cd/values.yaml](https://github.com/argoproj/argo-helm/blob/main/charts/argo-cd/values.yaml).

Le template configure ArgoCD pour qu'il évalue la santé d'une Application à partir de son propre statut de santé (clé `resource.customizations.health.argoproj.io_Application` sous `configs.cm`). Une Application parente reflète ainsi la santé des Applications qu'elle gère. Ne retirez pas ce réglage : sans lui, ArgoCD n'évalue pas la santé des Applications, l'App of Apps lance chaque vague sans attendre que la précédente soit `Healthy`, et l'attente de l'installateur se termine trop tôt.

3. Mettre à jour une installation existante

Si ArgoCD a été installé avant l'App of Apps, relancez l'étape `argocd` seule (seule étape activée dans [install.yaml](ansible/vars/install.yaml)) avant d'amorcer l'App of Apps. La release Helm existante est mise à jour pour ajouter l'évaluation de la santé des Applications, sans réinstaller ArgoCD ni supprimer les Applications existantes.

> ⚠️ Vérifiez d'abord que `argocd_namespace` désigne bien le namespace où tourne ArgoCD : `helm list -n <argocd_namespace>` doit lister la release `argocd`. Sinon, l'étape installe un second ArgoCD dans ce namespace.

**ArgoCD CLI**

Si vous souhaitez installer la CLI d'ArgoCD, renseignez `enable: true` pour l'étape `argocd-cli` dans votre fichier [install.yaml](ansible/vars/install.yaml).
Le playbook télécharge la dernière version de la CLI et l'installe dans `/usr/local/bin` (droits d'admin requis).

**Accès d'ArgoCD à votre dépôt**

Si votre dépôt est privé, l'étape `app-of-apps` fournit à ArgoCD les identifiants qui lui permettent de le lire. Voir [Dépôt privé](#dépôt-privé).

**Renovatebot**

Si vous souhaitez installer Renovatebot, renseignez `enable: true` pour l'étape `renovatebot` dans votre fichier [install.yaml](ansible/vars/install.yaml).

1. Configurer le secret

Mettre à jour les valeurs du secret dans [renovatebot-secret.yaml](charts/renovatebot/templates/renovatebot-secret.yaml).

2. Configurer les values

Mettre à jour les valeurs de [values-prod.yaml](charts/renovatebot/values-prod.yaml).  
A minima, il est nécessaire de modifier les sections suivantes:

```yaml
renovate:
    cronjob:
        # -- Schedules the job to run using cron notation
        schedule: '0 */4 * * *'  # Every 4 hours

    renovate:
        # -- Custom exiting global renovate config
        existingConfigFile: ''
        # See https://docs.renovatebot.com/self-hosted-configuration
        config: |
            # YOUR_VALUES
```

Toutes les options de configuration du chart Helm sont disponibles ici [https://github.com/renovatebot/helm-charts/blob/main/charts/renovate/values.yaml](https://github.com/renovatebot/helm-charts/blob/main/charts/renovate/values.yaml).  
Pour la configuration de renovate, toutes les options sont disponibles ici [https://docs.renovatebot.com/configuration-options/](https://docs.renovatebot.com/configuration-options/).

3. Activer l'application en mode ArgoCD

En mode `argocd`, l'étape `renovatebot` d'[install.yaml](ansible/vars/install.yaml) est ignorée : activez l'entrée `renovatebot` du catalogue de l'App of Apps, [values-prod.yaml](charts/app-of-apps/values-prod.yaml). Le dépôt, la révision et le namespace sont fournis par `install.yaml` (voir [App of Apps](#app-of-apps)).

**Bases de données**

La Suite Donnée déploie deux clusters de base de données:
- un cluster dédié aux configurations des applications
- un cluster dédié à l'hébergement des données.

Les clusters sont gérés par CloudNativePG. L'opérateur doit déjà être installé par un administrateur du cluster; le chart de l'opérateur dans [charts/postgres/operator](charts/postgres/operator/Chart.yaml) n'est pas activé par l'installateur. Si vous souhaitez créer les clusters, renseignez `enable: true` pour les étapes `db-config` et `db-data` dans votre fichier [install.yaml](ansible/vars/install.yaml).

1. Configurer les secrets

Cluster de configuration: mettre à jour les identifiants des secrets dans [db-config-secret.yaml](charts/postgres/config/templates/db-config-secret.yaml).
Cluster de données: mettre à jour les identifiants des secrets dans [db-data-secret.yaml](charts/postgres/data/templates/db-data-secret.yaml).

2. Configurer les values

Cluster de configuration: Mettre à jour les valeurs de [values-prod.yaml](charts/postgres/config/values-prod.yaml).  
Cluster de données: Mettre à jour les valeurs de [values-prod.yaml](charts/postgres/data/values-prod.yaml).

Les valeurs définissent le nom, les ressources, le stockage et la version de PostgreSQL de chaque cluster. Le service d'écriture CNPG est exposé sous le nom `<nom-du-cluster>-rw`.

3. Activer l'application en mode ArgoCD

En mode `argocd`, les étapes `db-config` et `db-data` d'[install.yaml](ansible/vars/install.yaml) sont ignorées : activez les entrées `db-config` et `db-data` du catalogue de l'App of Apps, [values-prod.yaml](charts/app-of-apps/values-prod.yaml). Le dépôt, la révision et le namespace sont fournis par `install.yaml` (voir [App of Apps](#app-of-apps)).

> ⚠️ Supprimer une base supprime ses données. Les clusters CNPG suppriment leurs PVC avec eux, et les bases legacy (Bitnami) suppriment le PVC de leur StatefulSet (`persistentVolumeClaimRetentionPolicy` dans leur `values-prod.yaml`, Kubernetes 1.27 ou plus récent). Cela vaut pour la désactivation de l'entrée dans le catalogue de l'App of Apps, pour la suppression de l'App of Apps, et pour `helm uninstall` en mode `helm`.

> ⚠️ Les charts CNPG créent de nouveaux clusters et ne réutilisent pas les PVC Bitnami. Sauvegardez puis restaurez les données vers CNPG avant de basculer les applications; conservez les anciens charts sous [charts/postgres/legacy](charts/postgres/legacy) jusqu'à validation de la migration. La base legacy et la base CNPG portent le même nom d'Application et de release : en mode `argocd` comme en mode `helm`, la bascule supprime le StatefulSet Bitnami et son PVC. La sauvegarde est alors la seule voie de retour.

**Initialiser les bases de données**

Il existe deux méthodes pour initialiser les bases de données :

| Méthode | Description |
|---|---|
| **CNPG (actuelle)** | Les bases et rôles applicatifs sont déclarés directement dans les valeurs des charts CloudNativePG. Aucune étape d'initialisation séparée n'est nécessaire. |
| **Legacy (désactivée)** | Exécute des templates SQL via le playbook Ansible `init-postgres-db`. Méthode héritée, désactivée par défaut depuis la migration vers CNPG. |

> ⚠️ **Depuis la migration vers CNPG**, l'étape legacy `init-postgres-db` est **désactivée** par défaut dans le fichier [install.yaml](ansible/vars/install.yaml). La méthode recommandée est CNPG, qui ne nécessite aucune étape d'initialisation supplémentaire.

**Méthode CNPG (recommandée — sans init-db)**

Avec les charts CNPG, les bases de données et les rôles applicatifs sont déclarés directement dans les fichiers de valeurs des clusters (voir section [Bases de données](#bases-de-données) ci-dessus). Aucune étape d'initialisation séparée n'est nécessaire.

**Méthode Legacy (avec `init-db`)**

> ⚠️ Cette méthode est **désactivée par défaut**. Elle n'est plus recommandée car elle utilise des templates SQL non compatibles avec la configuration CNPG. Si vous souhaitez l'activer, renseignez `enable: true` pour l'étape `init-postgres-db` dans [install.yaml](ansible/vars/install.yaml).

1. Configurer les values

Mettre à jour les valeurs de [main.yaml](ansible/roles/apps/init-db/vars/main.yaml).  
A minima, il est nécessaire de modifier les sections suivantes:
```yaml
auth:
    host: db-config-prod
    port: 5432
    name: defaultdb
    user: postgres          # Admin
    password: config_admin  # Défini dans le secret db-X-secret.yaml
```

2. Configurer les fichiers SQL

Vous pouvez compléter les fichiers SQL pour créer des rôles particuliers.  
Trois templates sont disponibles:
- [airflow.sql.jinja](ansible/roles/apps/init-db/templates/airflow.sql.jinja)
- [superset.sql.jinja](ansible/roles/apps/init-db/templates/superset.sql.jinja)
- [data-store.sql.jinja](ansible/roles/apps/init-db/templates/data-store.sql.jinja)

**Apache Superset**

Si vous souhaitez installer Superset, renseignez `enable: true` pour l'étape `superset` dans votre fichier [install.yaml](ansible/vars/install.yaml).

1. Configurer le secret

Mettre à jour les valeurs du secret dans [superset-secret.yaml](charts/superset/templates/superset-secret.yaml).

2. Configurer les values

Mettre à jour les valeurs de [values-prod.yaml](charts/superset/values-prod.yaml).  
A minima, il est nécessaire de modifier les sections suivantes:
```yaml
superset:
    # Ingress configuration
    ingress:
        # YOUR_VALUES

  init:
    adminUser:
        # YOUR_VALUES

  supersetNode:
    connections:
        # YOUR_VALUES
        # Doit correspondre aux identifiants de l'admin superset créé dans l'étape précédente
```

Toutes les options de configuration du Helm chart sont disponibles ici [https://github.com/apache/superset/blob/master/helm/superset/values.yaml](https://github.com/apache/superset/blob/master/helm/superset/values.yaml).

3. Configurer la configuration de Superset

Mettre à jour le fichier [superset_config_override.py](charts/superset/superset_config_override.py).

4. Activer l'application en mode ArgoCD

En mode `argocd`, l'étape `superset` d'[install.yaml](ansible/vars/install.yaml) est ignorée : activez l'entrée `superset` du catalogue de l'App of Apps, [values-prod.yaml](charts/app-of-apps/values-prod.yaml). Le dépôt, la révision et le namespace sont fournis par `install.yaml` (voir [App of Apps](#app-of-apps)).

**Apache Airflow**

Si vous souhaitez installer Airflow, renseignez `enable: true` pour l'étape `airflow` dans votre fichier [install.yaml](ansible/vars/install.yaml).

1. Configurer le secret

Mettre à jour les valeurs du secret dans [airflow-custom-secret.yaml](charts/airflow/templates/airflow-custom-secret.yaml).

2. Configurer les values

Mettre à jour les valeurs de [values-prod.yaml](charts/airflow/values-prod.yaml).  
A minima, il est nécessaire de modifier les sections suivantes:
```yaml
airflow:
    # Ingress configuration
    ingress:
        # YOUR_VALUES

    # Airflow database & redis config
    data:
        # Otherwise pass connection values in
        metadataConnection:
        # YOUR_VALUES

    # Airflow webserver settings
    webserver:
        enabled: false

        # Create initial user.
        defaultUser:
            # YOUR_VALUES
```

Toutes les options de configuration du Helm chart sont disponibles ici [https://github.com/apache/airflow/blob/main/chart/values.yaml](https://github.com/apache/airflow/blob/main/chart/values.yaml)

3. Activer l'application en mode ArgoCD

En mode `argocd`, l'étape `airflow` d'[install.yaml](ansible/vars/install.yaml) est ignorée : activez l'entrée `airflow` du catalogue de l'App of Apps, [values-prod.yaml](charts/app-of-apps/values-prod.yaml). Le dépôt, la révision et le namespace sont fournis par `install.yaml` (voir [App of Apps](#app-of-apps)).

**Apache Polaris**

Si vous souhaitez installer Polaris, renseignez `enable: true` pour l'étape `polaris` dans votre fichier [install.yaml](ansible/vars/install.yaml).

1. Configurer le secret

Mettre à jour les valeurs du secret dans [polaris-secret.yaml](charts/polaris/templates/polaris-secret.yaml).  
Ce secret contient les identifiants de la base de données (`DB_USER`, `DB_PASSWORD`, `DB_JDBC_URL`) et les identifiants du stockage objet (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`).

2. Configurer les values

Mettre à jour les valeurs de [values-prod.yaml](charts/polaris/values-prod.yaml).  
A minima, il est nécessaire de modifier l'ingress et la persistance (`persistence.relationalJdbc` doit pointer vers le secret configuré à l'étape précédente).

3. Activer l'application en mode ArgoCD

En mode `argocd`, l'étape `polaris` d'[install.yaml](ansible/vars/install.yaml) est ignorée : activez l'entrée `polaris` du catalogue de l'App of Apps, [values-prod.yaml](charts/app-of-apps/values-prod.yaml). Le dépôt, la révision et le namespace sont fournis par `install.yaml` (voir [App of Apps](#app-of-apps)).

**Trino**

Si vous souhaitez installer Trino, renseignez `enable: true` pour l'étape `trino` dans votre fichier [install.yaml](ansible/vars/install.yaml).

1. Configurer les values

Mettre à jour les valeurs de [values-prod.yaml](charts/trino/values-prod.yaml).  
A minima, il est nécessaire de modifier l'ingress et les `catalogs` (par exemple le catalogue Iceberg REST pointant vers Polaris).

2. Activer l'application en mode ArgoCD

En mode `argocd`, l'étape `trino` d'[install.yaml](ansible/vars/install.yaml) est ignorée : activez l'entrée `trino` du catalogue de l'App of Apps, [values-prod.yaml](charts/app-of-apps/values-prod.yaml). Le dépôt, la révision et le namespace sont fournis par `install.yaml` (voir [App of Apps](#app-of-apps)).

### Exécution de l'installation

En mode `argocd`, une fois la configuration terminée, poussez votre code via `git push` sur la révision `argocd_target_revision` du dépôt `argocd_repo_url` : ArgoCD lit les charts et le catalogue dans ce dépôt, et non dans votre copie locale.

Exécutez la commande suivante pour lancer l'installation :

```bash
# Depuis la racine du projet
make install-la-suite-donnee
```

Le script [install.py](install.py) affiche le récapitulatif des étapes de [install.yaml](ansible/vars/install.yaml) et demande confirmation. Il lance ensuite, dans l'ordre défini, une commande `ansible-playbook` par étape activée et applicable au mode choisi, et s'arrête à la première étape en échec. Aucune commande Ansible n'est lancée si aucune étape n'est à exécuter.

Pour les étapes qui demandent des privilèges (par exemple `argocd-cli`), écrivez le mot de passe sudo dans un fichier `.become-password` à la racine du projet, ignoré par Git : l'installateur le transmet à chaque commande (`--become-password-file`).

En mode `argocd`, l'installateur ne sert qu'à amorcer : il installe ArgoCD et ses outils si les étapes correspondantes sont activées, puis crée l'Application racine `la-suite-donnees`. Ensuite, tout passe par Git : pour activer ou désactiver une application, ou changer sa révision, modifiez le catalogue et poussez la modification (voir [App of Apps](#app-of-apps)). Relancez l'installateur seulement pour changer le dépôt, sa visibilité, la révision par défaut ou les namespaces d'`install.yaml`, ou pour renouveler le jeton d'un dépôt privé : l'Application racine existante et les identifiants du dépôt sont alors mis à jour (voir [Dépôt privé](#dépôt-privé)).

## App of Apps

En mode ArgoCD, les applications de la Suite Donnée sont décrites par le chart [charts/app-of-apps](charts/app-of-apps). Ce chart est déployé comme une Application racine, `la-suite-donnees`, qui génère une Application ArgoCD pour chaque application activée dans son catalogue, [values-prod.yaml](charts/app-of-apps/values-prod.yaml).

Les charts applicatifs (`charts/superset`, `charts/airflow`, etc.) restent des charts parapluie indépendants : l'App of Apps les référence par leur chemin dans le dépôt, sans les intégrer.

Une fois l'App of Apps installée, tout passe par Git : une modification du catalogue poussée sur la révision suivie est appliquée par ArgoCD, sans relancer l'installateur. Une modification faite à la main sur une Application générée est annulée par ArgoCD, au profit de la définition du catalogue.

Le dépôt, la révision par défaut et le namespace des applications ne figurent pas dans le catalogue. L'installateur les transmet à l'Application racine à partir des champs `argocd_repo_url`, `argocd_target_revision` et `app_namespace` de [install.yaml](ansible/vars/install.yaml).

### Format du catalogue

Le catalogue est une map dont les clés sont les noms des étapes d'[install.yaml](ansible/vars/install.yaml). Exemple d'entrée :

```yaml
apps:
  superset:
    enabled: true
    path: charts/superset
    syncWave: 1
    fileParameters:
      - name: superset.configOverrides.config_override
        path: superset_config_override.py
```

| Clé | Description | Valeur par défaut |
|---|---|---|
| `enabled` | Génère l'Application de l'entrée lorsqu'elle vaut `true`. Passer à `false` supprime l'Application et ses ressources, données comprises (voir [Désactiver une application](#désactiver-une-application)) | aucune : l'Application n'est pas générée |
| `path` | Chemin du chart applicatif dans le dépôt | aucune |
| `syncWave` | Vague de synchronisation (voir [Ordre de déploiement](#ordre-de-déploiement)) | `0` |
| `name` | Nom de l'Application, qui est aussi le nom de la release Helm. Il doit être égal au `release_name` de l'étape d'`install.yaml`. Le changer supprime l'Application et ses ressources, puis en crée une nouvelle | la clé de l'entrée |
| `targetRevision` | Révision Git lue par cette Application uniquement | la révision globale |
| `valueFiles` | Fichiers de values, relatifs au chart applicatif | `[values-prod.yaml]` |
| `fileParameters` | Fichiers injectés dans une value Helm : `name` (la value) et `path` (relatif au chart applicatif) | aucun |

Les entrées CNPG (`db-config`, `db-data`) et legacy (`legacy-db-config`, `legacy-db-data`) d'une même base portent le même nom d'Application. N'activez qu'une variante de chaque base : si deux entrées activées portent le même nom, le rendu de l'App of Apps échoue et ArgoCD n'applique aucune modification.

### Activer une application

1. Dans [values-prod.yaml](charts/app-of-apps/values-prod.yaml), passez `enabled` à `true` sur l'entrée de l'application.
2. Poussez la modification sur la révision suivie par l'App of Apps (`argocd_target_revision`).

ArgoCD crée l'Application dès qu'il détecte le commit, en quelques minutes au plus. L'installateur n'a pas besoin d'être relancé.

### Ordre de déploiement

Chaque Application générée porte l'annotation `argocd.argoproj.io/sync-wave`, tirée de `syncWave`. Lors d'une synchronisation de l'App of Apps, une vague ne démarre que lorsque toutes les Applications des vagues précédentes sont `Healthy`. Cela suppose qu'ArgoCD évalue la santé des Applications (voir le paragraphe ArgoCD de [Configuration des applications](#configuration-des-applications)).

Vagues du catalogue livré :

| Vague | Entrées |
|---|---|
| -1 | `cnpg-operator` |
| 0 | `renovatebot`, `db-config`, `db-data`, `legacy-db-config`, `legacy-db-data` |
| 1 | `superset`, `airflow`, `polaris` |
| 2 | `trino`, qui lit le catalogue Iceberg de Polaris |

Les Applications générées se synchronisent automatiquement : elles suppriment les ressources retirées du chart (`prune`) et corrigent les écarts (`selfHeal`). Une synchronisation en échec, par exemple parce qu'une base n'accepte pas encore de connexions, est retentée jusqu'à 5 fois, après 10 s puis un délai doublé à chaque tentative, de 3 min au plus. Ces réglages sont dans `syncPolicy` de [values.yaml](charts/app-of-apps/values.yaml).

### Tester une branche pour une seule application

Définissez `targetRevision` sur l'entrée de l'application :

```yaml
apps:
  superset:
    enabled: true
    path: charts/superset
    syncWave: 1
    targetRevision: feat-x
```

Poussez cette modification sur la révision suivie par l'App of Apps, et non sur `feat-x` : c'est le catalogue de la révision suivie qui fait foi. Seule l'Application `superset` lit alors `feat-x` ; les autres continuent de lire la révision globale. Retirez la clé pour revenir à la révision globale.

Ne modifiez pas la révision directement dans l'Application : ArgoCD annule la modification.

### Désactiver une application

> ⚠️ Désactiver une application supprime ses données. Sauvegardez-les avant de modifier une entrée de base de données.

Passer `enabled` à `false`, ou retirer l'entrée, puis pousser la modification supprime l'Application **et toutes les ressources qu'elle a déployées**, données comprises : Deployments, StatefulSets, Services, ConfigMaps, Secrets, clusters CNPG et PVC. Chaque Application générée porte en effet le finalizer de suppression en cascade d'ArgoCD, `resources-finalizer.argocd.argoproj.io`. Réactiver l'entrée redéploie l'application à neuf, sans ses anciennes données.

Changer le `name` d'une entrée a le même effet : ArgoCD supprime l'Application de l'ancien nom et ses ressources, puis crée une Application sous le nouveau nom, avec de nouvelles ressources.

L'Application ne disparaît qu'une fois toutes ses ressources supprimées ; en attendant, elle reste à l'état `Terminating`. Vérifiez ensuite qu'il ne reste rien : `kubectl get all,pvc,secret,configmap -n <app_namespace>`.

Un catalogue dont le rendu échoue, par exemple parce que deux entrées activées portent le même nom, n'est pas appliqué : ArgoCD ne supprime rien.

Pour retirer une application du catalogue en gardant ses ressources, voir [Supprimer sans cascade](#supprimer-sans-cascade). Pour tout supprimer, voir [Supprimer la Suite Donnée](#supprimer-la-suite-donnée).

### Supprimer la Suite Donnée

> ⚠️ Cette procédure supprime toutes les applications de la Suite Donnée et leurs données : bases de données, PVC, Secrets. Elle est irréversible. Sauvegardez les données avant de commencer.

L'Application racine et les Applications générées portent le finalizer de suppression en cascade d'ArgoCD. Supprimer la racine supprime donc les Applications générées, puis toutes les ressources qu'elles ont déployées, quel que soit l'outil utilisé : interface d'ArgoCD, CLI `argocd` ou `kubectl`.

1. **Sauvegarder** les bases de données et toute donnée à conserver.
2. **Supprimer l'Application racine**, au choix :
   - dans l'interface d'ArgoCD, avec le bouton *Delete* de l'Application `la-suite-donnees`, propagation *Foreground* ;
   - avec la CLI `argocd` (étape `argocd-cli`) : `argocd app delete la-suite-donnees` ;
   - avec `kubectl` :

     ```bash
     kubectl delete application la-suite-donnees -n <argocd_namespace> --wait=false
     ```

3. **Attendre la fin de la suppression.** L'Application racine reste à l'état `Terminating` jusqu'à ce que toutes les Applications générées et leurs ressources soient supprimées, ce qui peut prendre plusieurs minutes :

   ```bash
   kubectl wait --for=delete application/la-suite-donnees -n <argocd_namespace> --timeout=30m
   ```

   Pendant ce temps, n'arrêtez pas ArgoCD et ne relancez pas l'installateur : ArgoCD supprime les ressources, et une Application sans ArgoCD pour la traiter resterait bloquée. Suivez l'avancement avec `kubectl get applications -n <argocd_namespace>`.
4. **Vérifier** qu'il ne reste rien de la Suite Donnée :

   ```bash
   kubectl get all,pvc,secret,configmap -n <app_namespace>
   ```

   Si ArgoCD tourne dans ce même namespace, ses propres ressources restent. Le ConfigMap `kube-root-ca.crt` est créé par Kubernetes dans chaque namespace. Supprimez à la main ce qui reste d'autre.
5. **Dépôt privé** : supprimez le Secret des identifiants du dépôt. Il est créé par l'installateur, pas par ArgoCD, et n'est pas supprimé avec la racine. Révoquez ensuite le jeton.

   ```bash
   kubectl delete secret la-suite-donnees-repo -n <argocd_namespace>
   ```

Pour désinstaller aussi ArgoCD, attendez la fin de l'étape 3, puis lancez `helm uninstall argocd -n <argocd_namespace>`.

**Application bloquée en `Terminating`**

Une Application reste `Terminating` quand ArgoCD ne peut pas supprimer l'une de ses ressources, ou quand ArgoCD ne tourne plus. Consultez d'abord l'erreur signalée par ArgoCD :

```bash
kubectl get application <nom-de-l-application> -n <argocd_namespace> \
  -o jsonpath='{.status.conditions}'
```

En dernier recours, retirez son finalizer. L'Application disparaît aussitôt, mais les ressources qui n'ont pas encore été supprimées restent en place : supprimez-les à la main.

```bash
kubectl patch application <nom-de-l-application> -n <argocd_namespace> --type json \
  -p '[{"op":"remove","path":"/metadata/finalizers"}]'
```

### Supprimer sans cascade

Une suppression sans cascade retire une Application sans toucher à ses ressources. C'est la procédure de retour arrière : les applications restent en place.

**Application racine**

Au choix :

- dans l'interface d'ArgoCD, avec le bouton *Delete* de l'Application `la-suite-donnees`, propagation *Non-cascading* ;
- avec la CLI `argocd` : `argocd app delete la-suite-donnees --cascade=false` ;
- avec `kubectl`, en retirant d'abord le finalizer de la racine. Sans ce retrait, `kubectl delete` supprime tout.

  ```bash
  kubectl patch application la-suite-donnees -n <argocd_namespace> --type json \
    -p '[{"op":"remove","path":"/metadata/finalizers"}]'
  kubectl delete application la-suite-donnees -n <argocd_namespace>
  ```

Les Applications générées restent en place, gardent leur finalizer et continuent de se synchroniser depuis Git. Le Secret `la-suite-donnees-repo` d'un dépôt privé reste lui aussi en place. En revanche, plus rien n'applique le catalogue : aucune Application n'est créée, modifiée ni supprimée. Pour recréer la racine, relancez l'installateur avec la seule étape `app-of-apps` activée : elle reprend les Applications existantes, sans recréer leurs pods.

**Retirer une application du catalogue en gardant ses ressources**

Retirer à la main le finalizer d'une Application générée ne suffit pas : l'App of Apps le rétablit en quelques secondes, et désactiver l'entrée supprimerait alors les ressources. Passez par une suppression sans cascade de la racine :

1. Supprimez la racine sans cascade (voir ci-dessus).
2. Retirez le finalizer de l'Application, puis supprimez-la :

   ```bash
   kubectl patch application <nom-de-l-application> -n <argocd_namespace> --type json \
     -p '[{"op":"remove","path":"/metadata/finalizers"}]'
   kubectl delete application <nom-de-l-application> -n <argocd_namespace>
   ```

3. Désactivez l'entrée dans le catalogue et poussez la modification sur la révision suivie.
4. Relancez l'installateur avec la seule étape `app-of-apps` activée. La racine est recréée et reprend les autres Applications.

Respectez cet ordre : une racine recréée avant l'étape 3 recréerait l'Application de l'entrée. Les ressources de l'application restent ensuite en place, sans être synchronisées ; supprimez-les à la main lorsque vous n'en avez plus besoin.

## Dépôt privé

En mode `argocd`, ArgoCD lit les charts et le catalogue dans le dépôt `argocd_repo_url`. Il lit un dépôt public sans identifiants. Pour un dépôt privé, l'installateur lui fournit un nom d'utilisateur et un jeton d'accès, lus dans un fichier local qui n'est jamais versionné.

Seul l'accès HTTPS par jeton est pris en charge : l'URL du dépôt doit commencer par `https://`. Les clés SSH ne le sont pas.

### Configurer l'accès

1. Créer un jeton en lecture seule, limité à votre dépôt :
   - **GitHub** : un jeton *fine-grained* (*Settings* > *Developer settings* > *Personal access tokens* > *Fine-grained tokens*), limité au dépôt, avec la permission `Contents: Read-only`. Le nom d'utilisateur est votre identifiant GitHub.
   - **GitLab** : un *deploy token* (*Settings* > *Repository* > *Deploy tokens*) avec le scope `read_repository`. Le nom d'utilisateur est celui que GitLab affiche à la création du jeton.

2. Écrire les identifiants dans le fichier `.argocd-repo-credentials.yaml`, à la racine du projet. Ce fichier est ignoré par Git et exclu des builds Docker. `make setup-dev-env` le crée à partir du modèle versionné [.argocd-repo-credentials.example.yaml](.argocd-repo-credentials.example.yaml), avec des champs vides et une lecture limitée à votre utilisateur. Renseignez la copie, jamais le modèle :

```yaml
username: mon-utilisateur
token: github_pat_xxx
```

Si le fichier n'existe pas, créez-le avec `make create-repo-credentials`, qui ne remplace jamais un fichier existant. Si vous le créez autrement, limitez-en la lecture à votre utilisateur :

```bash
chmod 600 .argocd-repo-credentials.yaml
```

3. Déclarer le dépôt comme privé dans [install.yaml](ansible/vars/install.yaml) :

```yaml
argocd_repo_url: https://github.com/mon-organisation/ma-suite-donnee.git
argocd_repo_private: true
```

4. Lancer l'installateur (`make install-la-suite-donnee`). Le récapitulatif affiche le dépôt suivi de la mention `(private)`.

En mode `argocd`, lorsque l'étape `app-of-apps` est activée et le dépôt privé, l'installateur vérifie la configuration avant toute exécution. Il refuse de démarrer si :

- l'URL du dépôt ne commence pas par `https://` ;
- le fichier `.argocd-repo-credentials.yaml` est absent, n'est pas un YAML valide ou ne contient pas de `username` et de `token` non vides.

Dans tous les modes, il refuse aussi une valeur d'`argocd_repo_private` autre que `true` ou `false`. Les messages d'erreur nomment le fichier ou le champ en cause, jamais le jeton. Le jeton n'apparaît pas non plus dans les commandes affichées par l'installateur, ni dans la sortie d'Ansible : seul le chemin du fichier est transmis aux playbooks.

En mode `helm`, ArgoCD n'est pas utilisé et le fichier d'identifiants n'est pas lu.

### Enregistrement du dépôt dans ArgoCD

Avant de créer ou de mettre à jour l'Application racine, l'étape `app-of-apps` enregistre les identifiants dans un Secret `la-suite-donnees-repo` du namespace `argocd_namespace`. Ce Secret porte le label `argocd.argoproj.io/secret-type: repository` : ArgoCD l'utilise pour lire `argocd_repo_url`, pour l'Application racine comme pour toutes les Applications qu'elle génère.

L'utilisateur qui lance l'installateur doit pouvoir créer, modifier et supprimer des Secrets dans `argocd_namespace`. C'est le cas s'il y a installé ArgoCD.

Ce Secret n'est pas versionné dans Git : l'App of Apps ne le recrée pas s'il est supprimé. Pour le recréer, relancez l'installateur avec la seule étape `app-of-apps` activée.

Pour vérifier les dépôts enregistrés dans ArgoCD :

```bash
kubectl get secret -n <argocd_namespace> -l argocd.argoproj.io/secret-type=repository
```

Si ArgoCD ne peut pas lire le dépôt, par exemple parce que le jeton est invalide ou a expiré, l'attente de l'App of Apps échoue à la fin du délai `wait_timeout`. Le message de l'installateur reprend l'erreur signalée par ArgoCD sur l'Application racine (par exemple `authentication required`) et rappelle le fichier d'identifiants à vérifier.

### Renouveler le jeton

1. Écrivez le nouveau jeton dans `.argocd-repo-credentials.yaml`.
2. Dans [install.yaml](ansible/vars/install.yaml), n'activez que l'étape `app-of-apps`.
3. Lancez `make install-la-suite-donnee`.

Le Secret `la-suite-donnees-repo` est mis à jour en place, sans en créer un second. ArgoCD utilise le nouveau jeton dès sa prochaine lecture du dépôt.

Si un ancien Secret `app-of-apps-repo` existe encore, il n'est pas mis à jour : supprimez-le (voir [Mise à niveau vers le nom la-suite-donnees](#mise-à-niveau-vers-le-nom-la-suite-donnees), étape 6).

### Repasser à un dépôt public

Passez `argocd_repo_private` à `false` dans [install.yaml](ansible/vars/install.yaml), puis relancez l'étape `app-of-apps`. L'installateur supprime le Secret `la-suite-donnees-repo` et ArgoCD lit le dépôt sans identifiants. Les dépôts enregistrés par un autre moyen, par exemple avec `argocd repo add`, ne sont pas modifiés.

Vous pouvez ensuite supprimer `.argocd-repo-credentials.yaml` et révoquer le jeton.

### Migrer depuis `argocd-add-repo`

Les versions précédentes de l'installateur enregistraient les dépôts avec une étape `argocd-add-repo` (commande `argocd repo add`, identifiants dans un fichier versionné). Cette étape a été supprimée. Les dépôts qu'elle a enregistrés restent dans ArgoCD, dans des Secrets nommés `repo-<identifiant>`.

Si votre dépôt de déploiement a été enregistré ainsi, ne gardez pas les deux entrées : avec deux Secrets pour la même URL, rien ne garantit lequel ArgoCD utilise.

1. Configurez l'accès comme décrit dans [Configurer l'accès](#configurer-laccès), sans lancer l'installateur.
2. Repérez l'ancien Secret, celui dont l'URL est `argocd_repo_url`. Cette commande affiche le nom et l'URL de chaque dépôt enregistré :

   ```bash
   kubectl get secret -n <argocd_namespace> -l argocd.argoproj.io/secret-type=repository \
     -o go-template='{{range .items}}{{.metadata.name}} {{.data.url | base64decode}}{{"\n"}}{{end}}'
   ```

3. Supprimez-le : `kubectl delete secret <nom> -n <argocd_namespace>`. À partir de ce moment, ArgoCD ne peut plus lire le dépôt : les workloads continuent de tourner, seule la synchronisation est suspendue.
4. Dans [install.yaml](ansible/vars/install.yaml), n'activez que l'étape `app-of-apps` et lancez `make install-la-suite-donnee`. L'installateur crée le Secret `la-suite-donnees-repo` et la synchronisation reprend.

Si vous aviez renseigné des identifiants dans l'ancien fichier `ansible/roles/apps/argocd-add-repo/vars/main.yaml` et les aviez poussés, ils restent lisibles dans l'historique Git : révoquez-les.

## Tester un chart sans ArgoCD

Chaque chart applicatif est un chart Helm autonome : vous pouvez le déployer avec Helm seul, sans ArgoCD ni l'App of Apps, par exemple pour tester une modification.

> ⚠️ Les noms de release sont les mêmes avec Helm et avec ArgoCD, donc les ressources produites portent les mêmes noms. Dans le namespace géré par ArgoCD, un test avec Helm entre en collision avec les ressources de l'App of Apps, et ArgoCD annule vos modifications. Testez dans un autre namespace, ou désactivez d'abord l'application dans le catalogue.

**Avec l'installateur**

1. Dans [install.yaml](ansible/vars/install.yaml), passez `deployment_method` à `helm` et `app_namespace` à un namespace de test, qui doit déjà exister.
2. N'activez que l'étape de l'application à tester et celles dont elle dépend (par exemple les bases de données).
3. Lancez `make install-la-suite-donnee`. L'étape `app-of-apps` est signalée comme non applicable et ignorée.

Restaurez ensuite `install.yaml`.

**Avec Helm**

Depuis la racine du dépôt, par exemple pour Superset :

```bash
helm dependency build charts/superset
helm upgrade --install superset charts/superset \
  --namespace <namespace-de-test> \
  -f charts/superset/values-prod.yaml \
  --set-file superset.configOverrides.config_override=charts/superset/superset_config_override.py
```

- Le nom de release (`superset`) est le `release_name` de l'étape dans `install.yaml`.
- `--set-file` injecte les fichiers déclarés dans `file_values` ; seul Superset en a.
- Pour vérifier le rendu sans rien installer, remplacez `helm upgrade --install` par `helm template`.
- Si Helm signale un dépôt manquant, ajoutez-le avec `helm repo add`, à partir de l'URL indiquée dans le `Chart.yaml` du chart.
- Pour supprimer le test : `helm uninstall superset -n <namespace-de-test>`.

## Migrer un déploiement existant

Cette procédure s'applique à un déploiement dont les Applications ArgoCD ont été créées par une version antérieure de l'installateur, à partir d'un fichier `manifest.yaml` par chart. Le catalogue garde les noms de ces Applications : l'App of Apps les reprend en place, sans recréer les workloads ni toucher aux données.

> ⚠️ Une fois reprises par l'App of Apps, les Applications portent le finalizer de suppression en cascade : désactiver une entrée du catalogue supprime alors les ressources de l'application, données comprises (voir [Désactiver une application](#désactiver-une-application)). Sauvegardez les bases avant de commencer.

1. **Préparer.**
   - Récupérez cette version du dépôt (`git pull upstream main`) et poussez-la sur la révision suivie par ArgoCD.
   - Dans [install.yaml](ansible/vars/install.yaml), renseignez `argocd_repo_url` et `argocd_target_revision` avec le dépôt et la révision de vos anciens `manifest.yaml`.
   - Vérifiez que le catalogue [values-prod.yaml](charts/app-of-apps/values-prod.yaml) active exactement les applications déjà déployées. Une Application existante absente du catalogue n'est ni modifiée ni supprimée, mais elle reste hors de l'App of Apps.
2. **Localiser ArgoCD.** Vérifiez où tourne ArgoCD avec `helm list -n <namespace>`, puis alignez `argocd_namespace` sur ce namespace.
3. **Mettre ArgoCD à jour.** N'activez que l'étape `argocd` et lancez l'installateur (`make install-la-suite-donnee`). Cela ajoute l'évaluation de la santé des Applications.
4. **Amorcer l'App of Apps.** Si votre dépôt est privé, configurez d'abord son accès (voir [Dépôt privé](#dépôt-privé)). N'activez que l'étape `app-of-apps` et lancez l'installateur en mode `argocd`.
5. **Vérifier.**
   - `kubectl get applications -n <argocd_namespace>` : les Applications portent les mêmes noms qu'avant et sont toutes `Synced` et `Healthy`, de même que l'Application racine `la-suite-donnees`.
   - L'âge des pods est inchangé : `kubectl get pods -n <app_namespace>`.
   - Toutes les Applications, racine comprise, portent le finalizer de suppression en cascade (voir [Mise à niveau vers la suppression en cascade](#mise-à-niveau-vers-la-suppression-en-cascade), étape 4).
6. **Vérifier le pilotage par Git.** Activez une application non critique, sans données à conserver, dans le catalogue et poussez la modification : son Application apparaît. Désactivez-la et poussez : son Application disparaît avec ses ressources.

**Retour arrière**

Supprimez l'Application racine **sans cascade** (voir [Supprimer sans cascade](#supprimer-sans-cascade)), par exemple :

```bash
kubectl patch application la-suite-donnees -n <argocd_namespace> --type json \
  -p '[{"op":"remove","path":"/metadata/finalizers"}]'
kubectl delete application la-suite-donnees -n <argocd_namespace>
```

> ⚠️ Ne lancez pas `kubectl delete` sans avoir retiré le finalizer : la suppression de la racine supprimerait toutes les applications et leurs données.

Les Applications générées et leurs workloads restent en place et continuent de se synchroniser. Elles portent toutefois le finalizer de suppression en cascade, que l'ancien installateur ne retire pas. Retirez-le de chacune d'elles (par exemple `db-config-prod`, `db-data-prod`, `superset`, `airflow`) :

```bash
kubectl patch application <nom-de-l-application> -n <argocd_namespace> --type json \
  -p '[{"op":"remove","path":"/metadata/finalizers"}]'
```

Vous pouvez ensuite revenir au commit précédent. Ni la migration ni le retour arrière ne suppriment de ressources.

## Mise à niveau vers la suppression en cascade

Cette procédure s'applique à un déploiement déjà piloté par l'App of Apps, mais amorcé avant l'ajout de la suppression en cascade : ni l'Application racine ni les Applications générées ne portent de finalizer.

> ⚠️ Après la mise à niveau, désactiver une entrée du catalogue, la retirer ou changer son `name` supprime les ressources de l'application, données comprises. Il en va de même pour la suppression de la racine (voir [Supprimer la Suite Donnée](#supprimer-la-suite-donnée)).

1. **Sauvegarder** les bases de données.
2. **Pousser** cette version sur la révision suivie par l'App of Apps. À la synchronisation suivante de la racine, les Applications générées reçoivent le finalizer, sans recréer de pods. Les StatefulSets des bases legacy reçoivent la politique de suppression de leurs PVC (voir le paragraphe Bases de données de [Configuration des applications](#configuration-des-applications)).
3. **Remplacer l'Application racine.** Elle n'est pas gérée par Git : un simple push ne lui ajoute pas le finalizer. Elle s'appelle encore `app-of-apps`, alors que l'installateur crée désormais la racine `la-suite-donnees`. Suivez les étapes 3 à 6 de [Mise à niveau vers le nom la-suite-donnees](#mise-à-niveau-vers-le-nom-la-suite-donnees) : l'ancienne racine, sans finalizer, est supprimée sans cascade, puis la nouvelle est créée avec le finalizer.
4. **Vérifier** que chaque Application porte le finalizer `resources-finalizer.argocd.argoproj.io`, et que l'âge des pods est inchangé (`kubectl get pods -n <app_namespace>`) :

   ```bash
   kubectl get applications -n <argocd_namespace> \
     -o custom-columns=NOM:.metadata.name,FINALIZERS:.metadata.finalizers
   ```

**Retour arrière**

Suivez le retour arrière de [Mise à niveau vers le nom la-suite-donnees](#mise-à-niveau-vers-le-nom-la-suite-donnees), en revenant au commit antérieur à la suppression en cascade. La racine `app-of-apps` recréée par l'installateur précédent ne porte pas de finalizer. À sa synchronisation, ArgoCD retire celui des Applications générées, puisqu'il ne figure plus dans le rendu du catalogue.

## Mise à niveau vers le nom la-suite-donnees

Cette procédure s'applique à un déploiement dont l'Application racine s'appelle `app-of-apps`. Désormais, l'Application racine et le chart de l'App of Apps s'appellent `la-suite-donnees` : c'est le `release_name` de l'étape `app-of-apps` dans [install.yaml](ansible/vars/install.yaml). Pour un dépôt privé, le Secret des identifiants devient `la-suite-donnees-repo`.

Une Application ArgoCD ne se renomme pas. Il faut supprimer l'ancienne racine sans cascade, puis laisser l'installateur créer la nouvelle. Celle-ci reprend les Applications générées sans recréer leurs pods.

> ⚠️ Ne supprimez jamais `app-of-apps` en cascade : si elle porte le finalizer de suppression en cascade, sa suppression supprime toutes les applications et leurs données. Ne laissez pas non plus les deux racines coexister : elles se disputeraient les Applications générées. C'est pourquoi l'installateur refuse de créer `la-suite-donnees` tant que `app-of-apps` existe.

1. **Sauvegarder** les bases de données, par précaution.
2. **Pousser** cette version sur la révision suivie par l'App of Apps. Le changement de nom ne modifie pas le rendu du catalogue : aucune Application n'est modifiée. Ne modifiez pas le catalogue avant la fin de la procédure : entre les étapes 3 et 4, aucune racine ne l'applique.
3. **Supprimer `app-of-apps` sans cascade**, au choix :
   - avec la CLI `argocd` (étape `argocd-cli`) : `argocd app delete app-of-apps --cascade=false` ;
   - dans l'interface d'ArgoCD, avec le bouton *Delete* de l'Application `app-of-apps`, propagation *Non-cascading* ;
   - avec `kubectl`, en retirant d'abord le finalizer. Ce patch fonctionne que la racine porte un finalizer ou non. Sans ce retrait, `kubectl delete` supprime tout.

     ```bash
     kubectl patch application app-of-apps -n <argocd_namespace> --type merge \
       -p '{"metadata":{"finalizers":null}}'
     kubectl delete application app-of-apps -n <argocd_namespace>
     ```

   Vérifiez que `app-of-apps` a disparu et que les Applications générées sont toujours là : `kubectl get applications -n <argocd_namespace>`.
4. **Créer la nouvelle racine.** Dans [install.yaml](ansible/vars/install.yaml), vérifiez que l'étape `app-of-apps` déclare `release_name: la-suite-donnees`. N'activez qu'elle et lancez `make install-la-suite-donnee`. La racine `la-suite-donnees` est créée avec le finalizer de suppression en cascade et reprend les Applications existantes.
5. **Vérifier.**
   - `kubectl get applications -n <argocd_namespace>` : `la-suite-donnees` est `Synced` et `Healthy`, et aucune Application `app-of-apps` n'existe.
   - La racine porte le finalizer : `kubectl get application la-suite-donnees -n <argocd_namespace> -o jsonpath='{.metadata.finalizers}'` affiche `resources-finalizer.argocd.argoproj.io`.
   - L'âge des pods est inchangé : `kubectl get pods -n <app_namespace>`.
6. **Dépôt privé** : l'étape 4 a créé le Secret `la-suite-donnees-repo`. Supprimez l'ancien Secret. Avec deux Secrets pour la même URL, rien ne garantit lequel ArgoCD utilise, et l'ancien garderait un jeton qui n'est plus renouvelé.

   ```bash
   kubectl delete secret app-of-apps-repo -n <argocd_namespace>
   ```

**Arrêt de l'installateur à l'étape 4**

Si `app-of-apps` existe encore, l'installateur s'arrête avant toute modification du cluster. Son message nomme cette Application. Rien n'a changé : reprenez à l'étape 3. Ce contrôle vaut pour toute Application du namespace `argocd_namespace` qui déploie le chart `charts/app-of-apps` sous un autre nom que le `release_name` de l'étape.

**Retour arrière**

1. Supprimez `la-suite-donnees` sans cascade (voir [Supprimer sans cascade](#supprimer-sans-cascade)).
2. Revenez au commit précédent, qui nomme la racine `app-of-apps`, et poussez-le sur la révision suivie.
3. Relancez l'installateur avec la seule étape `app-of-apps` activée. La racine `app-of-apps` est recréée et reprend les Applications générées. L'installateur précédent ne vérifie pas l'absence d'une autre racine : l'étape 1 doit précéder cette relance.
4. Dépôt privé : supprimez le Secret `la-suite-donnees-repo`.

## Commandes disponibles

Quelques commandes utiles :

| Commande                      | Description                                                  |
|-------------------------------|--------------------------------------------------------------|
| `make setup-dev-env`          | Configure l'environnement de développement                   |
| `make create-repo-credentials`| Crée `.argocd-repo-credentials.yaml` depuis son modèle, s'il n'existe pas |
| `make run-pre-commit`         | Exécute pre-commit sur tous les fichiers                     |
| `make test`                   | Lance les tests pytest                                       |
| `make clean`                  | Supprime les fichiers temporaires                            |
| `make install-la-suite-donnee`| Lance l'installation orchestrée de la suite                  |
| `make deploy-argocd` / `deploy-argocd-cli` | Déploie ArgoCD / sa CLI (via Ansible) |
| `make init-databases`         | Initialise les bases de données (via Ansible)                |
| `make build-trino`            | Build l'image Docker Trino personnalisée |
| `make build-superset`         | Build l'image Docker Superset personnalisée                  |
| `make build-airflow`          | Build l'image Docker Airflow personnalisée |
| `make build-polaris`          | Build l'image Docker Polaris personnalisée |

## Guides complémentaires

- [Installer l'environnement de développement](docs/guides/developpement.md)
