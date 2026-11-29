CREATE USER etl WITH PASSWORD 'professor'; --serve pro usuário do dw

CREATE DATABASE dw_universidade;

REVOKE ALL ON DATABASE dw_universidade FROM PUBLIC;
GRANT CONNECT ON DATABASE dw_universidade TO etl;


