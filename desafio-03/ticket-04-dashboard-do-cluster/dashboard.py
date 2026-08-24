#!/usr/bin/env python3
"""Dashboard de leitura do cluster — parque da Metacortex.

Roda na máquina de quem opera, lê o contexto corrente do kubeconfig e mostra o
retrato de um namespace: pods, deployments, services e eventos.

    ./dashboard.py [--porta 8099] [--intervalo 0]

INVARIANTE: esta aplicação só lê. Ver VERBOS_PERMITIDOS abaixo — qualquer verbo
fora da lista é recusado antes de a chamada sair do processo.

Decisões técnicas em docs/02-decisoes-tecnicas.md.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

# ---------------------------------------------------------------------------
# INVARIANTE DE LEITURA
#
# Lista branca, não lista negra: um verbo novo do kubectl entra recusado por
# padrão, em vez de entrar liberado. Nenhum outro ponto do código monta uma
# linha de comando do kubectl.
VERBOS_PERMITIDOS = frozenset({"get", "version", "config"})
# ---------------------------------------------------------------------------

# Permite apontar para um wrapper (ex.: cluster com plugin de credencial exec).
KUBECTL = os.environ.get("KUBECTL", "kubectl")

# 20s cobre a latência de um apiserver remoto sem travar a tela quando ele cai.
TIMEOUT = int(os.environ.get("DASHBOARD_TIMEOUT", "20"))


class ErroDeCluster(Exception):
    """Falha classificada, com mensagem pronta para a tela."""

    def __init__(self, tipo, mensagem):
        super().__init__(mensagem)
        self.tipo = tipo          # inalcancavel | credencial | proibido | erro
        self.mensagem = mensagem


def _classificar(stderr):
    baixo = (stderr or "").lower()
    if "forbidden" in baixo or "cannot list resource" in baixo:
        return "proibido"
    if ("unauthorized" in baixo or "invalid bearer token" in baixo
            or "credentials" in baixo or "certificate has expired" in baixo
            or "x509" in baixo):
        return "credencial"
    if ("connection refused" in baixo or "was refused" in baixo
            or "no route to host" in baixo or "i/o timeout" in baixo
            or "timeout" in baixo or "no such host" in baixo
            or "connect:" in baixo or "unable to connect" in baixo
            or "dial tcp" in baixo or "did you specify the right host" in baixo
            or "couldn't get current server api group list" in baixo):
        return "inalcancavel"
    return "erro"


# O kubectl escreve ruído do klog em stderr antes do erro real:
# E0824 18:04:30.533423 70041 memcache.go:265] "Unhandled Error" err="..."
_RUIDO_KLOG = re.compile(r'^[EWIF]\d{4}\s')


def _primeira_linha(texto):
    """A mensagem que vai para a tela é a do erro, não a do klog."""
    linhas = [l.strip() for l in (texto or "").splitlines() if l.strip()]
    # Preferência: a linha que o kubectl escreve para o humano.
    for linha in linhas:
        if linha.lower().startswith(("error:", "the connection to the server")):
            return linha[len("error:"):].strip() if linha.lower().startswith("error:") else linha
    for linha in linhas:
        if not _RUIDO_KLOG.match(linha):
            return linha
    if linhas:
        # Só sobrou klog: extrai o err="..." de dentro dele.
        casado = re.search(r'err="(.+?)"', linhas[0])
        if casado:
            return casado.group(1).replace('\\"', '"')
        return linhas[0]
    return "falha desconhecida"


def kubectl(*argumentos):
    """Único ponto que fala com o cluster. Recusa verbo fora da lista branca."""
    if not argumentos or argumentos[0] not in VERBOS_PERMITIDOS:
        raise ErroDeCluster(
            "erro",
            "operação recusada: '{}' não está na lista de verbos de leitura"
            .format(argumentos[0] if argumentos else "(vazio)"))

    comando = KUBECTL.split() + list(argumentos)
    try:
        proc = subprocess.run(comando, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ErroDeCluster("inalcancavel",
                            "o apiserver não respondeu em {}s".format(TIMEOUT))
    except FileNotFoundError:
        raise ErroDeCluster("erro", "binário '{}' não encontrado nesta estação"
                            .format(KUBECTL.split()[0]))
    if proc.returncode != 0:
        raise ErroDeCluster(_classificar(proc.stderr), _primeira_linha(proc.stderr))
    return proc.stdout


def kubectl_json(*argumentos):
    saida = kubectl(*argumentos)
    try:
        return json.loads(saida)
    except json.JSONDecodeError:
        raise ErroDeCluster("erro", "resposta do kubectl não é JSON válido")


# ------------------------------------------------------------------ contexto

def contexto_corrente():
    """Contexto, cluster e servidor. Nunca oferece troca — ver D1 do escopo."""
    dados = {"contexto": None, "cluster": None, "servidor": None}
    try:
        dados["contexto"] = kubectl("config", "current-context").strip()
    except ErroDeCluster:
        return dados
    try:
        cfg = json.loads(kubectl("config", "view", "-o", "json", "--minify"))
        ctxs = cfg.get("contexts") or []
        if ctxs:
            dados["cluster"] = (ctxs[0].get("context") or {}).get("cluster")
        clusters = cfg.get("clusters") or []
        if clusters:
            dados["servidor"] = (clusters[0].get("cluster") or {}).get("server")
    except (ErroDeCluster, json.JSONDecodeError, IndexError):
        pass
    return dados


# ------------------------------------------------- normalização dos objetos

def _falta(dicionario, chave):
    """Distingue campo AUSENTE de campo com zero.

    readyReplicas some quando é zero; um .get(chave, 0) apagaria o sinal.
    """
    return chave not in (dicionario or {})


def normalizar_pod(item):
    meta = item.get("metadata") or {}
    status = item.get("status") or {}
    containers = status.get("containerStatuses") or []

    prontos = sum(1 for c in containers if c.get("ready"))
    total = len(item.get("spec", {}).get("containers") or []) or len(containers)
    reinicios = sum(c.get("restartCount") or 0 for c in containers)

    # O estado exibido é o do CONTAINER, não status.phase: um pod com container
    # em CrashLoopBackOff continua com phase Running.
    estado = status.get("phase") or "?"
    motivo = None
    for c in containers:
        st = c.get("state") or {}
        if "waiting" in st:
            estado = (st["waiting"] or {}).get("reason") or estado
            break
        if "terminated" in st:
            estado = (st["terminated"] or {}).get("reason") or estado
            break

    # O porquê da última morte — CrashLoopBackOff sozinho não diz nada.
    for c in containers:
        ultimo = ((c.get("lastState") or {}).get("terminated")) or {}
        if ultimo.get("reason"):
            codigo = ultimo.get("exitCode")
            motivo = "{}{}".format(ultimo["reason"],
                                   " ({})".format(codigo) if codigo is not None else "")
            break
    if motivo is None and not containers:
        # Pod que nunca chegou a criar container: o motivo está na condição.
        for cond in status.get("conditions") or []:
            if cond.get("status") == "False" and cond.get("reason"):
                motivo = cond["reason"]
                break

    return {
        "nome": meta.get("name"),
        "namespace": meta.get("namespace"),
        "estado": estado,
        "prontos": "{}/{}".format(prontos, total),
        "ok": prontos == total and total > 0,
        "reinicios": reinicios,
        "motivo": motivo,
        "no": (item.get("spec") or {}).get("nodeName"),
    }


def normalizar_deployment(item):
    meta = item.get("metadata") or {}
    spec = item.get("spec") or {}
    status = item.get("status") or {}

    desejado = spec.get("replicas", 0)
    # readyReplicas AUSENTE significa zero, e é o caso que interessa.
    pronto = 0 if _falta(status, "readyReplicas") else status.get("readyReplicas") or 0

    razao = None
    for cond in status.get("conditions") or []:
        if cond.get("type") == "Available" and cond.get("status") == "False":
            razao = cond.get("reason")
        if cond.get("type") == "Progressing" and cond.get("status") == "False":
            razao = cond.get("reason") or razao

    return {
        "nome": meta.get("name"),
        "namespace": meta.get("namespace"),
        "prontos": "{}/{}".format(pronto, desejado),
        "ok": pronto == desejado and desejado > 0,
        "razao": razao,
    }


def normalizar_services(servicos, slices):
    """Um Service sem endereço não traz lista vazia — não traz o campo.

    EndpointSlice e não Endpoints: o segundo está obsoleto desde a 1.33 (D4).
    """
    com_endereco = set()
    for s in slices:
        meta = s.get("metadata") or {}
        dono = (meta.get("labels") or {}).get("kubernetes.io/service-name")
        if not dono:
            continue
        # Ausência do campo 'endpoints' é o sinal; lista vazia idem.
        for ep in (s.get("endpoints") or []):
            if ep.get("addresses"):
                com_endereco.add((meta.get("namespace"), dono))
                break

    saida = []
    for item in servicos:
        meta = item.get("metadata") or {}
        spec = item.get("spec") or {}
        tipo = spec.get("type") or "ClusterIP"
        portas = ", ".join(
            "{}→{}".format(p.get("port"), p.get("targetPort"))
            for p in (spec.get("ports") or []))
        tem = (meta.get("namespace"), meta.get("name")) in com_endereco
        saida.append({
            "nome": meta.get("name"),
            "namespace": meta.get("namespace"),
            "tipo": tipo,
            "portas": portas,
            "endpoint": tem,
            # ExternalName não tem seletor e por definição não tem endpoint.
            "ok": tem or tipo == "ExternalName",
        })
    return saida


def normalizar_evento(item):
    meta = item.get("metadata") or {}
    envolvido = item.get("involvedObject") or {}
    return {
        "namespace": meta.get("namespace"),
        "tipo": item.get("type"),
        "motivo": item.get("reason"),
        "objeto": "{}/{}".format(envolvido.get("kind"), envolvido.get("name")),
        "mensagem": item.get("message"),
        "contagem": item.get("count") or 1,
        "quando": item.get("lastTimestamp") or item.get("eventTime")
                  or (meta.get("creationTimestamp")),
    }


# ------------------------------------------------------------ coleta da tela

def coletar():
    """Coleta os cinco painéis.

    Falha de um recurso não derruba os outros: cada painel carrega seu próprio
    aviso. É o caso do contexto de leitura restrita.
    """
    resultado = {"contexto": contexto_corrente(), "avisos": {}, "erro_geral": None}

    def painel(nome, funcao):
        try:
            resultado[nome] = funcao()
        except ErroDeCluster as e:
            resultado[nome] = []
            resultado["avisos"][nome] = {"tipo": e.tipo, "mensagem": e.mensagem}

    # Um primeiro toque barato decide se o cluster responde. Se não responde,
    # não adianta tentar cinco painéis e mostrar cinco vezes o mesmo erro.
    try:
        kubectl("version", "-o", "json")
    except ErroDeCluster as e:
        if e.tipo in ("inalcancavel", "credencial"):
            resultado["erro_geral"] = {"tipo": e.tipo, "mensagem": e.mensagem}
            for nome in ("namespaces", "pods", "deployments", "services", "eventos"):
                resultado[nome] = []
            return resultado

    painel("pods", lambda: [normalizar_pod(i) for i in
                            kubectl_json("get", "pods", "-A", "-o", "json").get("items", [])])
    painel("deployments", lambda: [normalizar_deployment(i) for i in
                                   kubectl_json("get", "deployments", "-A", "-o", "json").get("items", [])])

    def servicos():
        svc = kubectl_json("get", "services", "-A", "-o", "json").get("items", [])
        try:
            fatias = kubectl_json("get", "endpointslices", "-A", "-o", "json").get("items", [])
        except ErroDeCluster:
            # Sem permissão para slices: não dá para afirmar nada sobre endpoint.
            fatias = []
        return normalizar_services(svc, fatias)
    painel("services", servicos)

    painel("eventos", lambda: sorted(
        [normalizar_evento(i) for i in
         kubectl_json("get", "events", "-A", "-o", "json").get("items", [])],
        key=lambda e: e["quando"] or "", reverse=True)[:200])

    def namespaces():
        itens = kubectl_json("get", "namespaces", "-o", "json").get("items", [])
        contagem = {}
        for p in resultado.get("pods") or []:
            contagem[p["namespace"]] = contagem.get(p["namespace"], 0) + 1
        return [{"nome": (i.get("metadata") or {}).get("name"),
                 "fase": (i.get("status") or {}).get("phase"),
                 "pods": contagem.get((i.get("metadata") or {}).get("name"), 0)}
                for i in itens]
    painel("namespaces", namespaces)

    return resultado


# ------------------------------------------------------------------- a tela

PAGINA = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Dashboard do cluster — Metacortex</title>
<style>
:root{--bg:#0f1115;--painel:#171a21;--linha:#252a34;--txt:#dfe3ea;--fraco:#8b93a3;
--ok:#3fb950;--alerta:#d29922;--ruim:#f85149;--azul:#58a6ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);
font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace}
header{padding:12px 18px;border-bottom:1px solid var(--linha);display:flex;
gap:16px;align-items:center;flex-wrap:wrap;background:var(--painel)}
h1{font-size:15px;margin:0;font-weight:600}
.ctx{color:var(--fraco);font-size:12px}
.ctx b{color:var(--azul);font-weight:600}
input,select,button{background:#0d1017;color:var(--txt);border:1px solid var(--linha);
border-radius:6px;padding:6px 10px;font:inherit;font-size:13px}
button{cursor:pointer}
button:hover{border-color:var(--azul)}
main{padding:16px;display:grid;gap:16px;grid-template-columns:1fr 1fr}
section{background:var(--painel);border:1px solid var(--linha);border-radius:8px;
overflow:hidden;min-width:0}
section.largo{grid-column:1/-1}
h2{font-size:12px;margin:0;padding:9px 12px;border-bottom:1px solid var(--linha);
text-transform:uppercase;letter-spacing:.08em;color:var(--fraco);
display:flex;justify-content:space-between}
.corpo{max-height:340px;overflow:auto}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th{text-align:left;color:var(--fraco);font-weight:500;padding:6px 12px;
position:sticky;top:0;background:var(--painel);border-bottom:1px solid var(--linha)}
td{padding:5px 12px;border-bottom:1px solid #1c2029;vertical-align:top}
tr:last-child td{border-bottom:none}
.ns{color:var(--fraco)}
.ok{color:var(--ok)} .ruim{color:var(--ruim)} .alerta{color:var(--alerta)}
.motivo{color:var(--fraco);font-size:11.5px}
.vazio{padding:14px 12px;color:var(--fraco)}
.faixa{margin:0;padding:10px 18px;background:#2d1418;border-bottom:1px solid #58201f;
color:#ffb4ab}
.faixa.cred{background:#2d2410;border-color:#5a4a16;color:#f0cf7a}
.aviso{padding:12px;color:var(--alerta);font-size:12.5px}
.msg{white-space:pre-wrap;word-break:break-word}
</style></head><body>
<header>
  <h1>Dashboard do cluster</h1>
  <span class="ctx" id="ctx">carregando…</span>
  <span style="flex:1"></span>
  <select id="ns"><option value="">todos os namespaces</option></select>
  <input id="busca" placeholder="buscar por nome…" size="22">
  <button id="recarregar">recarregar</button>
  <label class="ctx"><input type="checkbox" id="auto"> auto <span id="seg"></span></label>
</header>
<div id="faixa"></div>
<main>
  <section><h2>Namespaces <span id="c-ns"></span></h2><div class="corpo" id="p-namespaces"></div></section>
  <section><h2>Deployments <span id="c-deployments"></span></h2><div class="corpo" id="p-deployments"></div></section>
  <section><h2>Pods <span id="c-pods"></span></h2><div class="corpo" id="p-pods"></div></section>
  <section><h2>Services <span id="c-services"></span></h2><div class="corpo" id="p-services"></div></section>
  <section class="largo"><h2>Eventos recentes <span id="c-eventos"></span></h2><div class="corpo" id="p-eventos"></div></section>
</main>
<script>
let dados = null;
const INTERVALO = __INTERVALO__;

const esc = s => String(s ?? "").replace(/[&<>"]/g, c =>
  ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

function filtrar(linhas){
  const ns = document.getElementById("ns").value;
  const q = document.getElementById("busca").value.trim().toLowerCase();
  return linhas.filter(l =>
    (!ns || l.namespace === ns) &&
    (!q || (l.nome || l.objeto || "").toLowerCase().includes(q)));
}

function tabela(id, linhas, colunas, aviso){
  const alvo = document.getElementById("p-" + id);
  const contador = document.getElementById("c-" + id);
  if (aviso){
    alvo.innerHTML = '<div class="aviso">sem permissão para ler ' + id +
      ' neste contexto<div class="motivo msg">' + esc(aviso.mensagem) + '</div></div>';
    contador.textContent = "—";
    return;
  }
  contador.textContent = linhas.length;
  if (!linhas.length){ alvo.innerHTML = '<div class="vazio">nada aqui</div>'; return; }
  alvo.innerHTML = "<table><thead><tr>" +
    colunas.map(c => "<th>" + c[0] + "</th>").join("") + "</tr></thead><tbody>" +
    linhas.map(l => "<tr>" + colunas.map(c => "<td>" + c[1](l) + "</td>").join("") + "</tr>").join("") +
    "</tbody></table>";
}

function estadoPod(p){
  const bom = p.ok && ["Running","Succeeded"].includes(p.estado);
  const classe = bom ? "ok" : (p.estado === "Pending" ? "alerta" : "ruim");
  let saida = '<span class="' + classe + '">' + esc(p.estado) + "</span>";
  if (p.motivo) saida += '<div class="motivo">' + esc(p.motivo) + "</div>";
  return saida;
}

function pintar(){
  if (!dados) return;
  const c = dados.contexto || {};
  document.getElementById("ctx").innerHTML =
    "contexto <b>" + esc(c.contexto || "?") + "</b> · " + esc(c.servidor || "");

  const faixa = document.getElementById("faixa");
  if (dados.erro_geral){
    const cred = dados.erro_geral.tipo === "credencial";
    faixa.innerHTML = '<p class="faixa' + (cred ? " cred" : "") + '">' +
      (cred ? "Credencial inválida ou expirada para este contexto."
            : "O cluster do contexto corrente não respondeu.") +
      '<br><span class="msg">' + esc(dados.erro_geral.mensagem) + "</span></p>";
  } else faixa.innerHTML = "";

  const sel = document.getElementById("ns");
  if (sel.options.length <= 1 && (dados.namespaces || []).length){
    for (const n of dados.namespaces)
      sel.insertAdjacentHTML("beforeend",
        '<option value="' + esc(n.nome) + '">' + esc(n.nome) + "</option>");
  }

  const av = dados.avisos || {};
  tabela("namespaces", filtrar((dados.namespaces||[]).map(n => ({...n, namespace:n.nome}))), [
    ["nome", n => esc(n.nome)],
    ["fase", n => esc(n.fase)],
    ["pods", n => n.pods],
  ], av.namespaces);

  tabela("deployments", filtrar(dados.deployments||[]), [
    ["namespace", d => '<span class="ns">' + esc(d.namespace) + "</span>"],
    ["nome", d => esc(d.nome)],
    ["prontos", d => '<span class="' + (d.ok?"ok":"ruim") + '">' + esc(d.prontos) + "</span>" +
                     (d.razao ? '<div class="motivo">' + esc(d.razao) + "</div>" : "")],
  ], av.deployments);

  tabela("pods", filtrar(dados.pods||[]), [
    ["namespace", p => '<span class="ns">' + esc(p.namespace) + "</span>"],
    ["nome", p => esc(p.nome)],
    ["estado", estadoPod],
    ["prontos", p => '<span class="' + (p.ok?"ok":"ruim") + '">' + esc(p.prontos) + "</span>"],
    ["restarts", p => p.reinicios > 0
        ? '<span class="alerta">' + p.reinicios + "</span>" : "0"],
  ], av.pods);

  tabela("services", filtrar(dados.services||[]), [
    ["namespace", s => '<span class="ns">' + esc(s.namespace) + "</span>"],
    ["nome", s => esc(s.nome)],
    ["tipo", s => esc(s.tipo)],
    ["portas", s => esc(s.portas)],
    ["endpoint", s => s.endpoint ? '<span class="ok">sim</span>'
                                 : '<span class="ruim">sem endpoint</span>'],
  ], av.services);

  tabela("eventos", filtrar(dados.eventos||[]), [
    ["namespace", e => '<span class="ns">' + esc(e.namespace) + "</span>"],
    ["tipo", e => '<span class="' + (e.tipo==="Warning"?"alerta":"") + '">' + esc(e.tipo) + "</span>"],
    ["motivo", e => esc(e.motivo)],
    ["objeto", e => esc(e.objeto)],
    ["mensagem", e => '<span class="msg">' + esc(e.mensagem) + "</span>" +
                      (e.contagem > 1 ? '<span class="motivo"> ×' + e.contagem + "</span>" : "")],
    ["quando", e => esc((e.quando||"").replace("T"," ").replace("Z",""))],
  ], av.eventos);
}

async function carregar(){
  const botao = document.getElementById("recarregar");
  botao.disabled = true; botao.textContent = "lendo…";
  try{
    dados = await (await fetch("/dados")).json();
    pintar();
  }catch(e){
    document.getElementById("faixa").innerHTML =
      '<p class="faixa">o processo local do dashboard não respondeu: ' + esc(e) + "</p>";
  }finally{ botao.disabled = false; botao.textContent = "recarregar"; }
}

document.getElementById("recarregar").onclick = carregar;
document.getElementById("ns").onchange = pintar;
document.getElementById("busca").oninput = pintar;

let timer = null;
const auto = document.getElementById("auto");
document.getElementById("seg").textContent = "(" + INTERVALO + "s)";
auto.onchange = () => {
  clearInterval(timer);
  if (auto.checked) timer = setInterval(carregar, INTERVALO * 1000);
};
if (INTERVALO > 0 && __LIGADO__){ auto.checked = true; auto.onchange(); }
carregar();
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    intervalo = 0

    def _responder(self, codigo, tipo, corpo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path.startswith("/dados"):
            corpo = json.dumps(coletar(), ensure_ascii=False).encode("utf-8")
            self._responder(200, "application/json; charset=utf-8", corpo)
            return
        if self.path in ("/", "/index.html"):
            intervalo = self.intervalo or 15   # valor usado quando a pessoa liga o auto
            pagina = (PAGINA.replace("__INTERVALO__", str(intervalo))
                            .replace("__LIGADO__", "true" if self.intervalo else "false"))
            self._responder(200, "text/html; charset=utf-8", pagina.encode("utf-8"))
            return
        self._responder(404, "text/plain; charset=utf-8", b"nao encontrado")

    # A aplicação só lê: nenhum outro método existe.
    def do_POST(self):
        self._responder(405, "text/plain; charset=utf-8",
                        b"esta aplicacao so le; nao existe rota de escrita")
    do_PUT = do_PATCH = do_DELETE = do_POST

    def log_message(self, formato, *args):
        pass  # o servidor local não polui o terminal de quem opera


def main(argv=None):
    p = argparse.ArgumentParser(description="Dashboard de leitura do cluster.")
    p.add_argument("--porta", type=int, default=8099)
    p.add_argument("--intervalo", type=int, default=0,
                   help="segundos entre atualizações automáticas; 0 desliga (padrão)")
    p.add_argument("--sem-navegador", action="store_true")
    args = p.parse_args(argv)

    if not shutil.which(KUBECTL.split()[0]):
        print("INDISPONIVEL: '{}' não encontrado. Instale o kubectl ou aponte a "
              "variável KUBECTL para o binário.".format(KUBECTL.split()[0]),
              file=sys.stderr)
        return 3

    ctx = contexto_corrente()
    Handler.intervalo = args.intervalo
    endereco = "http://127.0.0.1:{}".format(args.porta)
    print("dashboard em {}  ·  contexto: {}".format(endereco, ctx.get("contexto") or "?"))
    print("somente leitura — verbos permitidos: {}".format(
        ", ".join(sorted(VERBOS_PERMITIDOS))))

    servidor = HTTPServer(("127.0.0.1", args.porta), Handler)
    if not args.sem_navegador:
        try:
            webbrowser.open(endereco)
        except Exception:
            pass
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nencerrado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
