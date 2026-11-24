"""
Cria as coleções com validadores e índices.
"""
from conexao import get_db
from esquema import COLECOES


def main():
    db = get_db()
    existentes = [n for n in COLECOES if n in db.list_collection_names()]
    if existentes:
        print("Estas coleções já existem e serão APAGADAS:", ", ".join(existentes))
        if input("Confirma? (s/N): ").strip().lower() != "s":
            print("Cancelado.")
            return
        for nome in existentes:
            db.drop_collection(nome)

    for nome, cfg in COLECOES.items():
        db.create_collection(
            nome,
            validator={"$jsonSchema": cfg["validator"]},
            validationLevel="strict",    # vale para inserções e atualizações
            validationAction="error",    
        )
        for idx in cfg["indices"]:
            opcoes = {k: v for k, v in idx.items() if k != "keys"}
            db[nome].create_index(idx["keys"], **opcoes)
        print(f"[OK] {nome:<13} validador + {len(cfg['indices'])} índice(s) extra(s)")
    print(f"\n{len(COLECOES)} coleções criadas em '{db.name}'.")


if __name__ == "__main__":
    main()
