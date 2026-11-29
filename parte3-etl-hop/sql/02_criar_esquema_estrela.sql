DROP SCHEMA IF EXISTS estrela CASCADE;
CREATE SCHEMA estrela;


CREATE TABLE estrela.dim_departamento (
    sk_departamento  SERIAL       PRIMARY KEY,
    sigla            VARCHAR(20)  NOT NULL UNIQUE,    
    nome             VARCHAR(200) NOT NULL
);

CREATE TABLE estrela.dim_disciplina (
    sk_disciplina            SERIAL       PRIMARY KEY,
    codigo                   VARCHAR(20)  NOT NULL UNIQUE,   
    nome                     VARCHAR(250) NOT NULL,
    cr_total                 SMALLINT,                       
    depto_responsavel_sigla  VARCHAR(20)
);

CREATE TABLE estrela.dim_professor (
    sk_professor           SERIAL       PRIMARY KEY,
    nome                   VARCHAR(200) NOT NULL UNIQUE,     
    tipo_jornada_trabalho  VARCHAR(40),                     
    formacao               VARCHAR(40),
    depto_lotacao          VARCHAR(200)                      
);

CREATE TABLE estrela.dim_semestre (
    sk_semestre  SERIAL   PRIMARY KEY,
    ano          SMALLINT NOT NULL,
    periodo      SMALLINT NOT NULL,
    CONSTRAINT uq_dim_semestre UNIQUE (ano, periodo)
);

CREATE TABLE estrela.fato_turma (
    sk_fato_turma     BIGSERIAL    PRIMARY KEY,
    sk_professor      INTEGER      NOT NULL REFERENCES estrela.dim_professor,
    sk_disciplina     INTEGER      NOT NULL REFERENCES estrela.dim_disciplina,
    sk_departamento   INTEGER      NOT NULL REFERENCES estrela.dim_departamento, 
    sk_semestre       INTEGER      NOT NULL REFERENCES estrela.dim_semestre,
    codigo_turma      VARCHAR(30)  NOT NULL,   
    campus_turma      VARCHAR(100),
    origem            VARCHAR(10)  NOT NULL CHECK (origem IN ('POSTGRES', 'MONGODB', 'CSV')),
    num_matriculados  INTEGER      NOT NULL CHECK (num_matriculados >= 0),
    media_notas       NUMERIC(4,2) CHECK (media_notas BETWEEN 0 AND 10),   
    num_aprovados     INTEGER      CHECK (num_aprovados  >= 0),          
    num_reprovados    INTEGER      CHECK (num_reprovados >= 0),            
    CONSTRAINT ck_aprov_reprov CHECK (COALESCE(num_aprovados, 0) + COALESCE(num_reprovados, 0) <= num_matriculados)
);

CREATE INDEX ix_fato_professor    ON estrela.fato_turma (sk_professor);
CREATE INDEX ix_fato_disciplina   ON estrela.fato_turma (sk_disciplina);
CREATE INDEX ix_fato_departamento ON estrela.fato_turma (sk_departamento);
CREATE INDEX ix_fato_semestre     ON estrela.fato_turma (sk_semestre);


GRANT USAGE ON SCHEMA estrela TO etl;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA estrela TO etl;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA estrela TO etl;
ALTER DEFAULT PRIVILEGES IN SCHEMA estrela
    GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO etl;
ALTER DEFAULT PRIVILEGES IN SCHEMA estrela
    GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO etl;
