import os
import sys
from datetime import datetime

import psycopg2
from psycopg2 import errors
from dotenv import load_dotenv

load_dotenv()

SCHEMA = "universidade"
MANTER = object()  


def campo(nome, tipo="str", obrigatorio=False, auto=False, opcoes=None):
    """tipo: int | float | str | date | lista | enum"""
    return {"nome": nome, "tipo": tipo, "obrigatorio": obrigatorio,
            "auto": auto, "opcoes": opcoes}

TABELAS = {
    "usuario": {
        "pk": ["cpf"],
        "efeito_remocao": "professor.cpf e estudante.cpf deste usuário viram NULL (ON DELETE SET NULL).",
        "campos": [
            campo("cpf", "int", obrigatorio=True),
            campo("nome", obrigatorio=True),
            campo("data_nascimento", "date"),
            campo("email", "lista"),
            campo("telefone", "lista"),
            campo("login"),
            campo("senha"),
        ],
    },
    "professor": {
        "pk": ["mat_professor"],
        "efeito_remocao": ("As linhas de leciona deste professor serão apagadas (CASCADE); "
                           "departamento.chefe e plano.mat_professor viram NULL."),
        "campos": [
            campo("mat_professor", obrigatorio=True),
            campo("cpf", "int"),
            campo("departamento"),
            campo("formacao", "enum",
                  opcoes=["Graduação", "Especialização", "Mestrado", "Doutorado"]),
            campo("data_admissao", "date"),
            campo("tipo_jornada_trabalho", "enum", opcoes=["20h", "40h", "DE"]),
            campo("salario", "float"),
        ],
    },
    "turma": {
        "pk": ["id_turma"],
        "efeito_remocao": "As linhas de leciona e cursa desta turma serão apagadas (CASCADE).",
        "campos": [
            campo("id_turma", "int", auto=True),  
            campo("cod_disc", obrigatorio=True),
            campo("numero", "int"),
            campo("ano", "int"),
            campo("semestre", "int"),
        ],
    },
    "leciona": {
        "pk": ["id_turma", "mat_professor"],
        "efeito_remocao": None,
        "campos": [
            campo("id_turma", "int", obrigatorio=True),
            campo("mat_professor", obrigatorio=True),
        ],
    },
}

CONSULTA_TURMAS = f"""
    SELECT t.id_turma, t.cod_disc, d.nome AS disciplina, t.numero,
           t.ano, t.semestre, l.mat_professor, u.nome AS professor
    FROM {SCHEMA}.turma t
    JOIN {SCHEMA}.disciplina d ON d.cod_disc = t.cod_disc
    LEFT JOIN {SCHEMA}.leciona l ON l.id_turma = t.id_turma
    LEFT JOIN {SCHEMA}.professor p ON p.mat_professor = l.mat_professor
    LEFT JOIN {SCHEMA}.usuario u ON u.cpf = p.cpf
    ORDER BY t.ano, t.semestre, t.cod_disc, t.numero
"""

conn = None


def conectar():
    faltando = [v for v in ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
                if not os.getenv(v)]
    if faltando:
        sys.exit(f"Variáveis ausentes no .env: {', '.join(faltando)}")
    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=10,
    )


MENSAGENS_ERRO = [
    (errors.UniqueViolation, "Chave ou valor único duplicado"),
    (errors.ForeignKeyViolation, "Violação de integridade referencial (chave estrangeira)"),
    (errors.NotNullViolation, "Campo obrigatório (NOT NULL) sem valor"),
    (errors.CheckViolation, "Violação de restrição CHECK"),
    (errors.InvalidTextRepresentation, "Valor inválido para o tipo da coluna"),
    (errors.StringDataRightTruncation, "Texto maior que o tamanho permitido"),
    (errors.NumericValueOutOfRange, "Número fora da faixa permitida"),
]


def mostrar_erro(e):
    titulo = "Erro no banco de dados"
    for classe, msg in MENSAGENS_ERRO:
        if isinstance(e, classe):
            titulo = msg
            break
    detalhe = e.diag.message_detail or e.diag.message_primary or str(e)
    print(f"\n[ERRO] {titulo}\n       {detalhe}")


def executar(sql, params=()):
    try:
        with conn, conn.cursor() as cur:
            cur.execute(sql, params)
            if cur.description:
                return [d[0] for d in cur.description], cur.fetchall()
            return [], []
    except psycopg2.Error as e:
        mostrar_erro(e)
        return None


def sincronizar_sequence():
    executar(f"""
        SELECT setval('{SCHEMA}.seq_turma', m)
        FROM (SELECT MAX(id_turma) AS m FROM {SCHEMA}.turma) t
        WHERE m >= (SELECT last_value FROM {SCHEMA}.seq_turma)
    """)


def converter(c, texto):
    texto = texto.strip()
    if texto == "" or texto.lower() == "null":
        return None
    tipo = c["tipo"]
    if tipo == "int":
        return int(texto)
    if tipo == "float":
        return float(texto.replace(",", "."))
    if tipo == "date":
        return datetime.strptime(texto, "%Y-%m-%d").date()
    if tipo == "lista":
        return [x.strip() for x in texto.split(",") if x.strip()]
    if tipo == "enum":
        if texto.isdigit() and 1 <= int(texto) <= len(c["opcoes"]):
            return c["opcoes"][int(texto) - 1]
        for o in c["opcoes"]:
            if o.lower() == texto.lower():
                return o
        raise ValueError("escolha o número de uma das opções")
    return texto


def pedir(c, editando=False, atual=None):
    dicas = {"date": "AAAA-MM-DD", "lista": "separe por vírgula",
             "int": "número inteiro", "float": "número"}
    if c["tipo"] == "enum":
        dica = "  ".join(f"{i}={o}" for i, o in enumerate(c["opcoes"], 1))
    else:
        dica = dicas.get(c["tipo"], "texto")
    while True:
        rotulo = f"  {c['nome']} ({dica})"
        if editando:
            rotulo += f" [atual: {formatar(atual)} | Enter mantém | 'null' limpa]"
        elif not c["obrigatorio"]:
            rotulo += " [opcional]"
        texto = input(rotulo + ": ")
        if editando and texto.strip() == "":
            return MANTER
        try:
            valor = converter(c, texto)
        except ValueError as e:
            print(f"  ! valor inválido: {e}")
            continue
        if valor is None and c["obrigatorio"]:
            print("  ! campo obrigatório")
            continue
        return valor


def formatar(v):
    if v is None:
        return "NULL"
    if isinstance(v, list):
        return "{" + ", ".join(str(x) for x in v) + "}"
    return str(v)


def imprimir(colunas, linhas):
    if not linhas:
        print("(nenhum registro)")
        return
    textos = [[formatar(v)[:38] for v in linha] for linha in linhas]
    larguras = [max(len(c), *(len(t[i]) for t in textos)) for i, c in enumerate(colunas)]
    cabecalho = " | ".join(c.ljust(larguras[i]) for i, c in enumerate(colunas))
    print(cabecalho)
    print("-+-".join("-" * w for w in larguras))
    for t in textos:
        print(" | ".join(v.ljust(larguras[i]) for i, v in enumerate(t)))


def where_pk(nome):
    return " AND ".join(f"{k} = %s" for k in TABELAS[nome]["pk"])


def pedir_chave(nome):
    por_nome = {c["nome"]: c for c in TABELAS[nome]["campos"]}
    print("Informe a chave primária:")
    return [pedir(por_nome[k]) for k in TABELAS[nome]["pk"]]


def inserir(nome):
    campos = [c for c in TABELAS[nome]["campos"] if not c["auto"]]
    valores = [pedir(c) for c in campos]
    colunas = ", ".join(c["nome"] for c in campos)
    marcadores = ", ".join(["%s"] * len(campos))
    r = executar(f"INSERT INTO {SCHEMA}.{nome} ({colunas}) VALUES ({marcadores}) RETURNING *",
                 valores)
    if r:
        print("\n[OK] Registro inserido:")
        imprimir(*r)


def listar(nome):
    ordem = ", ".join(TABELAS[nome]["pk"])
    r = executar(f"SELECT * FROM {SCHEMA}.{nome} ORDER BY {ordem}")
    if r:
        imprimir(*r)
        print(f"\n{len(r[1])} registro(s)")


def buscar(nome):
    chave = pedir_chave(nome)
    r = executar(f"SELECT * FROM {SCHEMA}.{nome} WHERE {where_pk(nome)}", chave)
    if r:
        print()
        imprimir(*r)


def atualizar(nome):
    t = TABELAS[nome]
    chave = pedir_chave(nome)
    r = executar(f"SELECT * FROM {SCHEMA}.{nome} WHERE {where_pk(nome)}", chave)
    if not r:
        return
    if not r[1]:
        print("\nRegistro não encontrado.")
        return
    atual = dict(zip(r[0], r[1][0]))
    editaveis = [c for c in t["campos"] if c["nome"] not in t["pk"]] or t["campos"]
    print("\nNovos valores:")
    novos = {}
    for c in editaveis:
        v = pedir(c, editando=True, atual=atual[c["nome"]])
        if v is not MANTER:
            novos[c["nome"]] = v
    if not novos:
        print("\nNada foi alterado.")
        return
    sets = ", ".join(f"{k} = %s" for k in novos)
    r = executar(f"UPDATE {SCHEMA}.{nome} SET {sets} WHERE {where_pk(nome)} RETURNING *",
                 list(novos.values()) + chave)
    if r:
        print("\n[OK] Registro atualizado:")
        imprimir(*r)


def remover(nome):
    chave = pedir_chave(nome)
    r = executar(f"SELECT * FROM {SCHEMA}.{nome} WHERE {where_pk(nome)}", chave)
    if not r:
        return
    if not r[1]:
        print("\nRegistro não encontrado.")
        return
    print()
    imprimir(*r)
    efeito = TABELAS[nome]["efeito_remocao"]
    if efeito:
        print(f"\nAtenção: {efeito}")
    if input("\nConfirma a exclusão? (s/N): ").strip().lower() != "s":
        print("Cancelado.")
        return
    r = executar(f"DELETE FROM {SCHEMA}.{nome} WHERE {where_pk(nome)} RETURNING *", chave)
    if r:
        print("\n[OK] Registro removido:")
        imprimir(*r)


def menu_tabela(nome):
    acoes = {"1": inserir, "2": listar, "3": buscar, "4": atualizar, "5": remover}
    while True:
        print(f"\n {nome.upper()} ")
        print("1) Inserir   2) Listar   3) Buscar por chave   4) Atualizar   5) Remover   0) Voltar")
        op = input("> ").strip()
        if op == "0":
            return
        if op in acoes:
            print()
            acoes[op](nome)
        else:
            print("Opção inválida.")


def main():
    global conn
    try:
        conn = conectar()
    except psycopg2.Error as e:
        sys.exit(f"Não foi possível conectar ao banco: {e}")
    print(f"Conectado a {os.getenv('DB_HOST')} / {os.getenv('DB_NAME')}")
    sincronizar_sequence()

    tabelas = {"1": "usuario", "2": "professor", "3": "turma", "4": "leciona"}
    try:
        while True:
            print("\n UNIVERSIDADE - CRUD ")
            print("1) Usuário   2) Professor   3) Turma   4) Leciona")
            print("5) Consulta: turmas com disciplina e professor   0) Sair")
            op = input("> ").strip()
            if op == "0":
                break
            if op in tabelas:
                menu_tabela(tabelas[op])
            elif op == "5":
                r = executar(CONSULTA_TURMAS)
                if r:
                    print()
                    imprimir(*r)
            else:
                print("Opção inválida.")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        conn.close()
        print("Conexão encerrada.")


if __name__ == "__main__":
    main()
