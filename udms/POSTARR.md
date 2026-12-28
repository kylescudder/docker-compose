# Postarr on UDMS

[Authoritative configuration](https://github.com/kylescudder/postarr/blob/main/README.md)
(and [image build](https://github.com/kylescudder/postarr/blob/main/Dockerfile)).

Postarr shows the poster, title and progress of whatever is playing in Emby on a
portrait display. `compose/udms/postarr.yml` runs the published image on the default
UDMS bridge at `postarr:3228` and reaches Emby at `emby:8096`. It follows Trackarr's
UID/GID, resource limits and read-only filesystem pattern, with no host port or media
mount. Accounts, sessions and profile photos use a dedicated `postarr` database on the
existing `sortarr-db` service. The one-shot `postarr-migrate` applies migrations with
the owner role and exits before `postarr` starts.

## Host configuration

Add these to the ignored `udms/.env` on Forge (placeholders, not credentials). Do not
commit credentials or print a fully rendered Compose configuration.

```dotenv
POSTARR_IMAGE_TAG=main
POSTARR_CF_ACCESS_AUD=<audience of the Forge Postarr Access application>
POSTARR_CF_ACCESS_DISPLAY_CLIENT=<client ID of the Postarr display service token>
POSTARR_DB_OWNER_PASSWORD=<random>
POSTARR_DB_RUNTIME_PASSWORD=<random>
POSTARR_DATABASE_URL=postgresql://postarr_runtime:<runtime password>@sortarr-db:5432/postarr
POSTARR_MIGRATE_DATABASE_URL=postgresql://postarr_owner:<owner password>@sortarr-db:5432/postarr
POSTARR_BETTER_AUTH_SECRET=<stable random secret, at least 32 characters>
POSTARR_BREVO_API_KEY=<transactional Brevo API key>
POSTARR_AUTH_ALLOWED_EMAILS=<comma-separated allowlist>
```

The Emby key is not in `.env`. It is entered in Postarr's own settings and saved with
the chosen screen in `$DOCKERDIR/appdata/postarr/connection.json` (mode 0600, in a 0700
directory owned by 501:20). Include that directory and the database in host backups.

## Database

Create the database and roles once, from the `udms` directory, after adding the two
`POSTARR_DB_*_PASSWORD` values to `.env`:

```sh
set -a; . ./.env; set +a
docker --context colima exec -i \
  -e POSTARR_DB_OWNER_PASSWORD -e POSTARR_DB_RUNTIME_PASSWORD \
  sortarr-db psql -U postgres -d postgres < compose/udms/postarr/create-database.sql
```

`postarr_owner` runs migrations only. `postarr_runtime` reads and writes rows, with no
schema CREATE or migration-journal access, and at most 8 connections.

## Access

`postarr.thescudders.org` has its own Access application, **Forge Postarr** (Kyle only,
12-hour session), in front of Better Auth. It is separate from the blanket
`Forge UDMS arr stack` application because Postarr verifies the signed Access session
for this exact audience on every request. Anything that skips Access, including a
direct request on the Docker network, gets 403. If the Access application is recreated,
update `POSTARR_CF_ACCESS_AUD`.

The Raspberry Pi can't complete a sign-in, so it uses the **postarr-pi-display** service
token, admitted to this application only by the `postarr-pi-display` Service Auth policy.
Postarr matches the token's client ID to `POSTARR_CF_ACCESS_DISPLAY_CLIENT` and lets it
read the display and nothing else: no settings, sign-in, profiles or changes. The client
secret is kept only on the Pi. To cut the Pi off, delete the token in Cloudflare or clear
the variable and restart Postarr. To replace a lost Pi, delete the token and make a new one.

## Update and rollback

From the `udms` directory, start **only** Postarr:

```sh
docker --context colima compose config --quiet
docker --context colima compose pull postarr postarr-migrate
docker --context colima compose up -d --no-deps postarr-migrate
docker --context colima compose logs postarr-migrate
docker --context colima compose up -d --no-deps --wait postarr
```

Expect `postarr-migrate` to exit 0 and a healthy `postarr`. Then run
`python3 udms/verify-cloudflare.py` from the repository root. Health does not prove
Emby connectivity, so sign in and check the display too.

For rollback, set `POSTARR_IMAGE_TAG=sha-<full previously checked commit>` in `.env` and
repeat the Postarr-only commands. Do not restart Emby, the rest of UDMS or the tunnel
just to update Postarr.
