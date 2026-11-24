"""
Mapeamento relacional
MongoDB: validadores ($jsonSchema) e índices de cada coleção.
"""

INT = ["int", "long"]
NUM = ["int", "long", "double"]

STATUS = ["Ativo", "Cancelada", "Formando", "Graduado"]
GRAU = ["Bacharelado", "Licenciatura Plena"]
NIVEL = ["Graduação", "Mestrado", "Doutorado", "Lato"]
TURNO = ["Matutino", "Vespertino", "Noturno", "Turno Indefinido"]
FORMACAO = ["Graduação", "Especialização", "Mestrado", "Doutorado"]
JORNADA = ["20h", "40h", "DE"]


def txt(maxlen=None, nulo=True):
    p = {"bsonType": ["string", "null"] if nulo else "string"}
    if maxlen:
        p["maxLength"] = maxlen
    return p


def inteiro(nulo=True, minimo=None, maximo=None):
    p = {"bsonType": INT + (["null"] if nulo else [])}
    if minimo is not None:
        p["minimum"] = minimo
    if maximo is not None:
        p["maximum"] = maximo
    return p


def numero(nulo=True, minimo=None, maximo=None, exclusivo=False):
    p = {"bsonType": NUM + (["null"] if nulo else [])}
    if minimo is not None:
        p["minimum"] = minimo
        if exclusivo:
            p["exclusiveMinimum"] = True
    if maximo is not None:
        p["maximum"] = maximo
    return p


def data(nulo=True):
    return {"bsonType": ["date", "null"] if nulo else "date"}


def enum(valores, nulo=True):
    return {"bsonType": ["string", "null"] if nulo else "string",
            "enum": valores + ([None] if nulo else [])}


def lista_txt():
    return {"bsonType": ["array", "null"], "items": {"bsonType": "string"}}


def objeto(props, obrigatorios=()):
    esquema = {"bsonType": "object", "properties": props, "additionalProperties": False}
    if obrigatorios:                      
        esquema["required"] = list(obrigatorios)
    return esquema


def colecao(props, obrigatorios=()):
    return objeto(props, obrigatorios)


COLECOES = {
    "usuario": {
        "validator": colecao({
            "_id": inteiro(nulo=False),
            "nome": txt(100, nulo=False),
            "data_nascimento": data(),
            "email": lista_txt(),
            "telefone": lista_txt(),
            "login": txt(45),
            "senha": txt(32),
        }, ["nome"]),
        "indices": [
            {"keys": [("login", 1)], "name": "uq_usuario_login", "unique": True,
             "partialFilterExpression": {"login": {"$type": "string"}}},
        ],
    },
    "professor": {
        "validator": colecao({
            "_id": txt(7, nulo=False),
            "cpf": inteiro(),                      
            "departamento": txt(5),                
            "formacao": enum(FORMACAO),
            "data_admissao": data(),
            "tipo_jornada_trabalho": enum(JORNADA),
            "salario": numero(),
        }),
        "indices": [
            {"keys": [("cpf", 1)], "name": "uq_professor_cpf", "unique": True,
             "partialFilterExpression": {"cpf": {"$type": "number"}}},
        ],
    },
    "estudante": {
        "validator": colecao({
            "_id": txt(7, nulo=False),
            "cpf": inteiro(),
            "mc": numero(minimo=0, maximo=99),      
            "ano_ingresso": inteiro(),
            "vinculos": {"bsonType": "array", "items": objeto({  
                "id_vinculo": inteiro(nulo=False),
                "curso": inteiro(),                 
                "data_entrada": data(),
                "status": enum(STATUS),
                "data_saida": data(),
            }, ["id_vinculo"])},
            "planos": {"bsonType": "array", "items": objeto({     
                "ano": inteiro(nulo=False),
                "id_projeto": inteiro(),            
                "mat_professor": txt(7),            
            }, ["ano"])},
        }),
        "indices": [
            {"keys": [("cpf", 1)], "name": "uq_estudante_cpf", "unique": True,
             "partialFilterExpression": {"cpf": {"$type": "number"}}},
            {"keys": [("vinculos.curso", 1)], "name": "ix_estudante_vinculo_curso"},
        ],
    },
    "curso": {
        "validator": colecao({
            "_id": inteiro(nulo=False),
            "nome": txt(100, nulo=False),
            "grau": enum(GRAU),
            "turno": enum(TURNO, nulo=False),
            "campus": txt(100),
            "nivel": enum(NIVEL),
        }, ["nome", "turno"]),
        "indices": [
            {"keys": [("nome", 1), ("turno", 1), ("campus", 1), ("nivel", 1)],
             "name": "uq_curso", "unique": True},
        ],
    },
    "departamento": {
        "validator": colecao({
            "_id": txt(5, nulo=False),
            "nome": txt(50, nulo=False),
            "chefe": txt(7),                        
            "orcamento": numero(minimo=0, exclusivo=True),  
            "comissal": numero(),
        }, ["nome"]),
        "indices": [],
    },
    "disciplina": {
        "validator": colecao({
            "_id": txt(8, nulo=False),
            "nome": txt(40, nulo=False),
            "pre_req": txt(8),                      
            "creditos": inteiro(minimo=1, maximo=11),  
            "depto_responsavel": txt(5),
        }, ["nome"]),
        "indices": [],
    },
    "semestre": {   
        "validator": colecao({
            "_id": {"bsonType": "objectId"},
            "ano": inteiro(nulo=False),
            "semestre": inteiro(nulo=False),
            "data_inicio": data(),
            "data_fom": data(),
        }, ["ano", "semestre"]),
        "indices": [
            {"keys": [("ano", 1), ("semestre", 1)], "name": "uq_semestre", "unique": True},
        ],
    },
    "projeto": {
        "validator": colecao({"_id": inteiro(nulo=False), "descricao": txt()}),
        "indices": [],
    },
    "sala": {
        "validator": colecao({"_id": inteiro(nulo=False), "descricao": txt()}),
        "indices": [],
    },
    "horario": {
        "validator": colecao({
            "_id": inteiro(nulo=False),
            "dia": txt(15, nulo=False),
            "slot": inteiro(nulo=False),
        }, ["dia", "slot"]),
        "indices": [],
    },
    "turma": {
        "validator": colecao({
            "_id": inteiro(nulo=False),
            "cod_disc": txt(8, nulo=False),         
            "numero": inteiro(),
            "ano": inteiro(),
            "semestre": inteiro(),
            "professores": {"bsonType": "array", "uniqueItems": True,   
                            "items": {"bsonType": "string", "maxLength": 7}},
            "alocacoes": {"bsonType": "array", "items": objeto({       
                "id_horario": inteiro(nulo=False),
                "id_sala": inteiro(nulo=False),
            }, ["id_horario", "id_sala"])},
            "matriculas": {"bsonType": "array", "items": objeto({       
                "mat_estudante": txt(7, nulo=False),
                "nota": numero(minimo=0),
            }, ["mat_estudante"])},
        }, ["cod_disc"]),
        "indices": [
            {"keys": [("cod_disc", 1), ("numero", 1), ("semestre", 1), ("ano", 1)],
             "name": "uq_turma", "unique": True},
            {"keys": [("alocacoes.id_horario", 1), ("alocacoes.id_sala", 1)],
             "name": "uq_alocacao", "unique": True,
             "partialFilterExpression": {"alocacoes.0": {"$exists": True}}},
        ],
    },
    "contadores": {
        "validator": colecao({"_id": {"bsonType": "string"}, "seq": inteiro(nulo=False)}, ["seq"]),
        "indices": [],
    },
}
