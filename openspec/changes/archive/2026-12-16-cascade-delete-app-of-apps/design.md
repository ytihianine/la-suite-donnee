# Design

## Context

La motivation est dans proposal.md (section Why), les exigences dans `specs/app-of-apps`, `specs/installer` et `specs/app-charts`. Cette section ne présente que l'état actuel et les contraintes qui orientent l'approche.

**État actuel**

- `charts/app-of-apps/templates/applications.yaml` génère les Applications sans `metadata.finalizers`. `tests/test_app_of_apps.py::test_applications_have_no_finalizers` vérifie cette absence.
- `ansible/playbooks/deploy-argocd.yaml` crée l'Application racine avec `kubernetes.core.k8s` (`state: present`, sans `apply`), sans finalizer. `tests/test_install.py::test_deploy_argocd_builds_root_application_from_install_settings` vérifie cette absence.
- La racine synchronise les Applications générées avec `prune: true` et `selfHeal: true`. Comme elles sont des ressources gérées par la racine, toute modification manuelle de leurs métadonnées est annulée en quelques secondes.
- Comportement d'ArgoCD : une Application qui porte `resources-finalizer.argocd.argoproj.io` supprime ses ressources gérées lorsqu'elle est supprimée, quel que soit l'outil qui la supprime. Une suppression en cascade par l'interface ou par `argocd app delete` ajoute ce finalizer si besoin, mais `kubectl delete` ne le fait pas. Aujourd'hui, même une suppression en cascade de la racine laisse donc les workloads en place, car les Applications générées n'ont pas de finalizer.
- Les clusters CNPG (`charts/postgres/config`, `charts/postgres/data`) possèdent leurs PVC par `ownerReferences` : supprimer le cluster les supprime. Les bases legacy (Bitnami `postgresql` 18.12.25) créent leur PVC par `volumeClaimTemplates`. Par défaut, Kubernetes conserve ce PVC quand le StatefulSet est supprimé.
- Dans `charts/airflow`, la persistance est désactivée pour les workers, le triggerer et Redis. Aucun autre chart applicatif ne déclare de volume persistant dans son `values-prod.yaml`. Les valeurs par défaut des charts amont ne sont pas vérifiées aujourd'hui.
- `scripts/helm-template.sh`, lancé par le workflow Helm Render, rend chaque chart avec son `values-prod.yaml` et refuse déjà les ressources `argoproj.io` hors de `charts/app-of-apps`.

## Goals / Non-Goals

**Goals:**

- Un seul mécanisme, le finalizer d'ArgoCD, couvre la suppression de la racine et la désactivation d'une entrée, quel que soit l'outil utilisé.
- Une suppression complète ne laisse aucun PVC, y compris ceux des StatefulSets.
- La suppression sans cascade reste disponible pour le retour arrière, sans course avec le self-heal.

**Non-Goals:**

- Ordonner la suppression : les applications ne sont pas forcément supprimées avant leurs bases (voir Risks).
- Une exception de cascade par entrée du catalogue (`keepResources`, `Delete=false` sur les données) : la cascade porte sur tout, données comprises.

## Decisions

### D1. Finalizer « foreground » sur toutes les Applications

La racine et chaque Application générée portent `resources-finalizer.argocd.argoproj.io`. Avec cette variante « foreground », ArgoCD attend la suppression de chaque ressource, et de ses dépendants, avant de retirer l'Application. La racine reste donc `Terminating` jusqu'à la fin : on sait quand la suppression est terminée (`kubectl wait --for=delete`).

Alternatives écartées :

- `resources-finalizer.argocd.argoproj.io/background` : l'Application disparaît avant ses ressources. Une réinstallation lancée trop tôt entrerait en collision avec des ressources en cours de suppression.
- S'en remettre à la cascade de l'interface et de la CLI : `kubectl delete` ne déclencherait rien, et les Applications générées, sans finalizer, laisseraient leurs ressources en place de toute façon.

### D2. Finalizer fixe dans le template, sans réglage

Le template écrit le finalizer en dur dans chaque Application générée. Il n'existe ni value globale ni option par entrée : la désactivation et la suppression de la racine ont le même effet, et le self-heal rétablit le finalizer s'il est retiré à la main.

Alternative écartée : `Prune=false` sur les Applications générées pour conserver les ressources d'une entrée désactivée. La racine ne supprimerait plus du tout l'Application, qui resterait active et `OutOfSync`, et le catalogue ne piloterait plus vraiment les applications.

### D3. Finalizer de la racine posé par l'installateur

La définition de la racine dans `deploy-argocd.yaml` contient `metadata.finalizers: [resources-finalizer.argocd.argoproj.io]`. Pour une racine existante, `kubernetes.core.k8s` applique un merge patch : la liste des finalizers est remplacée par celle-ci, sans recréer l'Application. Aucun autre finalizer n'est attendu sur la racine, puisque le catalogue ne déclare pas de hook `PostDelete`.

La racine n'est pas gérée par Git. Le finalizer de la racine n'arrive donc qu'à la relance de l'étape `app-of-apps`, alors que celui des Applications générées arrive par un simple push.

### D4. PVC des bases legacy supprimés avec leur StatefulSet

Dans `values-prod.yaml` des deux charts legacy, on règle `postgresql.primary.persistentVolumeClaimRetentionPolicy` : `enabled: true`, `whenDeleted: Delete`, `whenScaled: Retain`. Le réglage vaut pour les deux modes, conformément à l'exigence « Même chart, même résultat dans les deux modes ». `whenScaled: Retain` évite de perdre des données lors d'une réduction du nombre de réplicas : seule la suppression compte ici.

Le champ est modifiable sur un StatefulSet existant : une synchronisation suffit, sans recréer le StatefulSet. Il demande Kubernetes 1.27 ou plus récent, où la fonctionnalité est activée par défaut. Elle est stable depuis la 1.32.

Alternative écartée : injecter ce réglage seulement en mode `argocd`, par le catalogue. Cela casserait la parité des deux modes et le test d'alignement du catalogue.

### D5. Vérification des StatefulSets dans le rendu CI

`scripts/helm-template.sh` transmet le rendu de chaque chart applicatif à un petit script Python (PyYAML), `scripts/check-pvc-retention.py`. Le script échoue, en nommant le chart et le StatefulSet, si un StatefulSet déclare des `volumeClaimTemplates` sans `persistentVolumeClaimRetentionPolicy.whenDeleted: Delete`. Le workflow Helm Render installe Python et PyYAML. Les PVC des clusters CNPG, créés par l'opérateur, ne sont pas rendus et ne sont donc pas couverts par ce script : ils sont supprimés avec leur cluster.

Cette vérification couvre aussi les valeurs par défaut des charts amont (par exemple Redis dans Superset). Si elle signale un chart, on le corrige dans le même changement.

Alternative écartée : un test pytest qui rend les charts. Il lui faudrait `helm dependency build`, donc le réseau, et il serait ignoré en local la plupart du temps.

### D6. Le Secret du dépôt privé reste en dehors de la cascade

`app-of-apps-repo` n'est pas une ressource gérée par ArgoCD. Le rattacher à la racine par une `ownerReference` le ferait supprimer par Kubernetes à toute suppression de la racine, même sans cascade. Les Applications générées, qui restent en place, ne pourraient alors plus lire le dépôt privé, ce qui casserait le retour arrière. La procédure de suppression complète du README le supprime explicitement.

### D7. Suppression sans cascade

- **Racine** : `argocd app delete app-of-apps --cascade=false`, l'option « Non-cascading » de l'interface, ou bien retrait du finalizer (`kubectl patch ... --type json -p '[{"op":"remove","path":"/metadata/finalizers"}]'`) suivi de `kubectl delete`. Rien ne gère la racine, donc rien ne rétablit le finalizer entre les deux commandes.
- **Application générée** : la racine rétablirait son finalizer, puis la recréerait. Pour retirer une application du catalogue en gardant ses ressources, le README décrit la marche suivante :
  1. supprimer la racine sans cascade ;
  2. retirer le finalizer de l'Application, puis la supprimer ;
  3. désactiver l'entrée et pousser la modification ;
  4. relancer l'étape `app-of-apps`.

### D8. Tests et documentation

- `tests/test_app_of_apps.py` : le test d'absence de finalizer devient un test de présence, avec exactement `["resources-finalizer.argocd.argoproj.io"]` sur chaque Application générée.
- `tests/test_install.py` : la définition de la racine porte le même finalizer.
- README, section « Désactiver une application » : elle annonce la suppression des ressources et des données, y compris lors d'un changement de `name`. La procédure « Supprimer volontairement les ressources d'une application », devenue inutile, est retirée.
- README, nouvelles sections : « Supprimer la Suite Donnée » (sauvegarde, suppression, attente, vérification, Secret du dépôt) et « Supprimer sans cascade » (D7).
- README, migration : le retour arrière passe par une suppression sans cascade. Une section de mise à niveau est ajoutée (voir Migration Plan).
- Commentaires du catalogue et du template, ligne `charts/app-of-apps/` d'AGENTS.md.

## Risks / Trade-offs

- **Une erreur dans le catalogue supprime des données** (entrée retirée, `enabled` mal placé, `name` changé). → Avertissements dans le catalogue et le README, sauvegarde avant toute modification d'une entrée de base, revue de PR. Un rendu en échec, par exemple sur des noms en double, ne supprime rien.
- **ArgoCD arrêté ou désinstallé avant la fin de la suppression** : les Applications restent `Terminating` et bloquent la suppression du namespace. → Le README demande de supprimer la racine et d'attendre sa disparition avant de toucher à ArgoCD. Pour en sortir, on retire les finalizers à la main ; les ressources restantes sont alors à supprimer à la main.
- **Ordre de suppression non garanti** : une application peut perdre sa base avant de s'arrêter. → Sans conséquence pour une suppression complète. Les journaux d'erreur pendant la suppression sont attendus.
- **Ressources hors du suivi d'ArgoCD** : objets créés à l'exécution sans `ownerReference`, hooks en échec, etc. → La procédure du README finit par une vérification (`kubectl get all,pvc,secret,configmap -n <app_namespace>`). La vérification de D5 couvre les StatefulSets.
- **Entrée `cnpg-operator` activée** : la cascade supprimerait l'opérateur, partagé par tout le cluster, et éventuellement ses CRD. → L'entrée reste désactivée et réservée à un administrateur. Un avertissement est ajouté à son commentaire dans le catalogue et au README.
- **Bascule d'une base legacy vers CNPG** : les deux entrées d'une base portent le même nom d'Application. La bascule modifie donc l'Application sans la supprimer, mais sa synchronisation supprime le StatefulSet legacy et, désormais, son PVC. Jusqu'ici, le PVC restait en place et permettait de revenir en arrière. → L'avertissement de la section Bases de données du README le dit : la sauvegarde avant bascule devient la seule voie de retour.
- **Kubernetes antérieur à 1.27** : la politique de rétention est ignorée et les PVC des bases legacy restent. → La vérification finale du README les montre.
- **Réinstallation pendant une suppression** : l'installateur mettrait à jour une racine `Terminating`. → Le README demande d'attendre la disparition de la racine.

## Migration Plan

Pour un déploiement existant :

1. **Sauvegarder** les bases. À partir de l'étape 2, désactiver une entrée supprime ses données.
2. **Pousser** le changement sur la révision suivie. Les Applications générées reçoivent le finalizer à la synchronisation de la racine, sans recréation de pods. Les StatefulSets legacy reçoivent la politique de rétention.
3. **Relancer** l'installateur avec la seule étape `app-of-apps` activée. La racine reçoit le finalizer.
4. **Vérifier** que chaque Application porte le finalizer :
   ```bash
   kubectl get applications -n <argocd_namespace> \
     -o custom-columns=NOM:.metadata.name,FINALIZERS:.metadata.finalizers
   ```

**Retour arrière.** Revenir au commit précédent et pousser : ArgoCD retire le finalizer des Applications générées, car il ne figure plus dans le rendu. Retirer ensuite celui de la racine à la main, car le merge patch de l'ancien installateur ne le supprime pas :

```bash
kubectl patch application app-of-apps -n <argocd_namespace> --type json \
  -p '[{"op":"remove","path":"/metadata/finalizers"}]'
```

## Open Questions

- Lors d'une suppression en cascade, ArgoCD supprime-t-il les ressources de hook encore présentes, par exemple un Job d'initialisation de Superset en échec ? Le test en cluster de la tâche de vérification tranchera. Au pire, il faut ajouter une ligne à la vérification finale du README ; l'approche ne change pas.
