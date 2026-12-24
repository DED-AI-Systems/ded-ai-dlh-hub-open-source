"""Linha de comando: hub worker | hub catalogo | hub executar <conexão> | hub instalar | hub licenca"""

from __future__ import annotations

import argparse
import logging


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hub", description="DED AI Hub: worker")
    sub = parser.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker", help="agenda e executa sincronizações e tarefas do painel")
    w.add_argument("--uma-vez", dest="once", action="store_true", help="esvazia as filas e sai")
    c = sub.add_parser("catalogo", help="publica o catálogo de conectores no Supabase")
    c.add_argument("--sql", action="store_true", help="só imprime o SQL do catálogo (supabase/schema_catalogo.sql)")
    r = sub.add_parser("executar", help="executa uma conexão agora (sem fila)")
    r.add_argument("conexao_id")
    sub.add_parser("instalar", help="instalação própria: migra o banco, aplica a licença e cria o 1º admin")
    lic = sub.add_parser("licenca", help="licença da instalação própria")
    lsub = lic.add_subparsers(dest="acao", required=True)
    lv = lsub.add_parser("verificar", help="confere uma chave (HUB_LICENSE_KEY ou --chave)")
    lv.add_argument("--chave", default="")
    le = lsub.add_parser("emitir", help="gera uma chave (DED AI: precisa da chave privada)")
    le.add_argument("--privada", required=True, help="arquivo PEM da chave privada Ed25519")
    le.add_argument("--cliente", required=True)
    le.add_argument("--plano", required=True, choices=["community", "essencial", "profissional", "empresa"])
    le.add_argument("--organizacoes", type=int, default=1)
    le.add_argument("--expira", default=None, help="AAAA-MM-DD (vazio: não vence)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd == "catalogo" and args.sql:
        from hub.connectors.registry import catalog_sql

        print(catalog_sql(), end="")
        return 0

    if args.cmd == "licenca":
        import json
        import os

        from hub import licenca

        if args.acao == "emitir":
            with open(args.privada, "rb") as f:
                print(licenca.emitir(f.read(), args.cliente, args.plano, args.organizacoes, args.expira))
            return 0
        try:
            lic = licenca.verificar(args.chave or os.environ.get("HUB_LICENSE_KEY", ""))
        except licenca.LicencaInvalida as e:
            print(f"inválida: {e}")
            return 1
        print(json.dumps(lic.para_banco(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "instalar":
        from hub.instalacao import instalar

        return instalar()

    from hub.db import session_scope

    if args.cmd == "catalogo":
        from hub.connectors.registry import publish_catalog

        with session_scope() as s:
            print(f"{publish_catalog(s)} conectores publicados")
        return 0
    if args.cmd == "worker":
        from hub.engine.worker import loop

        loop(once=args.once)
        return 0
    if args.cmd == "executar":
        from hub.engine.runner import run_execution
        from hub.models import Conexao, Execucao

        with session_scope() as s:
            conn = s.get(Conexao, args.conexao_id)
            e = Execucao(conexao_id=conn.id, organizacao_id=conn.organizacao_id, gatilho="api")
            s.add(e)
            s.flush()
            run_execution(s, e)
            print(f"{e.status}: {e.estatisticas or e.erro}")
            return 0 if e.status == "ok" else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
