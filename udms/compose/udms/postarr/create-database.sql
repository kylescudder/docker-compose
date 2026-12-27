-- Run once, by hand, on the existing sortarr-db service (see POSTARR.md).
-- Mirrors the Sortarr and Trackarr roles: postarr_owner owns the database and runs
-- migrations (the postarr-migrate one-shot); postarr_runtime, used by the
-- app, can only read and write rows, with no DDL or migration-journal access.
-- Passwords are read from the environment, so they never appear in a command
-- line or in this file.
\set ON_ERROR_STOP on
\getenv owner_password POSTARR_DB_OWNER_PASSWORD
\getenv runtime_password POSTARR_DB_RUNTIME_PASSWORD
\if :{?owner_password}
\else
  \echo 'POSTARR_DB_OWNER_PASSWORD is not set; nothing was created.'
  \quit
\endif
\if :{?runtime_password}
\else
  \echo 'POSTARR_DB_RUNTIME_PASSWORD is not set; nothing was created.'
  \quit
\endif
CREATE ROLE postarr_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE postarr_runtime LOGIN PASSWORD :'runtime_password' CONNECTION LIMIT 8;
CREATE DATABASE postarr OWNER postarr_owner;
REVOKE ALL ON DATABASE postarr FROM PUBLIC;
GRANT CONNECT ON DATABASE postarr TO postarr_owner, postarr_runtime;
\connect postarr
ALTER SCHEMA public OWNER TO postarr_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO postarr_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE postarr_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO postarr_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE postarr_owner IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO postarr_runtime;
