"""
Arquivo para conferir os resultados obtidos
"""
import argparse
import glob
import os
import sys

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

JORNADA = {"20h": "20 HORAS SEMANAIS", "40h": "40 HORAS SEMANAIS", "DE": "DEDICAÇÃO EXCLUSIVA"}
SITUACOES_FORA = ("EXCLUIDA", "CANCELADA")        
ESPERADO = {"dim_departamento": 234, "dim_disciplina": 13002, "dim_professor": 3243,
            "dim_semestre": 29, "fato_turma": 92529}


def conectar(prefixo, nome_padrao):
    return psycopg2.connect(
        host=os.getenv(prefixo + "_HOST", "localhost"), port=os.getenv(prefixo + "_PORT", "5432"),
        dbname=os.getenv(prefixo + "_NAME", nome_padrao), user=os.getenv(prefixo + "_USER", "postgres"),
        password=os.getenv(prefixo + "_PASSWORD", ""), connect_timeout=10)


def ler_csv(pasta, padrao):
    arquivos = sorted(glob.glob(os.path.join(pasta, padrao)))
    if not arquivos:
        sys.exit(f"Nenhum arquivo '{padrao}' em {pasta}")
    return pd.concat([pd.read_csv(a, dtype=str) for a in arquivos], ignore_index=True)


def nulo(v):
    return None if pd.isna(v) else v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="pasta com os 10 arquivos .csv")
    pasta = ap.parse_args().csv

    uni = ler_csv(pasta, "*unidades-academicas*.csv")
    com = ler_csv(pasta, "*componentes-curriculares*.csv")
    doc = ler_csv(pasta, "*docentes*.csv")
    tur = ler_csv(pasta, "*turmas-de-*.csv")

    uni["sigla"] = uni["sigla"].str.strip()
    com = com[com["nivel"] == "G"]                                   
    tur = tur.merge(com[["codigo", "departamento"]], left_on="codigo_componente", right_on="codigo")
    tur = tur[~tur["situacao_turma"].isin(SITUACOES_FORA)]

    rel = conectar("REL", "universidade")
    cur_rel = rel.cursor()
    cur_rel.execute("SELECT cod_depto, upper(nome) FROM universidade.departamento")
    rel_deptos = cur_rel.fetchall()
    cur_rel.execute("SELECT cod_disc, upper(nome), creditos, depto_responsavel FROM universidade.disciplina")
    rel_discs = cur_rel.fetchall()
    cur_rel.execute("SELECT ano, semestre FROM universidade.semestre")
    rel_sems = cur_rel.fetchall()
    cur_rel.execute("""SELECT upper(u.nome), p.tipo_jornada_trabalho::text, upper(p.formacao::text), p.departamento
                         FROM universidade.professor p JOIN universidade.usuario u ON u.cpf = p.cpf""")
    rel_profs = cur_rel.fetchall()
    cur_rel.execute("""
        SELECT t.cod_disc, 'TURMA ' || lpad(t.numero::text, 2, '0'), t.ano, t.semestre, upper(u.nome),
               COUNT(c.mat_estudante),
               ROUND(AVG(c.nota)::numeric, 2),
               CASE WHEN COUNT(c.nota) > 0 THEN COUNT(*) FILTER (WHERE c.nota >= 5) END,
               CASE WHEN COUNT(c.nota) > 0 THEN COUNT(*) FILTER (WHERE c.nota <  5) END
          FROM universidade.turma t
          JOIN universidade.leciona l   ON l.id_turma = t.id_turma
          JOIN universidade.professor p ON p.mat_professor = l.mat_professor
          JOIN universidade.usuario u   ON u.cpf = p.cpf
          LEFT JOIN universidade.cursa c ON c.id_turma = t.id_turma
         GROUP BY t.cod_disc, t.numero, t.ano, t.semestre, u.nome""")
    rel_fato = cur_rel.fetchall()
    rel.close()

    deptos = {}                                                      
    for s, n in zip(uni["sigla"], uni["nome"].str.strip()):
        deptos.setdefault(s, n)
    for s, n in rel_deptos:
        deptos.setdefault(s, n)
    for s in sorted(set(com["departamento"]) - set(deptos)):
        deptos[s] = "NÃO INFORMADO"                                 

    discs = {}                                                      
    for c, n, cr, d in zip(com["codigo"], com["nome"].str.strip(), com["cr_total"], com["departamento"]):
        discs.setdefault(c, (n, int(cr), d))
    for c, n, cr, d in rel_discs:
        discs.setdefault(c, (n, cr, d))

    profs = {}                                                      
    for n, j, f, l in zip(doc["nome"].str.strip().str.upper(), doc["tipo_jornada_trabalho"],
                          doc["formacao"], doc["lotacao"]):
        profs.setdefault(n, (nulo(j), nulo(f), nulo(l)))
    for n, j, f, d in rel_profs:
        profs.setdefault(n, (JORNADA.get(j, j), f, deptos.get(d)))
    docentes_turma = tur["docentes"].dropna().str.upper().str.split(r",\s*")
    for lista in docentes_turma:
        for n in lista:
            profs.setdefault(n.strip(), (None, None, None))         

    sems = {(int(a), int(p)) for a, p in zip(tur["ano"], tur["periodo"])} | {(a, s) for a, s in rel_sems}

    dw = conectar("DW", "dw_universidade")
    cur = dw.cursor()
    cur.execute("TRUNCATE estrela.fato_turma, estrela.dim_professor, estrela.dim_disciplina, "
                "estrela.dim_semestre, estrela.dim_departamento")

    def inserir(sql, linhas, chave):
        res = execute_values(cur, sql + " RETURNING " + chave, linhas, fetch=True)
        return [r for r in res]

    sk_dep = {s: k for k, s in inserir(
        "INSERT INTO estrela.dim_departamento (sigla, nome) VALUES %s",
        sorted(deptos.items()), "sk_departamento, sigla")}
    sk_disc = {c: k for k, c in inserir(
        "INSERT INTO estrela.dim_disciplina (codigo, nome, cr_total, depto_responsavel_sigla) VALUES %s",
        [(c, v[0], v[1], v[2]) for c, v in discs.items()], "sk_disciplina, codigo")}
    sk_prof = {n: k for k, n in inserir(
        "INSERT INTO estrela.dim_professor (nome, tipo_jornada_trabalho, formacao, depto_lotacao) VALUES %s",
        [(n, *v) for n, v in profs.items()], "sk_professor, nome")}
    sk_sem = {(a, p): k for k, a, p in inserir(
        "INSERT INTO estrela.dim_semestre (ano, periodo) VALUES %s", sorted(sems), "sk_semestre, ano, periodo")}

    fato, rejeitadas = [], 0

    def linha(cod_disc, turma, ano, per, prof, campus, origem, mat, media, apr, rep):
        nonlocal rejeitadas
        depto = discs[cod_disc][2]
        if not (depto in sk_dep and cod_disc in sk_disc and prof in sk_prof and (ano, per) in sk_sem):
            rejeitadas += 1
            return
        fato.append((sk_prof[prof], sk_disc[cod_disc], sk_dep[depto], sk_sem[(ano, per)],
                     turma, campus, origem, mat, media, apr, rep))

    for r in tur.itertuples():
        if pd.isna(r.docentes):
            continue
        for n in r.docentes.upper().split(","):
            linha(r.codigo_componente, r.codigo_turma, int(r.ano), int(r.periodo), n.strip(),
                  nulo(r.campus_turma), "CSV", int(r.matriculados), None, None, None)
    for cod, turma, ano, per, prof, mat, media, apr, rep in rel_fato:
        linha(cod, turma, ano, per, prof, None, "POSTGRES", mat, media, apr, rep)

    execute_values(cur, """INSERT INTO estrela.fato_turma (sk_professor, sk_disciplina, sk_departamento,
        sk_semestre, codigo_turma, campus_turma, origem, num_matriculados, media_notas, num_aprovados,
        num_reprovados) VALUES %s""", fato, page_size=5000)
    dw.commit()

    print(f"{'tabela':<18}{'linhas':>8}{'esperado':>10}")
    for t, esp in ESPERADO.items():
        cur.execute(f"SELECT count(*) FROM estrela.{t}")
        n = cur.fetchone()[0]
        print(f"{t:<18}{n:>8}{esp:>10}  {'ok' if n == esp else 'DIFERENTE'}")
    print("linhas da fato rejeitadas (sem chave nas dimensões):", rejeitadas)
    dw.close()


if __name__ == "__main__":
    main()
