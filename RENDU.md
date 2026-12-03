# 📝 Rendu de l'équipe

> Chaque section est rédigée par le(s) titulaire(s) du rôle, **dans une PR relue par un autre
> membre**. Réponses courtes et précises : 3 à 6 lignes, avec une commande ou un extrait de
> code quand c'est utile. Le post-mortem est rédigé ensemble.

**Équipe** : … · **Dépôt** : … · **Release** : `v1.0.0`

---

## 1. Rôle API — @…

**Q1.** Pourquoi `POST /upload` renvoie-t-il `202 Accepted` et pas `200 OK` ? Que doit faire le client ensuite ?

> …

**Q2.** Dans quel ordre l'API écrit-elle dans S3, DynamoDB et SQS ? Que se passerait-il si on envoyait le message SQS **avant** d'écrire `PENDING` ?

> …

**Q3.** Comment l'API obtient-elle ses identifiants AWS en compose, puis en Swarm ? Pourquoi garder un « repli » sur les variables d'environnement ?

> …

**Q4.** Comparez `docker history` de votre image avant / après le multi-stage. Qu'est-ce qui a disparu de l'image finale, et pourquoi la taille ne baisse-t-elle pas autant qu'espéré ?

> …

## 2. Rôle Worker — @Thomas-Ncle

**Q1.** Que se passe-t-il si le worker plante **entre** `receive_message` et `delete_message` ? Le fichier est-il perdu ? Peut-il être traité deux fois ?

> Le fichier reste dans S3 : recevoir un message ne le supprime pas, et SQS rend le message visible
> à nouveau après la fin du `VisibilityTimeout`. Il ne sera donc pas perdu, mais pourra être livré
> une seconde fois (livraison « at least once »). Le traitement doit être idempotent.

**Q2.** Quelle différence faites-vous entre une erreur « définitive » (→ `FAILED`) et une erreur « passagère » (→ retry puis DLQ) ? Donnez un exemple de chaque.

> Une erreur définitive concerne un contenu ou une ressource qui ne pourra pas être traité avec
> succès : le worker écrit `FAILED`, supprime le message. Exemple : fichier absent dans S3.
> Une erreur passagère peut disparaître : le worker remet immédiatement la visibilité à `0`,
> compte un échec et laisse SQS le redélivrer jusqu'à la redrive vers la DLQ (`ReceiveCount=3`).
> Exemple : JSON invalide ou indisponibilité temporaire de DynamoDB/S3.

**Q3.** Pourquoi un long polling (`WaitTimeSeconds=10`) plutôt qu'une boucle `receive_message` + `sleep(1)` ?

> Le long polling fait attendre SQS jusqu'à 10 secondes pour qu'un message arrive, au lieu
> d'interroger vide la file une fois par seconde. Il réduit les appels vides, la latence inutile
> et la charge réseau/AWS ; `receive_message` reste bloquant au maximum 10 secondes.

**Q4.** Avec 2 replicas du worker en Swarm, comment SQS évite-t-il qu'un même message soit traité par les deux en même temps ? Montrez-le avec une requête PromQL.

> Lorsqu'un replica reçoit un message, SQS le masque aux autres consommateurs pendant le
> `VisibilityTimeout`. Un autre replica ne peut donc pas le recevoir tant qu'il n'est pas rendu
> visible ou supprimé. PromQL peut montrer les deux replicas actifs puis leur débit agrégé :
> `count(up{job="worker"} == 1)` et `sum by (instance) (rate(jobs_processed_total[1m]))`.

## 3. Rôle Plateforme — @Xupaki

**Q1.** Pourquoi le worker n'est-il **pas** sur le réseau `front` ? Quel risque concret cela évite-t-il ?

> Le worker n'a aucune raison de recevoir des connexions de l'extérieur : il lit la file SQS et écrit dans DynamoDB, donc il n'a besoin que du réseau back. Si l'API, qui est exposée, était compromise, l'attaquant ne pourrait pas joindre le worker depuis front. Seuls api et prometheus font le pont entre les deux réseaux. C'est le principe du moindre privilège appliqué au réseau.

**Q2.** Named volume ou bind mount : lequel avez-vous utilisé pour quoi, et pourquoi ?

> J'ai utilisé des named volumes (`floci-data`, `prometheus-data`, `grafana-data`) pour les données, car Docker les gère lui-même et elles survivent à la suppression des conteneurs. J'ai gardé des bind mounts en lecture seule (`:ro`) pour la configuration (`init-aws.sh`, `prometheus.yml`, provisioning Grafana), parce que ces fichiers sont dans le dépôt et doivent suivre le code.

**Q3.** Pourquoi `docker stack deploy` a-t-il besoin d'une registry, alors que `docker compose` non ?

> `docker compose` construit les images sur la machine où il tourne, avec `build:`. `docker stack deploy` ignore `build:` : en Swarm, chaque nœud doit pouvoir télécharger l'image lui-même. On pousse donc les images dans une registry (ici `localhost:5000`) avant de déployer.

**Q4.** Les Docker secrets n'existent qu'en mode Swarm. Où se trouve le secret dans le conteneur, et en quoi est-ce mieux qu'une variable d'environnement ?

> Le secret est monté comme un fichier dans `/run/secrets/<nom>`, en mémoire. Contrairement à une variable d'environnement, il n'apparaît pas dans `docker inspect`, dans l'environnement du processus ni dans les logs, et il n'est envoyé qu'aux conteneurs qui en ont besoin. L'API et le worker le lisent avec `read_secret()`, avec un repli sur la variable d'environnement en mode compose.

## 4. Rôle CI & Ops — @…

**Q1.** Pourquoi scanner l'image **avant** de la pousser sur GHCR, et pas après ?

> …

**Q2.** Pourquoi la protection de `main` exige-t-elle le job `ci-ok` plutôt que directement `e2e` ? (Indice : que vaut un job *sauté* pour GitHub ?)

> …

**Q3.** Pourquoi Prometheus utilise-t-il `tasks.api` en Swarm et pas `api` ?

> …

**Q4.** Collez une capture (ou la requête PromQL) du panel Grafana le plus utile pendant `./scripts/load.sh`, et expliquez ce qu'il montre.

> …

## 5. Questions d'équipe

**E1.** Décrivez le rolling update de l'API (version affichée par `/healthz` avant/après) et le rollback sur l'image cassée : commandes, durée, y a-t-il eu une coupure ?

> …

**E2.** Quelle modification du contrat (`docs/CONTRAT.md`) avez-vous dû négocier entre rôles ? Lien vers l'issue ou la PR.

> …

**E3.** Quelle review vous a fait trouver un vrai problème ? Lien vers le commentaire.

> …

**E4.** Si vous deviez passer de 1 à 3 nœuds Swarm, que faudrait-il changer (registry, volumes, Floci…) ?

> …

## 6. Post-mortem d'incident (séquence 4)

| | |
|---|---|
| Issue | #… |
| PR de correction | #… |
| Détecté à / résolu à | … / … |

**Résumé** (2 lignes, compréhensible par un non-technicien) :

> …

**Chronologie** :

| Heure | Événement |
|---|---|
| | |

**Cause racine** (les « 5 pourquoi ») :

> …

**Ce qui a bien marché / ce qui a mal marché** :

> …

**Actions pour que ça ne se reproduise pas** (avec un responsable chacune) :

- [ ] …
