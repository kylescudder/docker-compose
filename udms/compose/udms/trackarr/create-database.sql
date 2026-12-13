-- Run once, by hand, on the existing sortarr-db service (see TRACKARR.md).
-- Mirrors sortarr/initdb.sh: trackarr_owner owns the database and runs
-- migrations (the trackarr-migrate one-shot); trackarr_runtime, used by the
-- app, can only read and write rows, with no DDL or migration-journal access.
-- Passwords are read from the environment, so they never appear in a command
-- line or in this file.
\set ON_ERROR_STOP on
\getenv owner_password TRACKARR_DB_OWNER_PASSWORD
\getenv runtime_password TRACKARR_DB_RUNTIME_PASSWORD
\if :{?owner_password}
\else
  \echo 'TRACKARR_DB_OWNER_PASSWORD is not set; nothing was created.'
  \quit
\endif
\if :{?runtime_password}
\else
  \echo 'TRACKARR_DB_RUNTIME_PASSWORD is not set; nothing was created.'
  \quit
\endif
CREATE ROLE trackarr_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE trackarr_runtime LOGIN PASSWORD :'runtime_password' CONNECTION LIMIT 8;
CREATE DATABASE trackarr OWNER trackarr_owner;
REVOKE ALL ON DATABASE trackarr FROM PUBLIC;
GRANT CONNECT ON DATABASE trackarr TO trackarr_owner, trackarr_runtime;
\connect trackarr
ALTER SCHEMA public OWNER TO trackarr_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO trackarr_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE trackarr_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO trackarr_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE trackarr_owner IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO trackarr_runtime;
