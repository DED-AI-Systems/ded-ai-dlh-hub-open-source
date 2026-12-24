"""Destinos não relacionais: MongoDB, Amazon DynamoDB e Elasticsearch/OpenSearch.

Cada stream vira uma coleção/tabela/índice <conexão>__<stream>. Com chave primária, o documento
tem id estável (a chave, ou as chaves unidas por "|") e a gravação é upsert: rodar de novo não
duplica. Sem chave, cada linha vira um documento novo.
  full_refresh  MongoDB e OpenSearch gravam numa coleção/índice temporário e trocam no fim;
                DynamoDB apaga os itens antigos que não vieram nesta execução.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal

import pyarrow as pa

from hub.connectors.base import ConnectorError, DestinationConnector, Field, StreamWriter, WriteContext, WriteResult


def nome(valor: str, limite: int = 120) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", valor.lower()).strip("_")[:limite] or "dados"


def _id(linha: dict, pk: list[str]) -> str | None:
    if not pk:
        return None
    return "|".join("" if linha.get(c) is None else str(linha.get(c)) for c in pk)


def _json(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, bytes):
        return v.hex()
    return v


# ------------------------------------------------------------------ MongoDB
class _MongoWriter(StreamWriter):
    def __init__(self, dest: MongoDestination, ctx: WriteContext):
        self.dest, self.ctx = dest, ctx
        self.db = dest.cliente()[dest.config["database"]]
        self.final = nome(f"{ctx.connection_slug}__{ctx.stream}")
        self.alvo = self.final if ctx.sync_mode != "full_refresh" else nome(f"_hubtmp_{ctx.run_id}_{self.final}")
        self.rows = 0

    def write(self, table: pa.Table) -> None:
        from pymongo import InsertOne, ReplaceOne

        if table.num_rows == 0:
            return
        ops = []
        for r in table.to_pylist():
            doc = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items()}
            chave = _id(r, self.ctx.primary_key)
            if chave is None:
                ops.append(InsertOne(doc))
            else:
                doc["_id"] = chave
                ops.append(ReplaceOne({"_id": chave}, doc, upsert=True))
        self.db[self.alvo].bulk_write(ops, ordered=False)
        self.rows += table.num_rows

    def close(self) -> WriteResult:
        if self.alvo != self.final:
            if self.rows:
                self.db[self.alvo].rename(self.final, dropTarget=True)
            else:
                self.db[self.final].delete_many({})
        return WriteResult(self.rows, 0, f"{self.dest.config['database']}.{self.final}")

    def abort(self) -> None:
        if self.alvo != self.final:
            self.db[self.alvo].drop()


class MongoDestination(DestinationConnector):
    key = "mongodb_destino"
    title = "MongoDB"
    description = "Grava em coleções de um MongoDB (também MongoDB Atlas e Amazon DocumentDB)."
    fields = [
        Field("uri", "Connection string", secret=True, placeholder="mongodb+srv://usuario:senha@cluster.mongodb.net"),
        Field("database", "Banco de dados", default="hub"),
    ]

    def cliente(self):
        if not hasattr(self, "_cliente"):
            from pymongo import MongoClient

            self._cliente = MongoClient(self.config["uri"], serverSelectionTimeoutMS=15000, tz_aware=True)
        return self._cliente

    def check(self) -> None:
        try:
            self.cliente().admin.command("ping")
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui conectar ao MongoDB: {exc}") from exc

    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter:
        return _MongoWriter(self, ctx)


# ------------------------------------------------------------------ DynamoDB
class _DynamoWriter(StreamWriter):
    def __init__(self, dest: DynamoDestination, ctx: WriteContext):
        self.dest, self.ctx = dest, ctx
        self.nome = nome(f"{dest.config.get('prefix') or ''}{ctx.connection_slug}__{ctx.stream}", 255)
        self.tabela = dest.tabela(self.nome)
        self.vistos: set[str] = set()
        self.rows = 0
        self.seq = 0

    def write(self, table: pa.Table) -> None:
        if table.num_rows == 0:
            return
        with self.tabela.batch_writer(overwrite_by_pkeys=["hub_id"]) as lote:
            for r in table.to_pylist():
                chave = _id(r, self.ctx.primary_key)
                if chave is None:
                    self.seq += 1
                    chave = f"{self.ctx.run_id}-{self.seq}"
                self.vistos.add(chave)
                item = {k: self._valor(v) for k, v in r.items() if v is not None and v != ""}
                item["hub_id"] = chave
                lote.put_item(Item=item)
        self.rows += table.num_rows

    @staticmethod
    def _valor(v):
        if isinstance(v, float):
            return Decimal(str(v))
        if isinstance(v, (datetime, date)):
            return v.isoformat()
        return v

    def close(self) -> WriteResult:
        if self.ctx.sync_mode == "full_refresh":
            # Itens que não vieram nesta execução saem (a tabela fica igual à fonte).
            kw = {"ProjectionExpression": "hub_id"}
            with self.tabela.batch_writer() as lote:
                while True:
                    r = self.tabela.scan(**kw)
                    for it in r.get("Items", []):
                        if it["hub_id"] not in self.vistos:
                            lote.delete_item(Key={"hub_id": it["hub_id"]})
                    if "LastEvaluatedKey" not in r:
                        break
                    kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
        return WriteResult(self.rows, 0, f"dynamodb:{self.nome}")


class DynamoDestination(DestinationConnector):
    key = "dynamodb_destino"
    title = "Amazon DynamoDB"
    description = "Grava em tabelas do DynamoDB (cria a tabela sob demanda, chave hub_id)."
    fields = [
        Field("region", "Região AWS", default="us-east-1"),
        Field("prefix", "Prefixo das tabelas", required=False, default="hub_", advanced=True),
        Field("aws_access_key_id", "AWS access key", required=False, help="Vazio = usa a role do Hub."),
        Field("aws_secret_access_key", "AWS secret key", type="password", secret=True, required=False),
    ]

    def recurso(self):
        import boto3

        c = self.config
        kw = {"region_name": c.get("region") or "us-east-1"}
        if c.get("aws_access_key_id"):
            kw |= {"aws_access_key_id": c["aws_access_key_id"], "aws_secret_access_key": c.get("aws_secret_access_key")}
        return boto3.resource("dynamodb", **kw)

    def tabela(self, nome_tabela: str):
        ddb = self.recurso()
        t = ddb.Table(nome_tabela)
        try:
            t.load()
        except ddb.meta.client.exceptions.ResourceNotFoundException:
            t = ddb.create_table(
                TableName=nome_tabela,
                BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "hub_id", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "hub_id", "AttributeType": "S"}],
            )
            t.wait_until_exists()
        return t

    def check(self) -> None:
        try:
            self.recurso().meta.client.list_tables(Limit=1)
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui acessar o DynamoDB: {exc}") from exc

    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter:
        return _DynamoWriter(self, ctx)


# ------------------------------------------------------------------ Elasticsearch / OpenSearch
class _BuscaWriter(StreamWriter):
    def __init__(self, dest: BuscaDestination, ctx: WriteContext):
        self.dest, self.ctx = dest, ctx
        self.alias = nome(f"{dest.config.get('prefix') or ''}{ctx.connection_slug}__{ctx.stream}", 200)
        self.indice = self.alias if ctx.sync_mode != "full_refresh" else f"{self.alias}__{ctx.run_id}"
        self.rows = 0
        if ctx.sync_mode != "full_refresh":
            self._indice_existente()

    def _indice_existente(self) -> None:
        """Incremental grava no índice atual (o alias pode apontar para um índice de full_refresh)."""
        r = self.dest.http().get(f"/_alias/{self.alias}")
        if r.status_code == 200 and r.json():
            self.indice = next(iter(r.json()))

    def write(self, table: pa.Table) -> None:
        if table.num_rows == 0:
            return
        linhas = []
        for r in table.to_pylist():
            chave = _id(r, self.ctx.primary_key)
            linhas.append(json.dumps({"index": {"_index": self.indice, **({"_id": chave} if chave else {})}}))
            linhas.append(json.dumps({k: _json(v) for k, v in r.items()}, ensure_ascii=False, default=str))
        resp = self.dest.http().post(
            "/_bulk", content="\n".join(linhas) + "\n", headers={"Content-Type": "application/x-ndjson"}
        )
        if resp.status_code >= 300:
            raise ConnectorError(f"O destino recusou o lote: {resp.text[:300]}")
        corpo = resp.json()
        if corpo.get("errors"):
            erro = next((i["index"]["error"] for i in corpo["items"] if "error" in i.get("index", {})), {})
            raise ConnectorError(f"O destino recusou documentos: {str(erro)[:300]}")
        self.rows += table.num_rows

    def close(self) -> WriteResult:
        h = self.dest.http()
        if self.indice != self.alias:
            h.post(f"/{self.indice}/_refresh")
            antigos = h.get(f"/_alias/{self.alias}")
            acoes = [{"add": {"index": self.indice, "alias": self.alias}}]
            if antigos.status_code == 200:
                acoes += [{"remove_index": {"index": i}} for i in antigos.json() if i != self.indice]
            elif h.head(f"/{self.alias}").status_code == 200:
                acoes.insert(0, {"remove_index": {"index": self.alias}})  # índice antigo com o nome do alias
            r = h.post("/_aliases", json={"actions": acoes})
            if r.status_code >= 300:
                raise ConnectorError(f"Não consegui trocar o índice: {r.text[:300]}")
        return WriteResult(self.rows, 0, f"{self.dest.config['url'].rstrip('/')}/{self.alias}")

    def abort(self) -> None:
        if self.indice != self.alias:
            self.dest.http().delete(f"/{self.indice}")


class BuscaDestination(DestinationConnector):
    key = "elasticsearch_destino"
    title = "Elasticsearch / OpenSearch"
    description = "Indexa os dados no Elasticsearch, OpenSearch ou Amazon OpenSearch Service, para busca e dashboards."
    fields = [
        Field("url", "Endereço", type="url", placeholder="https://busca.empresa.com.br:9200"),
        Field("username", "Usuário", required=False),
        Field("password", "Senha", type="password", secret=True, required=False),
        Field("api_key", "API key (no lugar de usuário e senha)", secret=True, required=False, advanced=True),
        Field("prefix", "Prefixo dos índices", required=False, default="hub_", advanced=True),
    ]

    def http(self):
        if not hasattr(self, "_http"):
            import httpx

            c = self.config
            h = {"Authorization": f"ApiKey {c['api_key']}"} if c.get("api_key") else {}
            auth = (c["username"], c.get("password") or "") if c.get("username") and not c.get("api_key") else None
            self._http = httpx.Client(base_url=c["url"].rstrip("/"), headers=h, auth=auth, timeout=60)
        return self._http

    def check(self) -> None:
        try:
            r = self.http().get("/")
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(f"Não consegui conectar: {exc}") from exc
        if r.status_code >= 300:
            raise ConnectorError(f"O servidor respondeu {r.status_code}: confira usuário, senha ou API key.")

    def open_stream(self, ctx: WriteContext, schema: pa.Schema) -> StreamWriter:
        return _BuscaWriter(self, ctx)
