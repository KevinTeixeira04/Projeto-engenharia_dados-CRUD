"""
Copia os dados do PostgreSQL para o MongoDB, seguindo o mapeamento.
"""
import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from psycopg2.extras import RealDictCursor

from conexao import get_db, get_pg

S = "universidade"


def dt(v):
    return datetime(v.year, v.month, v.day) if v is not None else None


def num(v):
    if v is None:
        return None
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def ler(cur, tabela, ordem):
    cur.execute(f"SELECT * FROM {S}.{tabela} ORDER BY {ordem}")
    return cur.fetchall()


def agrupar(linhas, chave):
    grupos = defaultdict(list)
    for l in linhas:
        grupos[l[chave]].append(l)
    return grupos


def main():
    db = get_db()
    if db["usuario"].count_documents({}) or db["turma"].count_documents({}):
        sys.exit("As coleções já têm dados. Rode 01_criar_colecoes.py para recriá-las vazias.")
    pg = get_pg()
    cur = pg.cursor(cursor_factory=RealDictCursor)
    resumo = []   

    # 1 tabela -> 1 coleção
    usuarios = ler(cur, "usuario", "cpf")
    db.usuario.insert_many([{
        "_id": num(u["cpf"]), "nome": u["nome"], "data_nascimento": dt(u["data_nascimento"]),
        "email": u["email"], "telefone": u["telefone"], "login": u["login"], "senha": u["senha"],
    } for u in usuarios])
    resumo.append(("usuario", len(usuarios), db.usuario.count_documents({})))

    professores = ler(cur, "professor", "mat_professor")
    db.professor.insert_many([{
        "_id": p["mat_professor"], "cpf": num(p["cpf"]), "departamento": p["departamento"],
        "formacao": p["formacao"], "data_admissao": dt(p["data_admissao"]),
        "tipo_jornada_trabalho": p["tipo_jornada_trabalho"], "salario": num(p["salario"]),
    } for p in professores])
    resumo.append(("professor", len(professores), db.professor.count_documents({})))

    deptos = ler(cur, "departamento", "cod_depto")
    db.departamento.insert_many([{
        "_id": d["cod_depto"], "nome": d["nome"], "chefe": d["chefe"],
        "orcamento": num(d["orcamento"]), "comissal": num(d["comissal"]),
    } for d in deptos])
    resumo.append(("departamento", len(deptos), db.departamento.count_documents({})))

    discs = ler(cur, "disciplina", "cod_disc")
    db.disciplina.insert_many([{
        "_id": d["cod_disc"], "nome": d["nome"], "pre_req": d["pre_req"],
        "creditos": d["creditos"], "depto_responsavel": d["depto_responsavel"],
    } for d in discs])
    resumo.append(("disciplina", len(discs), db.disciplina.count_documents({})))

    sems = ler(cur, "semestre", "ano, semestre")
    db.semestre.insert_many([{
        "ano": s["ano"], "semestre": s["semestre"],
        "data_inicio": dt(s["data_inicio"]), "data_fom": dt(s["data_fom"]),
    } for s in sems])
    resumo.append(("semestre", len(sems), db.semestre.count_documents({})))

    cursos = ler(cur, "curso", "idcurso")
    db.curso.insert_many([{
        "_id": c["idcurso"], "nome": c["nome"], "grau": c["grau"], "turno": c["turno"],
        "campus": c["campus"], "nivel": c["nivel"],
    } for c in cursos])
    resumo.append(("curso", len(cursos), db.curso.count_documents({})))

    for tabela, ordem, col, campos in [
        ("projeto", "id_projeto", "projeto", ("id_projeto", "descricao")),
        ("sala", "id_sala", "sala", ("id_sala", "descricao")),
        ("horario", "id_horario", "horario", ("id_horario", "dia", "slot")),
    ]:
        linhas = ler(cur, tabela, ordem)
        docs = [{("_id" if i == 0 else c): l[c] for i, c in enumerate(campos)} for l in linhas]
        if docs:
            db[col].insert_many(docs)
        resumo.append((tabela, len(linhas), db[col].count_documents({})))

    estudantes = ler(cur, "estudante", "mat_estudante")
    vinculos = ler(cur, "vinculo", "idvinculo")
    planos = ler(cur, "plano", "mat_estudante, ano")
    por_estudante_v = agrupar([v for v in vinculos if v["mat_estudante"]], "mat_estudante")
    por_estudante_p = agrupar([p for p in planos if p["mat_estudante"]], "mat_estudante")
    orfaos_v = sum(1 for v in vinculos if not v["mat_estudante"])
    orfaos_p = sum(1 for p in planos if not p["mat_estudante"])
    db.estudante.insert_many([{
        "_id": e["mat_estudante"], "cpf": num(e["cpf"]), "mc": num(e["mc"]),
        "ano_ingresso": e["ano_ingresso"],
        "vinculos": [{
            "id_vinculo": v["idvinculo"], "curso": v["curso"], "data_entrada": dt(v["data_entrada"]),
            "status": v["status"], "data_saida": dt(v["data_saida"]),
        } for v in por_estudante_v[e["mat_estudante"]]],
        "planos": [{
            "ano": p["ano"], "id_projeto": p["id_projeto"], "mat_professor": p["mat_professor"],
        } for p in por_estudante_p[e["mat_estudante"]]],
    } for e in estudantes])
    resumo.append(("estudante", len(estudantes), db.estudante.count_documents({})))
    n_v = sum(len(x.get("vinculos", [])) for x in db.estudante.find({}, {"vinculos": 1}))
    n_p = sum(len(x.get("planos", [])) for x in db.estudante.find({}, {"planos": 1}))
    resumo.append(("vinculo (embutido)", len(vinculos), n_v))
    resumo.append(("plano (embutido)", len(planos), n_p))

    turmas = ler(cur, "turma", "id_turma")
    leciona = agrupar(ler(cur, "leciona", "id_turma, mat_professor"), "id_turma")
    aloc_linhas = ler(cur, "alocacao", "id_turma, id_horario")
    aloc = agrupar(aloc_linhas, "id_turma")
    cursa_linhas = ler(cur, "cursa", "id_turma, mat_estudante")
    cursa = agrupar(cursa_linhas, "id_turma")
    db.turma.insert_many([{
        "_id": t["id_turma"], "cod_disc": t["cod_disc"], "numero": t["numero"],
        "ano": t["ano"], "semestre": t["semestre"],
        "professores": [l["mat_professor"] for l in leciona[t["id_turma"]]],
        "alocacoes": [{"id_horario": a["id_horario"], "id_sala": a["id_sala"]} for a in aloc[t["id_turma"]]],
        "matriculas": [{"mat_estudante": c["mat_estudante"], "nota": num(c["nota"])} for c in cursa[t["id_turma"]]],
    } for t in turmas])
    resumo.append(("turma", len(turmas), db.turma.count_documents({})))
    todas = list(db.turma.find({}, {"professores": 1, "alocacoes": 1, "matriculas": 1}))
    n_leciona = len(ler(cur, "leciona", "id_turma"))
    resumo.append(("leciona (embutida)", n_leciona, sum(len(t["professores"]) for t in todas)))
    resumo.append(("alocacao (embutida)", len(aloc_linhas), sum(len(t["alocacoes"]) for t in todas)))
    resumo.append(("cursa (embutida)", len(cursa_linhas), sum(len(t["matriculas"]) for t in todas)))

    for nome, valor in [("curso", max([c["idcurso"] for c in cursos], default=0)),
                        ("vinculo", max([v["idvinculo"] for v in vinculos], default=0)),
                        ("turma", max([t["id_turma"] for t in turmas], default=0))]:
        db.contadores.replace_one({"_id": nome}, {"_id": nome, "seq": valor}, upsert=True)

    cur.close()
    pg.close()

    print(f"{'origem (PostgreSQL)':<24}{'linhas PG':>10}{'docs/itens Mongo':>18}")
    ok = True
    for nome, a, b in resumo:
        marca = "" if a == b else "   <-- DIFERENTE"
        ok = ok and a == b
        print(f"{nome:<24}{a:>10}{b:>18}{marca}")
    if orfaos_v or orfaos_p:
        print(f"\nAviso: {orfaos_v} vínculo(s) e {orfaos_p} plano(s) sem estudante não puderam ser embutidos.")
    print("\nMigração conferida: tudo bate." if ok else "\nATENÇÃO: há diferenças acima.")


if __name__ == "__main__":
    main()
