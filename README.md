# Trabalho Prático de Engenharia de Dados

Universidade Federal de Sergipe — Departamento de Computação (DCOMP)
Disciplina: COMP0502 Engenharia de Dados — Prof. André Britto de Carvalho

**Integrantes:** Edu Gabriel Andrade Santos, Kevin Teixeira de Araújo Carvalho, Pedro Henrique Macedo Antunes

O trabalho usa o esquema `universidade` (script em `sql/universidade-dump-engdados.sql`) em três partes:

| Parte | O que é | Pasta |
|---|---|---|
| 1 | CRUD em Python sobre o PostgreSQL | `parte1-CRUD_Relacional` |
| 2 | Mapeamento para o MongoDB e CRUD em Python | `parte2-mongodb` |
| 3 | ETL no Apache Hop que carrega um esquema estrela no PostgreSQL | `parte3-etl-hop` |

## Estrutura do repositório

```
sql/universidade-dump-engdados.sql   script original do esquema universidade
parte1-CRUD_Relacional/              crud_universidade.py, .env, requirements.txt
parte2-mongodb/                      01_criar_colecoes.py, 02_migrar_postgres.py,
                                     crud_mongo.py, esquema.py, conexao.py, .env
parte3-etl-hop/
  hop/                               projeto do Hop (pipelines, workflow, conexões)
  dados-csv/                         CSVs da UFS (unidades, componentes, docentes, turmas 2020-2026)
  sql/                               01 e 02 criam o banco estrela, 03 confere o resultado
  validacao/etl_referencia.py        cálculo de referência em pandas
```

## Ambiente na AWS

Os bancos rodam no AWS Academy Learner Lab:

| Serviço | Uso |
|---|---|
| RDS PostgreSQL (`universidade-db.cmagbwgovoye.us-east-1.rds.amazonaws.com`, porta 5432) | banco `universidade` (Parte 1) e banco `dw_universidade`, schema `estrela` (Parte 3) |
| EC2 com MongoDB (`34.231.138.142`, porta 27017) | banco `universidade` (Parte 2) |

**Antes de qualquer teste, dê Start Lab no AWS Academy e espere o RDS e a EC2 ficarem em Running.** Ao encerrar o Lab, os dois são parados. Não termine nem apague as instâncias. Se o Lab acabou de iniciar, a primeira conexão pode dar timeout; tente de novo depois de um ou dois minutos.

As credenciais ficam nos `.env` das Partes 1 e 2 e no `parte3-etl-hop/hop/project-config.json` da Parte 3. Se uma senha for trocada, atualize esses três lugares.

## Requisitos

- Git
- Python 3.13
- Parte 3: Java 21 (Microsoft OpenJDK 21) e Apache Hop 2.20.0 com o plugin do MongoDB

No Windows:

```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.13 -e
winget install --id Microsoft.OpenJDK.21 -e
```

Feche e abra o PowerShell depois de instalar. Para clonar:

```powershell
git clone https://github.com/KevinTeixeira04/Projeto-engenharia_dados-CRUD
cd Projeto-engenharia_dados-CRUD
```

Se o PowerShell bloquear o `Activate.ps1`, rode `Set-ExecutionPolicy -Scope Process Bypass` na mesma janela.

## Parte 1 — CRUD relacional

```powershell
cd parte1-CRUD_Relacional
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python crud_universidade.py
```

Menu: 1 Usuário, 2 Professor, 3 Turma, 4 Leciona, 5 Consulta (turmas com disciplina e professor). Cada tabela tem inserir, listar, buscar por chave, atualizar e remover. Ao remover, o programa avisa os efeitos em cascata.

## Parte 2 — MongoDB

```powershell
cd parte2-mongodb
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python crud_mongo.py
```

Menu: 1 Usuário, 2 Estudante, 3 Vínculo, 4 Curso, cada um com inserir, listar, buscar, atualizar e remover. O vínculo fica embutido em `estudante.vinculos`.

O mapeamento tem 12 coleções (as 16 tabelas do esquema, com `vinculo` e `plano` embutidos em `estudante`, `leciona`, `alocacao` e `cursa` embutidos em `turma`, mais a coleção `contadores`). Os esquemas estão em `esquema.py`.

**O Mongo da AWS já está populado. Não rode `01_criar_colecoes.py` nem `02_migrar_postgres.py` nele**: o primeiro apaga e recria as coleções, e o segundo se recusa a rodar se já houver dados. Eles servem para montar um Mongo novo:

```powershell
python 01_criar_colecoes.py     # cria as coleções com validadores e índices (confirma com "s")
python 02_migrar_postgres.py    # copia os dados do PostgreSQL e confere as contagens
```

## Parte 3 — ETL no Apache Hop

O workflow `carga_estrela` esvazia as cinco tabelas do schema `estrela` (banco `dw_universidade`) e carrega, nesta ordem: `dim_departamento`, `dim_semestre`, `dim_disciplina`, `dim_professor` e `fato_turma`. As fontes são o PostgreSQL, o MongoDB e os CSVs da UFS.

1. Abra o Hop (`hop-gui.bat`) e instale o plugin do MongoDB em **Tools > Marketplace**. Reinicie o Hop.
2. Registre o projeto: ícone de projetos > **Add project**, com **Home folder** em `parte3-etl-hop/hop` dentro do repositório clonado.
3. Teste as conexões em **Metadata**: `REL` e `DW` (Relational Database Connection) e `MONGO` (MongoDB Connection). As três devem conectar.
4. Abra `workflow/carga_estrela.hwf` e clique em **Run**.

Os endereços, usuários e senhas vêm das variáveis do `project-config.json` (`REL_*`, `MONGO_*`, `DW_*`). A pasta dos CSVs é `${PROJECT_HOME}/../dados-csv`, então o repositório funciona em qualquer pasta, desde que `dados-csv` fique ao lado da pasta `hop`.

### Resultado esperado

| Tabela | Linhas |
|---|---|
| dim_departamento | 234 |
| dim_disciplina | 13.002 |
| dim_professor | 3.243 |
| dim_semestre | 29 |
| fato_turma | 92.529 |

Na `fato_turma`, a coluna `origem` deve ter 92.507 linhas `CSV` e 22 `POSTGRES`. Não aparece `MONGODB` porque o Mongo tem os mesmos dados do relacional, que têm prioridade na carga. Linhas só presentes no Mongo entrariam como `MONGODB`.

Para conferir, rode `parte3-etl-hop/sql/03_conferencia.sql` no banco `dw_universidade` (pgAdmin ou `psql`) com o usuário `etl`. A consulta compara as contagens com o esperado e as duas checagens de consistência (média fora de 0 a 10; aprovados + reprovados maior que matriculados) devem dar 0.

### Criar o banco estrela do zero

Só é necessário se o banco `dw_universidade` não existir. Com o `psql` e o usuário administrador do RDS:

```powershell
psql -h <host-do-rds> -U professor -d postgres -f parte3-etl-hop/sql/01_criar_banco_e_usuario.sql
psql -h <host-do-rds> -U professor -d dw_universidade -f parte3-etl-hop/sql/02_criar_esquema_estrela.sql
```

O primeiro cria o banco `dw_universidade` e o usuário `etl`. Precisa ser pelo `psql`, porque o pgAdmin não executa `CREATE DATABASE` dentro de um script com vários comandos. O segundo cria o schema `estrela`, as cinco tabelas e as permissões do `etl`.

## Montar tudo do zero (outro RDS ou outra EC2)

1. Criar o RDS PostgreSQL e rodar `sql/universidade-dump-engdados.sql` no banco `universidade`.
2. Criar a EC2 com MongoDB, com autenticação ligada, e liberar a porta 27017 no grupo de segurança.
3. Ajustar o `.env` das Partes 1 e 2 e o `project-config.json` da Parte 3 com os novos endereços e senhas.
4. Rodar `01_criar_colecoes.py` e `02_migrar_postgres.py` (Parte 2).
5. Criar o banco estrela (seção acima) e rodar o workflow da Parte 3.

