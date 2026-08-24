#!/usr/bin/env python3
"""Gera um HTML autocontido com os dados embutidos, para evidência.

Não faz parte da ferramenta: o dashboard busca os dados em /dados no runtime.
Este script congela uma coleta dentro da página para que ela possa ser aberta
sem o servidor no ar.
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import dashboard  # noqa: E402

dados = dashboard.coletar()
pagina = dashboard.PAGINA.replace("__INTERVALO__", "15").replace("__LIGADO__", "false")
# Troca a busca em /dados por um literal com a coleta congelada.
pagina = pagina.replace(
    'dados = await (await fetch("/dados")).json();',
    "dados = window.__SNAPSHOT__;")
pagina = pagina.replace(
    "let dados = null;",
    "let dados = null;\nwindow.__SNAPSHOT__ = " + json.dumps(dados, ensure_ascii=False) + ";")
destino = pathlib.Path(__file__).parent / "snapshot-dashboard.html"
destino.write_text(pagina, encoding="utf-8")
print("escrito:", destino, "|", destino.stat().st_size, "bytes")
