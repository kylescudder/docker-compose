# Trackarr on UDMS

[Authoritative configuration](https://github.com/kylescudder/trackarr/blob/main/README.md)
(and [image build](https://github.com/kylescudder/trackarr/blob/main/Dockerfile)).

Trackarr reads Emby's activity log and draws a clean watch history as a timeline:
each film or episode paired start to finish, without trailers, extras, music or
repeated log lines. `compose/udms/trackarr.yml` runs the published Bun/TanStack Start
image on the default UDMS bridge, at `trackarr:3212`, and reaches Emby directly at
`emby:8096`. It follows Sortarr's UID/GID, resource limits and read-only filesystem
pattern. There is no host port or media mount. Accounts, sessions and profile photos
use a dedicated `trackarr` database on the existing `sortarr-db` PostgreSQL service.
The one-shot `trackarr-migrate` applies committed migrations with the owner role and
exits before `trackarr` starts. The Bun healthcheck calls `/api/health`, whose JSON
includes the image revision. Health does not prove Emby connectivity.

## Host configuration

Use the existing ignored `udms/.env` on Forge, with its existing private permissions
and secret-management process. Do not commit credentials or print a fully rendered
Compose configuration with real secrets. Add the following (placeholders, not
credentials):

```dotenv
TRACKARR_IMAGE_TAG=main
TRACKARR_EMBY_API_KEY=<Emby API key named "Trackarr">
TRACKARR_DB_OWNER_PASSWORD=<random>
TRACKARR_DB_RUNTIME_PASSWORD=<random>
TRACKARR_DATABASE_URL=postgresql://trackarr_runtime:<runtime password>@sortarr-db:5432/trackarr
TRACKARR_MIGRATE_DATABASE_URL=postgresql://trackarr_owner:<owner password>@sortarr-db:5432/trackarr
TRACKARR_BETTER_AUTH_SECRET=<stable random secret, at least 32 characters>
TRACKARR_BREVO_API_KEY=<transactional Brevo API key>
TRACKARR_AUTH_ALLOWED_EMAILS=<comma-separated allowlist>
```

Create the Emby key in Emby under Dashboard → Advanced → API Keys. Trackarr only reads
with it (`/System/ActivityLog/Entries`, `/Sessions`, `/Users`, `/Items` and item
images). The key is sent as a header and never reaches the browser. The origin, the
sender (`trackarr@kylescudder.co.uk`, on the domain already authenticated in Brevo)
and the daily email budget of 40 are fixed in the Compose file. `BETTER_AUTH_URL`
equals `APP_ORIGIN` and is HTTPS. Open sign-up is disabled.

**Every allowlisted member sees every Emby user's watch history.** The allowlist is the
privacy boundary, so keep it to people who may see the whole household's viewing.

## Database

Create the database and roles once, from the `udms` directory, after adding the two
`TRACKARR_DB_*_PASSWORD` values to `.env`. The passwords are passed by name from the
environment, so they never appear on a command line:

```sh
set -a; . ./.env; set +a
docker --context colima exec -i \
  -e TRACKARR_DB_OWNER_PASSWORD -e TRACKARR_DB_RUNTIME_PASSWORD \
  sortarr-db psql -U postgres -d postgres < compose/udms/trackarr/create-database.sql
```

`trackarr_owner` owns the database and public schema and runs migrations only.
`trackarr_runtime` can connect and read and write rows (default privileges from the
owner), with no schema CREATE or migration-journal access, and at most 8 connections.
Public database and schema permissions are revoked. Do not reuse Sortarr's or
Listarr's roles, and include the new database in the host PostgreSQL backups.

## Public tunnel route and access

`cloudflare/ingress.json` records `trackarr.thescudders.org` → `http://trackarr:3212`.
That file does not provision the remotely managed tunnel. Publishing the route and
its proxied CNAME (to the `forge-udms` tunnel) is a separate, authorized step.

Do not add Trackarr to the blanket `Forge UDMS arr stack` Access application.
Better Auth is its only gate:

- signed out, every page redirects to `/auth/sign-in`;
- every API route answers 401;
- only verified addresses still on the allowlist may read anything.

`verify-cloudflare.py` lists Trackarr in `APP_GATED` and checks exactly that.
If it should also sit behind Access, add the hostname to that Access application
and remove it from `APP_GATED`.

## Validation and authorized rollout

Offline validation from the repository root (no daemon or secrets needed):

```sh
HOSTNAME=udms DOCKERDIR=/tmp/udms-validation TZ=Europe/London PUID=501 PGID=20 \
  docker compose --env-file /dev/null -f udms/docker-compose.yml config --quiet
python3 -m unittest discover -s udms -p 'test_*.py'
```

After explicit deployment authorization, configure the host secrets, create the
database (above), and start **only** Trackarr from the `udms` directory:

```sh
docker --context colima compose config --quiet
docker --context colima compose pull trackarr trackarr-migrate
docker --context colima compose up -d --no-deps trackarr-migrate
docker --context colima compose logs trackarr-migrate
docker --context colima compose up -d --no-deps trackarr
docker --context colima compose ps trackarr
docker --context colima exec trackarr bun -e 'console.log(await (await fetch("http://127.0.0.1:3212/api/health")).json())'
```

Expect `trackarr-migrate` to exit 0, a healthy `trackarr` container, and
`{"status":"ok","revision":"<commit>"}`. After the tunnel route and DNS are published,
run `python3 udms/verify-cloudflare.py`. Trackarr's sign-in redirect and API 401
must pass, and the other hosts' Access checks must be unchanged. Then sign in as an
allowlisted member and check the timeline against Emby's own activity log: trailers
and extras are gone, and what is playing shows at the top.

For rollback, set `TRACKARR_IMAGE_TAG=sha-<full previously checked commit>` in the
private host `.env`, then repeat the Trackarr-only pull/up commands. Do not restart
Emby, the rest of UDMS or the tunnel just to update Trackarr.
