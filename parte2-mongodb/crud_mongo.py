"""
CRUD no MongoDB 
"""
import json
import sys
from datetime import datetime

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

from conexao import get_db
from esquema import GRAU, NIVEL, STATUS, TURNO

db = None
MANTER = object()  


def campo(nome, tipo="str", obrigatorio=False, opcoes=None):
    """tipo: int | float | str | date | lista | enum"""
    return {"nome": nome, "tipo": tipo, "obrigatorio": obrigatorio, "opcoes": opcoes}


def converter(c, texto):
    texto = texto.strip()
    if texto == "" or texto.lower() == "null":
        return None
    t = c["tipo"]
    try:
        if t == "int":
            return int(texto)
        if t == "float":
            return float(texto.replace(",", "."))
        if t == "date":
            return datetime.strptime(texto, "%Y-%m-%d")      
        if t == "lista":
            return [x.strip() for x in texto.split(",") if x.strip()]
    except ValueError:
        raise ValueError({"int": "número inteiro inválido", "float": "número inválido",
                          "date": "data inválida (use AAAA-MM-DD)"}.get(t, "valor inválido"))
    if t == "enum":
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
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, list):
        return "{" + ", ".join(str(x) for x in v) + "}"
    return str(v)


def tabela(colunas, linhas):
    if not linhas:
        print("(nenhum registro)")
        return
    textos = [[formatar(l.get(c))[:38] for c in colunas] for l in linhas]
    larg = [max(len(c), *(len(t[i]) for t in textos)) for i, c in enumerate(colunas)]
    print(" | ".join(c.ljust(larg[i]) for i, c in enumerate(colunas)))
    print("-+-".join("-" * w for w in larg))
    for t in textos:
        print(" | ".join(v.ljust(larg[i]) for i, v in enumerate(t)))


def mostrar_doc(doc):
    print(json.dumps(doc, ensure_ascii=False, indent=2, default=formatar))


MOTIVOS = {
    "specified string length was not satisfied": "texto maior que o tamanho permitido",
    "comparison failed": "valor fora do limite permitido",
    "value was not found in enum": "valor fora da lista de valores permitidos",
    "type did not match": "tipo de dado inválido",
    "field was not allowed": "campo não previsto no esquema",
}


def _explicar(regras, caminho=""):
    #transforma o errInfo da validação ($jsonSchema) em frases que são legíveis
    linhas = []
    for r in regras:
        op = r.get("operatorName")
        if op == "required":
            linhas.append(f"campo obrigatório ausente: {', '.join(r.get('missingProperties', []))}")
        elif op == "additionalProperties":
            linhas.append(f"campo não previsto no esquema: {', '.join(r.get('additionalProperties', []))}")
        elif op == "properties":
            for p in r.get("propertiesNotSatisfied", []):
                linhas += _explicar(p.get("details", []), f"{caminho}{p.get('propertyName')}.")
        elif op == "items":
            for it in r.get("details", []):
                linhas += _explicar(it.get("details", []), f"{caminho}[{it.get('itemIndex')}].")
        else:
            motivo = MOTIVOS.get(r.get("reason"), r.get("reason", op))
            valor = r.get("consideredValue", r.get("consideredType", ""))
            linhas.append(f"{caminho.rstrip('.')}: {motivo} (valor recebido: {valor}; regra: {r.get('specifiedAs', '')})")
    return linhas


def mostrar_erro(e):
    if isinstance(e, DuplicateKeyError):
        chave = (e.details or {}).get("keyValue", {})
        print(f"\n[ERRO] Chave ou valor único duplicado: {chave}")
    elif isinstance(e, OperationFailure) and e.code == 121:   # falha de validação (insert ou update)
        print("\n[ERRO] O documento não passou na validação do esquema (NOT NULL / domínio):")
        regras = ((e.details or {}).get("errInfo", {}).get("details", {})
                  .get("schemaRulesNotSatisfied", []))
        for linha in _explicar(regras) or [str(e)]:
            print("       -", linha)
    else:
        print(f"\n[ERRO] {e}")


def seguro(funcao):
    def interno(*args):
        try:
            funcao(*args)
        except PyMongoError as e:
            mostrar_erro(e)
    return interno


def existe(colecao, _id):
    return db[colecao].count_documents({"_id": _id}, limit=1) > 0


def proximo_id(nome):
    return db.contadores.find_one_and_update(
        {"_id": nome}, {"$inc": {"seq": 1}}, upsert=True,
        return_document=ReturnDocument.AFTER)["seq"]


def contar_vinculos(filtro):
    r = list(db.estudante.aggregate([{"$unwind": "$vinculos"}, {"$match": filtro}, {"$count": "n"}]))
    return r[0]["n"] if r else 0


def verificar_estudante(doc):
    if doc.get("cpf") is not None and not existe("usuario", doc["cpf"]):
        return f"não existe usuário com cpf {doc['cpf']} (chave estrangeira)"
    return None


def remocao_usuario(cpf):
    n_prof = db.professor.count_documents({"cpf": cpf})
    n_est = db.estudante.count_documents({"cpf": cpf})
    desc = (f"professor.cpf e estudante.cpf deste usuário viram NULL "
            f"(professores: {n_prof}, estudantes: {n_est}) - ON DELETE SET NULL.")

    def acao():
        db.professor.update_many({"cpf": cpf}, {"$set": {"cpf": None}})
        db.estudante.update_many({"cpf": cpf}, {"$set": {"cpf": None}})
    return desc, acao


def remocao_estudante(mat):
    doc = db.estudante.find_one({"_id": mat}) or {}
    n_turmas = db.turma.count_documents({"matriculas.mat_estudante": mat})
    desc = (f"seus {len(doc.get('vinculos', []))} vínculo(s) e {len(doc.get('planos', []))} plano(s) "
            f"(embutidos) são apagados junto; as matrículas em {n_turmas} turma(s) serão removidas "
            f"(ON DELETE CASCADE).")

    def acao():
        db.turma.update_many({"matriculas.mat_estudante": mat},
                             {"$pull": {"matriculas": {"mat_estudante": mat}}})
    return desc, acao


def remocao_curso(id_curso):
    n = contar_vinculos({"vinculos.curso": id_curso})
    desc = f"{n} vínculo(s) que usam este curso ficam com curso NULL (ON DELETE SET NULL)."

    def acao():
        db.estudante.update_many(
            {"vinculos.curso": id_curso},
            {"$set": {"vinculos.$[v].curso": None}}, array_filters=[{"v.curso": id_curso}])
    return desc, acao


ENTIDADES = {
    "usuario": {
        "colecao": "usuario", "id": campo("cpf", "int", True), "auto_id": False,
        "campos": [campo("nome", "str", True), campo("data_nascimento", "date"),
                   campo("email", "lista"), campo("telefone", "lista"),
                   campo("login"), campo("senha")],
        "extras": {},
        "colunas": ["cpf", "nome", "data_nascimento", "email", "telefone", "login"],
        "verificar": None, "remocao": remocao_usuario,
    },
    "estudante": {
        "colecao": "estudante", "id": campo("mat_estudante", "str", True), "auto_id": False,
        "campos": [campo("cpf", "int"), campo("mc", "float"), campo("ano_ingresso", "int")],
        "extras": {"vinculos": [], "planos": []},
        "colunas": ["mat_estudante", "cpf", "mc", "ano_ingresso", "qtd_vinculos", "qtd_planos"],
        "verificar": verificar_estudante, "remocao": remocao_estudante,
    },
    "curso": {
        "colecao": "curso", "id": campo("id_curso", "int"), "auto_id": True, "contador": "curso",
        "campos": [campo("nome", "str", True), campo("grau", "enum", opcoes=GRAU),
                   campo("turno", "enum", True, TURNO), campo("campus"),
                   campo("nivel", "enum", opcoes=NIVEL)],
        "extras": {},
        "colunas": ["id_curso", "nome", "grau", "turno", "campus", "nivel"],
        "verificar": None, "remocao": remocao_curso,
    },
}


def para_linha(ent, doc):
    # documento do Mongo, linha de tabela (renomeia _id e resume arrays)
    linha = dict(doc)
    linha[ent["id"]["nome"]] = doc["_id"]
    linha["qtd_vinculos"] = len(doc.get("vinculos", []))
    linha["qtd_planos"] = len(doc.get("planos", []))
    return linha


def pedir_id(ent):
    print("Informe a chave:")
    return pedir(ent["id"] if not ent["auto_id"] else campo(ent["id"]["nome"], "int", True))


@seguro
def inserir(ent):
    doc = {}
    if ent["auto_id"]:
        id_ = None
    else:
        id_ = pedir(ent["id"])
    for c in ent["campos"]:
        doc[c["nome"]] = pedir(c)
    erro = ent["verificar"](doc) if ent["verificar"] else None
    if erro:
        print(f"\n[ERRO] Integridade referencial: {erro}")
        return
    if ent["auto_id"]:
        id_ = proximo_id(ent["contador"])
    novo = {"_id": id_, **doc, **{k: list(v) for k, v in ent["extras"].items()}}
    db[ent["colecao"]].insert_one(novo)
    print("\n[OK] Documento inserido:")
    mostrar_doc(novo)


@seguro
def listar(ent):
    docs = list(db[ent["colecao"]].find().sort("_id", 1))
    tabela(ent["colunas"], [para_linha(ent, d) for d in docs])
    print(f"\n{len(docs)} documento(s)")


@seguro
def buscar(ent):
    doc = db[ent["colecao"]].find_one({"_id": pedir_id(ent)})
    print()
    if doc:
        mostrar_doc(doc)
    else:
        print("Documento não encontrado.")


@seguro
def atualizar(ent):
    id_ = pedir_id(ent)
    atual = db[ent["colecao"]].find_one({"_id": id_})
    if not atual:
        print("\nDocumento não encontrado.")
        return
    print("\nNovos valores:")
    novos = {}
    for c in ent["campos"]:
        v = pedir(c, True, atual.get(c["nome"]))
        if v is not MANTER:
            novos[c["nome"]] = v
    if not novos:
        print("\nNada foi alterado.")
        return
    erro = ent["verificar"]({**atual, **novos}) if ent["verificar"] else None
    if erro:
        print(f"\n[ERRO] Integridade referencial: {erro}")
        return
    depois = db[ent["colecao"]].find_one_and_update(
        {"_id": id_}, {"$set": novos}, return_document=ReturnDocument.AFTER)
    print("\n[OK] Documento atualizado:")
    mostrar_doc(depois)


@seguro
def remover(ent):
    id_ = pedir_id(ent)
    doc = db[ent["colecao"]].find_one({"_id": id_})
    if not doc:
        print("\nDocumento não encontrado.")
        return
    print()
    mostrar_doc(doc)
    desc, acao = ent["remocao"](id_)
    print(f"\nAtenção: {desc}")
    if input("\nConfirma a exclusão? (s/N): ").strip().lower() != "s":
        print("Cancelado.")
        return
    acao()                                       
    db[ent["colecao"]].delete_one({"_id": id_})  
    print("\n[OK] Documento removido.")


CAMPOS_VINCULO = [campo("curso", "int"), campo("data_entrada", "date"),
                  campo("status", "enum", opcoes=STATUS), campo("data_saida", "date")]


def verificar_vinculo(v):
    if v.get("curso") is not None and not existe("curso", v["curso"]):
        return f"não existe curso com id {v['curso']} (chave estrangeira)"
    return None


@seguro
def vinculo_inserir():
    mat = pedir(campo("mat_estudante", "str", True))
    if not existe("estudante", mat):
        print(f"\n[ERRO] Integridade referencial: não existe estudante {mat} (chave estrangeira)")
        return
    novo = {c["nome"]: pedir(c) for c in CAMPOS_VINCULO}
    erro = verificar_vinculo(novo)
    if erro:
        print(f"\n[ERRO] Integridade referencial: {erro}")
        return
    novo = {"id_vinculo": proximo_id("vinculo"), **novo}
    db.estudante.update_one({"_id": mat}, {"$push": {"vinculos": novo}})
    print(f"\n[OK] Vínculo inserido no estudante {mat}:")
    mostrar_doc(novo)


@seguro
def vinculo_listar():
    linhas = []
    for e in db.estudante.find().sort("_id", 1):
        for v in e.get("vinculos", []):
            linhas.append({"id_vinculo": v["id_vinculo"], "mat_estudante": e["_id"], **v})
    linhas.sort(key=lambda l: l["id_vinculo"])
    tabela(["id_vinculo", "mat_estudante", "curso", "data_entrada", "status", "data_saida"], linhas)
    print(f"\n{len(linhas)} vínculo(s)")


def _achar_vinculo(id_vinculo):
    e = db.estudante.find_one({"vinculos.id_vinculo": id_vinculo})
    if not e:
        return None, None
    return e, next(v for v in e["vinculos"] if v["id_vinculo"] == id_vinculo)


@seguro
def vinculo_buscar():
    print("Informe a chave:")
    e, v = _achar_vinculo(pedir(campo("id_vinculo", "int", True)))
    print()
    if e:
        mostrar_doc({"mat_estudante": e["_id"], "vinculo": v})
    else:
        print("Vínculo não encontrado.")


@seguro
def vinculo_atualizar():
    print("Informe a chave:")
    id_ = pedir(campo("id_vinculo", "int", True))
    e, atual = _achar_vinculo(id_)
    if not e:
        print("\nVínculo não encontrado.")
        return
    print("\nNovos valores:")
    novos = {}
    for c in CAMPOS_VINCULO:
        v = pedir(c, True, atual.get(c["nome"]))
        if v is not MANTER:
            novos[c["nome"]] = v
    if not novos:
        print("\nNada foi alterado.")
        return
    erro = verificar_vinculo({**atual, **novos})
    if erro:
        print(f"\n[ERRO] Integridade referencial: {erro}")
        return
    db.estudante.update_one({"vinculos.id_vinculo": id_},
                            {"$set": {f"vinculos.$.{k}": v for k, v in novos.items()}})
    print("\n[OK] Vínculo atualizado:")
    mostrar_doc(_achar_vinculo(id_)[1])


@seguro
def vinculo_remover():
    print("Informe a chave:")
    id_ = pedir(campo("id_vinculo", "int", True))
    e, v = _achar_vinculo(id_)
    if not e:
        print("\nVínculo não encontrado.")
        return
    print()
    mostrar_doc({"mat_estudante": e["_id"], "vinculo": v})
    if input("\nConfirma a exclusão? (s/N): ").strip().lower() != "s":
        print("Cancelado.")
        return
    db.estudante.update_one({"_id": e["_id"]}, {"$pull": {"vinculos": {"id_vinculo": id_}}})
    print("\n[OK] Vínculo removido.")


def menu(titulo, acoes):
    while True:
        print(f"\n===== {titulo} =====")
        print("1) Inserir   2) Listar   3) Buscar por chave   4) Atualizar   5) Remover   0) Voltar")
        op = input("> ").strip()
        if op == "0":
            return
        if op in acoes:
            print()
            acoes[op]()
        else:
            print("Opção inválida.")


def acoes_entidade(nome):
    ent = ENTIDADES[nome]
    return {"1": lambda: inserir(ent), "2": lambda: listar(ent), "3": lambda: buscar(ent),
            "4": lambda: atualizar(ent), "5": lambda: remover(ent)}


def main():
    global db
    db = get_db()
    print(f"Conectado ao MongoDB / {db.name}")
    menus = {
        "1": ("USUARIO", acoes_entidade("usuario")),
        "2": ("ESTUDANTE", acoes_entidade("estudante")),
        "3": ("VINCULO", {"1": vinculo_inserir, "2": vinculo_listar, "3": vinculo_buscar,
                          "4": vinculo_atualizar, "5": vinculo_remover}),
        "4": ("CURSO", acoes_entidade("curso")),
    }
    try:
        while True:
            print("\n######## UNIVERSIDADE - CRUD MONGODB ########")
            print("1) Usuário   2) Estudante   3) Vínculo   4) Curso   0) Sair")
            op = input("> ").strip()
            if op == "0":
                break
            if op in menus:
                menu(*menus[op])
            else:
                print("Opção inválida.")
    except (KeyboardInterrupt, EOFError):
        print()
    print("Encerrado.")


if __name__ == "__main__":
    main()
