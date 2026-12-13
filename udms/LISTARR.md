# Listarr on UDMS

[Authoritative configuration](https://github.com/kylescudder/listarr/blob/main/README.md)
(and [image build](https://github.com/kylescudder/listarr/blob/main/Dockerfile)).

`compose/udms/listarr.yml` runs the published Bun/TanStack Start image on the default
UDMS bridge, at `listarr:3211`. It follows Sortarr's UID/GID, resource limits and
read-only filesystem pattern. There is no host port or media mount. Authentication and profile photos use a
dedicated `listarr` database on the existing `sortarr-db` PostgreSQL service;
`listarr-migrate` applies committed migrations with its owner role. Drafts live in browser local storage; exported URLs contain
immutable movie IDs. The Bun healthcheck calls `/api/health`; its JSON includes the
image revision. Health does not prove TMDB, Clerk or Radarr connectivity.

## Host configuration

Use the existing ignored `udms/.env` on Forge, with its existing private permissions
and secret-management process. Do not commit credentials or print a fully rendered
Compose configuration with real secrets. `TMDB_READ_TOKEN` is a TMDB **API Read
Access Token**, not Trailarr's v3 `TMDB_API_KEY`. It is passed only to the server;
never prefix it with `VITE_`, add it to a URL, or bake it into the client.

Add the following values to that host file (placeholders below are not credentials):

```dotenv
LISTARR_TMDB_READ_TOKEN=<TMDB API Read Access Token>
LISTARR_APP_ORIGIN=https://listarr.thescudders.org
LISTARR_FEED_ORIGIN=http://listarr:3211
LISTARR_IMAGE_TAG=main
```

The application also requires these runtime settings (all secrets stay in the
private host `.env`):

```dotenv
LISTARR_DATABASE_URL=postgresql://listarr_runtime:<runtime password>@sortarr-db:5432/listarr
LISTARR_MIGRATE_DATABASE_URL=postgresql://listarr_owner:<owner password>@sortarr-db:5432/listarr
LISTARR_BETTER_AUTH_SECRET=<stable random secret, at least 32 characters>
LISTARR_BREVO_API_KEY=<transactional Brevo API key>
LISTARR_AUTH_ALLOWED_EMAILS=<comma-separated verified-email allowlist>
```

`BETTER_AUTH_URL` follows `LISTARR_APP_ORIGIN` and must use HTTPS in production.
The sender is `listarr@kylescudder.co.uk` unless `LISTARR_AUTH_EMAIL_FROM` overrides
it; its domain must be authenticated in Brevo. The per-app daily email budget
is 40. Browsing, search and feed export require sign-in; all protected requests require
a verified session whose email is still allowlisted. No Clerk keys are used by
the new image. Open sign-up is disabled.

The dedicated `listarr_owner` role owns the database and public schema, and runs
migrations only. Revoke public database/schema permissions, grant the runtime
role CONNECT and schema USAGE, and set the owner's default privileges to grant
runtime SELECT/INSERT/UPDATE/DELETE on tables and USAGE/SELECT on sequences.
The `listarr_runtime` role has no schema CREATE or migration-journal access.
Include the new database and roles in the host PostgreSQL backup procedure.
Do not expose PostgreSQL publicly or reuse Sortarr's application roles.

Direct **Create list in Radarr** additionally uses:

```dotenv
LISTARR_RADARR_URL=http://radarr:7878
RADARR_API_KEY=<existing shared UDMS Radarr API key>
LISTARR_RADARR_QUALITY_PROFILE_ID=<existing positive profile ID>
LISTARR_RADARR_ROOT_FOLDER=<existing root folder path as seen by Radarr>
```

The feed origin defaults to `http://listarr:3211`, reachable from Radarr on the
shared network. Existing exported URLs and Radarr import lists are preserved.
Film drafts remain in browser local storage. Direct creation is a real Radarr
write; verify it separately from health and anonymous feed checks.

## Public tunnel route

`cloudflare/ingress.json` includes the live
`listarr.thescudders.org` → `http://listarr:3211` route. This file does not provision
the remotely managed tunnel. The initial DNS and ingress rollout was authorized
and completed on 16 November 2026; future changes require deployment authorization. Do not add Listarr to the existing blanket
`Forge UDMS arr stack` Access application: the app owns its Better Auth sign-in gate. All pages and browsing APIs require
a verified-email allowlisted session; the existing machine feed and health routes
remain sessionless.
Check for wildcard Access policies as well. If a proxy gate is introduced later,
explicitly exempt `/api/feed` from interactive login. Apply edge rate limiting to
public search to protect the shared TMDB quota.

## Validation and authorized rollout

Offline validation from the repository root (no daemon or secrets needed):

```sh
HOSTNAME=udms DOCKERDIR=/tmp/udms-validation TZ=Europe/London PUID=501 PGID=20 \
  docker compose --env-file /dev/null -f udms/docker-compose.yml config --quiet
python3 -m unittest discover -s udms -p 'test_*.py'
```

Unrelated unset-secret warnings are expected with the empty env file. Use
`config --quiet` with the real host environment to avoid disclosing interpolated
secrets. After explicit deployment authorization, configure the host secrets,
review the resolved image, and start **only** Listarr from the `udms` directory:

```sh
docker --context colima compose config --quiet
docker --context colima compose pull listarr listarr-migrate
# Existing PostgreSQL must be healthy; migrate before replacing the app.
docker --context colima compose run --rm --no-deps listarr-migrate
docker --context colima compose up -d --no-deps --wait listarr
docker --context colima compose ps listarr
docker --context colima exec listarr bun -e 'console.log(await (await fetch("http://127.0.0.1:3211/api/health")).json())'
docker --context colima exec radarr curl --fail 'http://listarr:3211/api/feed?ids=438631'
```

Expect a healthy container, the selected image revision, and `[{"id":438631}]`
from Radarr without cookies or credentials. After authorized DNS/tunnel publication,
run `python3 udms/verify-cloudflare.py --report /tmp/listarr-cloudflare-report.json`.
It checks app-owned sign-in redirects, browsing API denial, health JSON and the exact anonymous feed, while preserving
the other hosts' Access checks. It does not create or sync a real Radarr list.
Verify TMDB search, real Better Auth sign-in, allowed/denied creation and Radarr persistence
separately during an authorized integration test. No UI change is made in this repo.

For rollback, set `LISTARR_IMAGE_TAG=sha-<full previously checked commit>` in the
private host `.env`, then repeat the Listarr-only pull/up commands after deployment
authorization. Keep the image's baked revision; do not override `LISTARR_REVISION`.
Do not restart Radarr, the rest of UDMS or the tunnel just to update Listarr.


## Better Auth cutover — 3 December 2026

Deployed `sha-6977ccdcecf298404df17c6b66614e156f4cb408`. The host `.env` pins
this immutable tag. Listarr uses a separate database and owner/runtime roles on
`sortarr-db`, the existing transactional Brevo key, a Listarr sender on the
existing authenticated `kylescudder.co.uk` domain, and the same two-address
allowlist as Sortarr. No other running service was recreated.

The owner migration completed, the container became healthy, public HTTPS health
reported the selected revision, and Radarr read the unchanged anonymous feed.
Live TMDB person search and signed-out authorization checks passed. Brevo reported
the sign-in email delivered. Inbox receipt, a real user's sign-in/passkey and a
live authenticated Radarr write still need a user smoke test. The source's
isolated suite additionally verifies auth and Radarr behavior against fixtures.

The pre-cutover private environment backup is under
`~/Backups/listarr-cutover-20261203T233853Z/`. The previous healthy revision is
`sha-113613438ec2be52059540d969020abd4b65f273`; the backup retains its legacy
settings for rollback. Keep the additive database intact during rollback.

The website now requires an allowlisted sign-in for all pages and browsing APIs.
Anonymous visitors see the app sign-in screen; only auth/recovery, health and
immutable Radarr feeds remain sessionless.
