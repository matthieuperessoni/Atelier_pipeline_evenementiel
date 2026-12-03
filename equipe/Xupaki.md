# Fiche individuelle, @Xupaki

## Rôle(s)

Plateforme, avec infra/, compose.yml et stack.yml

## Ce que j'ai livré

| PR | Titre | Issue fermée |
|---|---|---|
| #2 | chore(team): add Xupaki as Plateforme | #1 |
| #4 | feat(infra): create bucket, queues with DLQ and table idempotently | #3 |
| #14 | docs(docs): fill interface contract v1 | #13 |
| #24 | feat(infra): split front/back networks, add volumes and hardening | #23 |
| #27 | docs(infra): answer Plateforme questions in RENDU | #26 |
| #29 | feat(infra): add swarm secrets, replicas and rolling update | #28 |

J'ai aussi ouvert l'issue #5 pour signaler le bug de pr-hygiene qui bloquait toutes les PR.

## Les reviews que j'ai faites

| PR relue | Ce que j'ai vérifié / proposé |
|---|---|
| #6 | Ligne EQUIPE.md et CODEOWNERS non remplies, fiche mal nommée, README modifié par erreur, puis lignes en double dans CODEOWNERS après le conflit |
| #7 | Testé la correction du motif sur des commits conformes et non conformes, wip et feat sans scope restent bien refusés |
| #8 | Lignes des autres membres écrasées dans EQUIPE.md, puis vérifié sur le résultat de la fusion qu'il ne restait aucun @LOGIN_ |
| #15 | pytest 7/7, ruff, essai avec moto puis test d'intégration avec le vrai Floci, mon init et le durcissement, question sur un job bloqué en PENDING si SQS échoue |
| #20 | Noms DNS api et worker en compose, tasks.api et tasks.worker en Swarm, yamllint, Prometheus bien prévu sur front et back dans #24 |
| #25 | hadolint OK, user 10001 cohérent avec le compose, proposé HOME=/tmp pour l'erreur de gunicorn en lecture seule |
| #30 | pytest 7/7, ruff, hadolint, puis stack complète durcie avec tests/e2e.sh réussi et check.sh worker 10/10, remarque sur le JSON invalide en Q2 |
| #31 | Réponses relues, Q2 sur l'ordre S3, DynamoDB puis SQS et Q3 cohérente avec ma réponse sur les secrets |

## Une difficulté rencontrée et comment je l'ai résolue

Mes PR étaient refusées par le check hygiene alors que les messages de commit respectaient le format. En lisant pr-hygiene.yml, j'ai vu que la variable du motif commençait par ^ et se retrouvait au milieu du motif final. Pour GNU grep c'est une ancre de début de ligne, donc aucun commit ne pouvait passer. J'ai ouvert l'issue #5 avec la cause et la correction, Matthieu l'a corrigé dans #7 et j'ai vérifié la correction avant de l'approuver.

Autre point, mon durcissement en lecture seule a fait apparaître une erreur de gunicorn qui voulait écrire dans son dossier personnel. Je l'ai trouvée en testant l'API avec et sans durcissement, ce qui m'a aussi montré que mon premier test n'utilisait pas mon init-aws.sh.

## Ce que j'ai appris d'un autre rôle

En relisant le worker de Thomas, j'ai compris que SQS livre un message au moins une fois. Un message reçu n'est pas supprimé, il est seulement caché pendant le VisibilityTimeout. Le worker doit donc être idempotent, et un message qui échoue trois fois part dans la DLQ pour être regardé par un humain. C'est aussi pour ça que l'on peut mettre plusieurs workers sans qu'ils traitent le même fichier en même temps.

## Score `./scripts/check.sh infra` en fin d'atelier

```text
━━ Rôle Plateforme (infra/, compose.yml, stack.yml)
  ✅ Réseaux front et back déclarés
  ✅ api sur front+back, worker sur back seulement, Floci hors de front
  ✅ Named volumes floci-data, prometheus-data, grafana-data
  ✅ api durci (user 10001, cap_drop ALL, read_only, no-new-privileges)
  ✅ worker durci (user 10001, cap_drop ALL, read_only, no-new-privileges)
  ✅ stack.yml valide
  ✅ stack.yml : api et worker consomment les 2 Docker secrets
  ✅ stack.yml : api 2 replicas, update start-first + rollback
  ✅ init-aws.sh est idempotent (2 exécutions sans erreur)
  ✅ Bucket, queue, DLQ (redrive maxReceiveCount=3) et table existent
  ✅ En marche : api attachée à front, worker non
━━ Score
  infra   11 / 11
```
