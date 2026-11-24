"""Conexões com o MongoDB (destino) e com o PostgreSQL (origem da migração)."""
import os
import sys

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv()


def get_db():
    uri = os.getenv("MONGO_URI")
    if not uri:
        sys.exit("Defina MONGO_URI no arquivo .env")
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=8000)
        client.admin.command("ping")
    except PyMongoError as e:
        sys.exit(f"Não foi possível conectar ao MongoDB: {e}")
    return client[os.getenv("MONGO_DB", "universidade")]


def get_pg():
    # conexão com o PostgreSQL, usada apenas na migração
    import psycopg2

    faltando = [v for v in ("PG_HOST", "PG_DB", "PG_USER", "PG_PASSWORD") if not os.getenv(v)]
    if faltando:
        sys.exit(f"Variáveis ausentes no .env: {', '.join(faltando)}")
    try:
        return psycopg2.connect(
            host=os.getenv("PG_HOST"), port=os.getenv("PG_PORT", "5432"),
            dbname=os.getenv("PG_DB"), user=os.getenv("PG_USER"),
            password=os.getenv("PG_PASSWORD"), connect_timeout=10)
    except psycopg2.Error as e:
        sys.exit(f"Não foi possível conectar ao PostgreSQL: {e}")
