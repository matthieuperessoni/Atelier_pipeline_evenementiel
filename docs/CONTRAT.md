# 📜 Contrat d'interface — v1

> Source de vérité partagée par l'API, le worker, la plateforme et la CI.
> À remplir **ensemble** en séquence 0, puis à valider dans l'issue « Contrat d'interface v1 »
> (template `📜 Contrat d'interface`). Toute modification ultérieure passe par une PR relue
> par les rôles concernés.
>
> Validé par : API ☐ · Worker ☐ · Plateforme ☐ · CI & Ops ☐

## Ressources AWS (Floci)

| Élément | Valeur |
|---|---|
| Endpoint (dans le réseau Docker) | `http://floci:4566` |
| Région | `us-east-1` |
| Bucket S3 | `uploads` |
| Queue SQS | `jobs` |
| Dead-letter queue | `jobs-dlq`, `maxReceiveCount=3` |
| Table DynamoDB | `results`, clé de partition `job_id` (type `S`), facturation `PAY_PER_REQUEST` |
| Clé S3 d'un fichier | `<job_id>/<filename>` |

Les ressources sont créées par `infra/init/init-aws.sh` (service `init`), qui peut être relancé sans erreur.

## Message SQS (JSON, publié par l'API)

```json
{
  "job_id": "3f2b8c1e-5a6d-4e7f-9b0a-1c2d3e4f5a6b",
  "bucket": "uploads",
  "key": "3f2b8c1e-5a6d-4e7f-9b0a-1c2d3e4f5a6b/rapport.pdf",
  "submitted_at": "2026-12-03T10:15:00+00:00"
}
```

## Item DynamoDB (`results`)

| Attribut | Type | Écrit par | Remarque |
|---|---|---|---|
| `job_id` | S | API | clé de partition, UUID v4 |
| `status` | S | API puis worker | valeurs possibles : `PENDING`, `DONE`, `FAILED` |
| `filename` | S | API (repris par le worker) | nom du fichier nettoyé (`secure_filename`) |
| `submitted_at` | S | API | date ISO 8601 en UTC |
| `lines` | N | worker | si `DONE` |
| `words` | N | worker | si `DONE` |
| `bytes` | N | worker | si `DONE` |
| `sha256` | S | worker | si `DONE`, empreinte hexadécimale |
| `processed_at` | S | worker | si `DONE`, date ISO 8601 en UTC |
| `error` | S | worker | si `FAILED`, contient « introuvable » quand l'objet S3 manque |

## API HTTP (port 8000)

| Route | Requête | Réponses |
|---|---|---|
| `POST /upload` | multipart, champ `file` (10 Mo max) | `202 {"job_id": "..."}` · `400 {"error": ...}` si `file` manque |
| `GET /status/<job_id>` | aucune | `200` avec l'item DynamoDB · `404 {"error": ...}` si inconnu |
| `GET /healthz` | aucune | `200 {"status": "ok", "version": "..."}` si Floci répond · `503 {"status": "error"}` sinon |
| `GET /metrics` | aucune | `200`, format texte Prometheus |

L'API écrit toujours dans cet ordre : S3, puis DynamoDB (`PENDING`), puis SQS.

## Gestion des erreurs du worker

| Cas | Décision |
|---|---|
| Succès | item `DONE` avec les statistiques, `delete_message`, `jobs_processed_total` +1 |
| Fichier S3 absent | item `FAILED` avec `error`, `delete_message`, `jobs_failed_total` +1 |
| Message illisible | visibilité remise à 0, nouvel essai ; après 3 réceptions, SQS le déplace dans `jobs-dlq` ; `jobs_failed_total` +1 |

Le worker ne doit jamais s'arrêter à cause d'un message.

## Métriques Prometheus

| Service | Port | Métriques |
|---|---|---|
| API | 8000 (`/metrics`) | `uploads_total` (Counter), `http_requests_total{route,code}` (Counter), `upload_bytes` (Histogram) |
| Worker | 9100 (`/metrics`) | `jobs_processed_total` (Counter), `jobs_failed_total` (Counter), `job_processing_seconds` (Histogram) |

## Configuration commune

| Variable | Défaut |
|---|---|
| `AWS_ENDPOINT_URL` | `http://floci:4566` |
| `AWS_DEFAULT_REGION` | `us-east-1` |
| `BUCKET_NAME` | `uploads` |
| `QUEUE_NAME` | `jobs` |
| `TABLE_NAME` | `results` |
| `SECRETS_DIR` | `/run/secrets` |
| `METRICS_PORT` (worker) | `9100` |
| `APP_VERSION` (API) | valeur de `ARG APP_VERSION` au build |

**Secrets** : deux Docker secrets, `aws_access_key_id` et `aws_secret_access_key`, utilisés par l'API, le worker et l'init. Ils sont lus dans `/run/secrets/<nom>`. S'ils sont absents (mode compose), on se rabat sur les variables d'environnement `AWS_ACCESS_KEY_ID` et `AWS_SECRET_ACCESS_KEY`.
