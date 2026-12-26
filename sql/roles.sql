-- The role itself is created by `salespulse init-db` so the password never lives in a file.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA reporting TO salespulse_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA reporting TO salespulse_readonly;
ALTER ROLE salespulse_readonly SET default_transaction_read_only = on;
ALTER ROLE salespulse_readonly SET statement_timeout = '5s';
ALTER ROLE salespulse_readonly SET search_path = reporting;
