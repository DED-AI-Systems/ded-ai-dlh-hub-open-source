"""Baixar os dados de uma execução (tarefa "baixar_dados", pedida pelo painel).

De onde lê: os Parquet que a execução gravou, achados em execucoes.estatisticas
  - Airflow (nuvem): estatisticas.refine.<stream>.local  (bronze da DED AI, s3://...)
  - worker (Community e conexões fora do Airflow): estatisticas.<stream>.local  (pasta ou s3://)
Só os arquivos desta execução (part-<8 primeiros do id>-*.parquet); se não houver, a partição do dia.

O que entrega: um arquivo por stream em CSV, Excel ou Parquet, com link que vale 1 hora.
  - S3 (HUB_DOWNLOADS_BUCKET): s3://<bucket>/_downloads/<org>/<tarefa>/<arquivo> + link assinado
  - instalação própria: <HUB_DOWNLOADS_DIR>/<token>/<arquivo>, servido pelo nginx em /baixar/
Os dados pessoais já saem tratados (pseudonimizados na leitura), como estão no destino.
"""

from __future__ import annotations

import io
import logging
import re
import secrets
import shutil
import time
import uuid
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlparse

import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from sqlalchemy.orm import Session

from hub.config import settings
from hub.connectors.base import ConnectorError
from hub.models import Execucao, Tarefa
from hub.timeutil import now

log = logging.getLogger("hub.downloads")

FORMATOS = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "parquet": "application/vnd.apache.parquet",
}
LIMITE_EXCEL = 1_000_000  # o Excel abre até 1.048.576 linhas
LIMITE_LINHAS = 5_000_000  # acima disso, CSV/Excel ficam pesados demais: só Parquet
VALIDADE = 3600


def locais(execucao: Execucao) -> dict[str, str]:
    """{stream: local da partição} que esta execução gravou."""
    est = execucao.estatisticas or {}
    for etapa in ("refine", "entrega"):
        bloco = est.get(etapa)
        if isinstance(bloco, dict):
            achados = {s: d["local"] for s, d in bloco.items() if isinstance(d, dict) and d.get("local")}
            if achados:
                return achados
    return {s: d["local"] for s, d in est.items() if isinstance(d, dict) and str(d.get("local", "")).strip()}


def _s3():
    import boto3

    return boto3.client("s3", region_name=settings().aws_region)


def _ler_parquets(local: str, run: str) -> tuple[pa.Table, int]:
    """Lê os Parquet da execução nessa partição. Devolve (tabela, nº de arquivos)."""
    if local.startswith("s3://"):
        u = urlparse(local)
        bucket, prefixo = u.netloc, u.path.strip("/") + "/"
        s3 = _s3()
        chaves, token = [], None
        while True:
            kw = {"Bucket": bucket, "Prefix": prefixo, **({"ContinuationToken": token} if token else {})}
            r = s3.list_objects_v2(**kw)
            chaves += [o["Key"] for o in r.get("Contents", []) if o["Key"].endswith(".parquet")]
            if not r.get("IsTruncated"):
                break
            token = r["NextContinuationToken"]
        desta = [k for k in chaves if Path(k).name.startswith(f"part-{run}-")] or chaves
        partes = [pq.read_table(io.BytesIO(s3.get_object(Bucket=bucket, Key=k)["Body"].read())) for k in desta]
    else:
        pasta = Path(local)
        arquivos = sorted(pasta.glob("*.parquet")) if pasta.exists() else []
        desta = [p for p in arquivos if p.name.startswith(f"part-{run}-")] or arquivos
        partes = [pq.read_table(p) for p in desta]
    if not partes:
        raise ConnectorError(
            "Não encontrei os arquivos desta execução. Eles podem ter sido substituídos por uma mais nova."
        )
    return pa.concat_tables(partes, promote_options="permissive"), len(partes)


def _nome_arquivo(conexao: str, stream: str, quando, formato: str) -> str:
    from zoneinfo import ZoneInfo

    base = re.sub(r"[^A-Za-z0-9._-]+", "_", f"{conexao}_{stream}").strip("_")[:80]
    local = quando.astimezone(ZoneInfo(settings().timezone)) if quando.tzinfo else quando
    return f"{base}_{local:%Y-%m-%d_%H%M}.{formato}"


def _converter(tabela: pa.Table, formato: str) -> bytes:
    buf = io.BytesIO()
    if formato == "parquet":
        pq.write_table(tabela, buf, compression="zstd")
    elif formato == "csv":
        # Texto em UTF-8 com BOM: o Excel brasileiro abre acentos certo com duplo clique.
        buf.write("\ufeff".encode())
        pacsv.write_csv(tabela, buf)
    else:
        from openpyxl import Workbook

        wb = Workbook(write_only=True)
        ws = wb.create_sheet("dados")
        ws.append(tabela.column_names)
        for lote in tabela.to_batches(50_000):
            for linha in zip(*(c.to_pylist() for c in lote.columns), strict=False):
                ws.append([v if not isinstance(v, (dict, list)) else str(v) for v in linha])
        wb.save(buf)
    return buf.getvalue()


def _publicar(org: str, tarefa: str, nome: str, dados: bytes, formato: str) -> str:
    cfg = settings()
    if cfg.downloads_bucket:
        chave = f"_downloads/{org}/{tarefa}/{nome}"
        s3 = _s3()
        s3.put_object(Bucket=cfg.downloads_bucket, Key=chave, Body=dados, ContentType=FORMATOS[formato])
        return s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": cfg.downloads_bucket,
                "Key": chave,
                "ResponseContentDisposition": f'attachment; filename="{nome}"',
            },
            ExpiresIn=VALIDADE,
        )
    if cfg.downloads_dir:
        raiz = Path(cfg.downloads_dir)
        _limpar(raiz)
        token = secrets.token_urlsafe(24)
        destino = raiz / token / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(dados)
        return f"{cfg.site_url}/baixar/{token}/{nome}"
    raise ConnectorError("Download não configurado neste servidor (HUB_DOWNLOADS_BUCKET ou HUB_DOWNLOADS_DIR).")


def _limpar(raiz: Path) -> None:
    """Instalação própria: apaga os downloads com mais de 1 dia."""
    if not raiz.exists():
        return
    limite = time.time() - 86400
    for pasta in raiz.iterdir():
        try:
            if pasta.is_dir() and pasta.stat().st_mtime < limite:
                shutil.rmtree(pasta, ignore_errors=True)
        except OSError:
            pass


def baixar_dados(session: Session, t: Tarefa) -> dict:
    formato = (t.entrada or {}).get("formato", "csv")
    if formato not in FORMATOS:
        raise ConnectorError("Formato inválido: use csv, xlsx ou parquet.")
    e = session.get(Execucao, uuid.UUID(str(t.alvo_id)))
    if e is None or e.organizacao_id != t.organizacao_id:
        raise ConnectorError("Execução não encontrada.")
    if e.status != "ok":
        raise ConnectorError("Só dá para baixar os dados de uma execução concluída.")
    streams = locais(e)
    pedido = (t.entrada or {}).get("stream")
    if pedido:
        streams = {s: v for s, v in streams.items() if s == pedido}
    if not streams:
        raise ConnectorError("Esta execução não gravou arquivos para baixar (o destino é um banco de dados?).")

    run = str(e.id).replace("-", "")[:8]
    quando = e.finalizada_em or now()
    nome_cx = e.conexao.nome if e.conexao else "dados"
    arquivos = []
    for stream, local in streams.items():
        tabela, n = _ler_parquets(local, run)
        fmt = formato
        aviso = ""
        if fmt == "xlsx" and tabela.num_rows > LIMITE_EXCEL:
            linhas = f"{tabela.num_rows:,}".replace(",", ".")
            fmt, aviso = "csv", f"{linhas} linhas passam do limite do Excel: enviado em CSV."
        if fmt != "parquet" and tabela.num_rows > LIMITE_LINHAS:
            fmt, aviso = "parquet", "Arquivo grande demais para CSV/Excel: enviado em Parquet."
        nome = _nome_arquivo(nome_cx, stream, quando, fmt)
        dados = _converter(tabela, fmt)
        url = _publicar(str(e.organizacao_id), str(t.id), nome, dados, fmt)
        arquivos.append(
            {
                "stream": stream,
                "nome": nome,
                "url": url,
                "formato": fmt,
                "linhas": tabela.num_rows,
                "bytes": len(dados),
                "partes": n,
                "aviso": aviso,
            }
        )
        log.info("download %s: %s (%d linhas, %d bytes)", t.id, nome, tabela.num_rows, len(dados))
    return {"arquivos": arquivos, "expira_em": (now() + timedelta(seconds=VALIDADE)).isoformat()}
