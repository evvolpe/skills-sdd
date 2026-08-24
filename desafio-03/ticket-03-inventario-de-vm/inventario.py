#!/usr/bin/env python3
"""Coletor de inventário e drift de VM do parque da Metacortex.

Roda na estação de quem opera, entra por SSH num host, levanta o retrato real e
compara com o baseline declarado do parque.

    ./inventario.py --host 10.42.7.14 --user coleta --key ~/.ssh/id_ed25519

Códigos de saída: 0 conforme · 1 desvio · 2 host inalcançável · 3 erro de uso.
Ver docs/01-comportamento.md e docs/02-decisoes-tecnicas.md.

Invariantes: só lê o host, e a chave privada nunca aparece em nenhuma saída.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

try:
    import yaml
except ImportError:
    print("INDISPONIVEL: PyYAML não instalado. Instale com: pip install pyyaml",
          file=sys.stderr)
    sys.exit(3)

SAIDA_CONFORME = 0
SAIDA_DESVIO = 1
SAIDA_INALCANCAVEL = 2
SAIDA_USO = 3

# Endereços que tornam uma porta acessível de fora do host. Qualquer outro bind
# — 127.0.0.1, ::1 ou um IP de interface — é considerado não público.
BINDS_PUBLICOS = ("0.0.0.0", "::", "*")

# Unidades que a propria coleta pode ativar. Ver D3 e a nota de idempotencia
# em docs/01-comportamento.md.
UNIDADES_ATIVADAS_PELA_COLETA = ("systemd-timedated.service",)

MOTIVO_PRIVILEGIO = "exige privilegio que o usuario da coleta nao tem"

# ---------------------------------------------------------------- coleta remota

MARCADOR = "###{}###"

BLOCOS = [
    ("HOSTNAME", "hostname"),
    ("OS", "cat /etc/os-release 2>/dev/null"),
    ("KERNEL", "uname -r"),
    # --all para enxergar unidade instalada e parada: é desvio diferente de ausente.
    ("SERVICOS", "systemctl list-units --type=service,socket --all "
                 "--no-legend --no-pager --plain 2>/dev/null"),
    ("SWAP", "cat /proc/swaps 2>/dev/null"),
    # -p só revela o processo dono com privilégio; sem ele a porta ainda aparece,
    # e é a porta que a conformidade precisa.
    ("PORTAS", "ss -ltnp 2>/dev/null || ss -ltn 2>/dev/null || netstat -ltnp 2>/dev/null"),
    ("CHAVES", "cat ~/.ssh/authorized_keys 2>/dev/null"),
    # sshd -T dá a configuração EFETIVA. Exige privilégio; sem ele não há saída e
    # a regra vira nao_verificado, em vez de ler o arquivo e mentir.
    ("SSHD", "sshd -T 2>/dev/null | grep -i '^permitrootlogin' "
             "|| /usr/sbin/sshd -T 2>/dev/null | grep -i '^permitrootlogin'"),
    # timedatectl fala por D-Bus e ATIVA systemd-timedated, o que faria a
    # coleta aparecer no retrato da execucao seguinte. Por isso as fontes
    # que nao ativam nada vem primeiro; timedatectl e o ultimo recurso.
    ("NTP", "if [ -e /run/systemd/timesync/synchronized ]; then "
            "echo FONTE=timesync; echo NTPSynchronized=yes; "
            "elif command -v chronyc >/dev/null 2>&1; then "
            "echo FONTE=chrony; chronyc tracking 2>/dev/null; "
            "else echo FONTE=timedatectl; timedatectl show 2>/dev/null; fi"),
    ("NTP_UNIDADE", "systemctl list-units --type=service --state=active --no-legend "
                    "--no-pager --plain 2>/dev/null | "
                    "grep -E '^(chrony|chronyd|systemd-timesyncd|ntpd|ntp)\\.service' || true"),
]


def montar_script():
    linhas = ["set +e"]
    for nome, comando in BLOCOS:
        linhas.append('echo "{}"'.format(MARCADOR.format(nome)))
        linhas.append(comando)
    linhas.append('echo "{}"'.format(MARCADOR.format("FIM")))
    return "\n".join(linhas) + "\n"


def fatiar(saida):
    """Bloco ausente ou vazio devolve None — vira nao_verificado, não erro global."""
    blocos = {nome: None for nome, _ in BLOCOS}
    atual, acumulado = None, []

    def fechar():
        if atual is not None:
            texto = "\n".join(acumulado).strip()
            blocos[atual] = texto or None

    for linha in saida.splitlines():
        marcado = linha.strip()
        if marcado.startswith("###") and marcado.endswith("###"):
            fechar()
            nome = marcado.strip("#")
            atual, acumulado = (nome if nome in blocos else None), []
            continue
        if atual is not None:
            acumulado.append(linha)
    fechar()
    return blocos


def depurar(texto, caminho_chave):
    """Segunda camada da proteção da credencial (D6).

    A primeira é estrutural: o processo nunca lê o arquivo da chave. Esta troca o
    caminho por <chave> e suprime qualquer linha com material de chave privada,
    porque a mensagem vem do ssh e não é controlada por nós.
    """
    if not texto:
        return texto
    limpo = texto.replace(caminho_chave, "<chave>")
    expandido = os.path.abspath(os.path.expanduser(caminho_chave))
    limpo = limpo.replace(expandido, "<chave>")
    return "\n".join(l for l in limpo.splitlines() if "PRIVATE KEY" not in l.upper())


def classificar_falha(codigo, stderr):
    """Distingue as quatro situações de host inalcançável. A ação do operador
    é diferente em cada uma, então a mensagem precisa dizer qual foi."""
    baixo = (stderr or "").lower()
    if "permission denied" in baixo or "publickey" in baixo:
        return "chave recusada pelo host (permission denied)"
    if "connection refused" in baixo:
        return "SSH fora do ar no host (connection refused)"
    if "timed out" in baixo or "timeout" in baixo or codigo == 124:
        return "tempo esgotado ao conectar (timeout)"
    if ("could not resolve" in baixo or "name or service not known" in baixo
            or "no route to host" in baixo or "network is unreachable" in baixo):
        return "endereço inalcançável (host não resolvido ou sem rota)"
    if "host key verification failed" in baixo:
        return "verificação de host key falhou"
    primeira = (stderr or "").strip().splitlines()
    return primeira[0] if primeira else "falha desconhecida na conexão SSH"


def coletar(endereco, usuario, chave, porta, timeout):
    """Uma conexão, um script, um retrato. Devolve (blocos, None) ou (None, erro)."""
    comando = [
        "ssh",
        "-i", chave,
        "-p", str(porta),
        "-o", "BatchMode=yes",                 # nunca pede senha interativamente
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "ConnectTimeout={}".format(timeout),
        "-o", "LogLevel=ERROR",
        "{}@{}".format(usuario, endereco),
        "bash -s",
    ]
    try:
        proc = subprocess.run(
            comando, input=montar_script(), capture_output=True, text=True,
            # margem sobre o ConnectTimeout para a coleta em si terminar
            timeout=timeout + 30,
        )
    except subprocess.TimeoutExpired:
        return None, "tempo esgotado durante a coleta (timeout)"
    except FileNotFoundError:
        return None, "INDISPONIVEL: binário 'ssh' não encontrado nesta estação"

    if proc.returncode != 0 and not proc.stdout.strip():
        return None, classificar_falha(proc.returncode, depurar(proc.stderr, chave))
    return fatiar(proc.stdout), None


# --------------------------------------------------------- normalização de dados

def ler_os(bloco):
    if not bloco:
        return {"distribuicao": None, "versao": None}
    campos = {}
    for linha in bloco.splitlines():
        if "=" in linha:
            k, _, v = linha.partition("=")
            campos[k.strip()] = v.strip().strip('"')
    return {"distribuicao": (campos.get("ID") or "").lower() or None,
            "versao": campos.get("VERSION_ID") or None}


def ler_servicos(bloco):
    if not bloco:
        return None
    servicos = []
    for linha in bloco.splitlines():
        partes = linha.split()
        if len(partes) < 4:
            continue
        unidade = partes[0]
        if not (unidade.endswith(".service") or unidade.endswith(".socket")):
            continue
        if unidade in UNIDADES_ATIVADAS_PELA_COLETA:
            # Artefato da medicao, nao do host: timedatectl ativa esta unidade
            # por D-Bus. Reporta-la faria a coleta aparecer no proprio retrato.
            continue
        servicos.append({
            "nome": unidade,
            "tipo": "socket" if unidade.endswith(".socket") else "service",
            # ACTIVE é a 3a coluna do --plain: UNIT LOAD ACTIVE SUB ...
            "estado": partes[2],
        })
    return servicos or None


def ler_swap(bloco):
    if bloco is None:
        return {"habilitado": None, "tamanho": None}
    linhas = [l for l in bloco.splitlines() if l.strip()]
    # /proc/swaps sempre traz o cabeçalho; só cabeçalho significa swap desligado.
    if len(linhas) <= 1:
        return {"habilitado": False, "tamanho": None}
    total_kb = 0
    for linha in linhas[1:]:
        partes = linha.split()
        if len(partes) >= 3 and partes[2].isdigit():
            total_kb += int(partes[2])
    return {"habilitado": True, "tamanho": formatar_tamanho(total_kb)}


def formatar_tamanho(kb):
    if kb <= 0:
        return None
    for unidade, divisor in (("G", 1024 * 1024), ("M", 1024), ("K", 1)):
        if kb >= divisor:
            valor = kb / divisor
            return "{:g}{}".format(round(valor, 1), unidade)
    return "{}K".format(kb)


def ler_portas(bloco):
    if not bloco:
        return None
    portas = []
    for linha in bloco.splitlines():
        if linha.startswith(("State", "Proto", "Active")):
            continue
        partes = linha.split()
        if len(partes) < 4:
            continue
        # ss: State Recv-Q Send-Q Local:Port Peer:Port [Process]
        local = partes[3] if partes[0] in ("LISTEN", "UNCONN") else None
        if local is None:
            for p in partes:
                if ":" in p and not p.startswith("users:"):
                    local = p
                    break
        if not local or ":" not in local:
            continue
        endereco, _, porta = local.rpartition(":")
        if not porta.isdigit():
            continue
        processo = None
        casado = re.search(r'users:\(\("([^"]+)"', linha)
        if casado:
            processo = casado.group(1)
        portas.append({
            "porta": int(porta),
            "bind": endereco.strip("[]") or "0.0.0.0",
            "processo": processo,
        })
    return portas or None


def ler_chaves(bloco):
    if not bloco:
        return None
    chaves = []
    for linha in bloco.splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        partes = linha.split()
        # tipo base64 [comentário] — o comentário é a identificação da chave
        identificacao = " ".join(partes[2:]) if len(partes) >= 3 else None
        chaves.append({"identificacao": identificacao or None})
    return chaves or None


def ler_login_root(bloco):
    """Configuração efetiva. None quando sshd -T não pôde rodar."""
    if not bloco:
        return None
    for linha in bloco.splitlines():
        if linha.lower().startswith("permitrootlogin"):
            valor = linha.split()[-1].lower()
            return valor not in ("no", "prohibit-password", "forced-commands-only")
    return None


def ler_ntp(bloco, bloco_unidade):
    sincronizado, mecanismo = None, None
    if bloco:
        for linha in bloco.splitlines():
            if linha.startswith("FONTE="):
                fonte = linha.split("=", 1)[1].strip()
                if fonte == "timesync":
                    mecanismo = "systemd-timesyncd"
                elif fonte == "chrony":
                    mecanismo = "chrony"
            if linha.startswith("NTPSynchronized="):
                sincronizado = linha.split("=", 1)[1].strip().lower() == "yes"
            # chronyc tracking: "Leap status : Normal" indica relogio sincronizado
            if linha.strip().startswith("Leap status"):
                sincronizado = "normal" in linha.lower()
    if bloco_unidade:
        primeira = bloco_unidade.split()
        if primeira:
            mecanismo = primeira[0].replace(".service", "")
    return {"sincronizado": sincronizado, "mecanismo": mecanismo}


def montar_inventario(blocos):
    return {
        "so": ler_os(blocos["OS"]),
        "kernel": {"versao": blocos["KERNEL"]},
        "servicos": ler_servicos(blocos["SERVICOS"]),
        "swap": ler_swap(blocos["SWAP"]),
        "portas_em_escuta": ler_portas(blocos["PORTAS"]),
        "chaves_ssh": ler_chaves(blocos["CHAVES"]),
        "ssh": {"login_de_root": ler_login_root(blocos["SSHD"])},
        "ntp": ler_ntp(blocos["NTP"], blocos["NTP_UNIDADE"]),
    }


# ------------------------------------------------------------------ versão

def comparar_versao(encontrada, minima):
    """Compara por componente numérico, não por string.

    '22.04.5' >= '22.04'  e  '5.15.0-317' < '6.5'. Sufixo não numérico é
    ignorado — kernel traz '-317.197.5.1.el8uek.aarch64' e nada disso é versão.
    """
    def partes(v):
        numeros = []
        for pedaco in re.split(r"[.\-_+]", str(v)):
            if pedaco.isdigit():
                numeros.append(int(pedaco))
            else:
                casado = re.match(r"^(\d+)", pedaco)
                if casado:
                    numeros.append(int(casado.group(1)))
                break
        return numeros

    a, b = partes(encontrada), partes(minima)
    tamanho = max(len(a), len(b))
    a += [0] * (tamanho - len(a))
    b += [0] * (tamanho - len(b))
    return (a > b) - (a < b)


# ------------------------------------------------------------- conformidade

def severidade_de(baseline, regra):
    """A severidade vem SEMPRE do baseline, nunca é decidida pela ferramenta."""
    for nivel, regras in (baseline.get("severidade") or {}).items():
        if regra in (regras or []):
            return nivel
    return "medio"


def avaliar(inv, baseline):
    esperado = baseline.get("esperado") or {}
    entradas = []

    def conforme(regra, esp, enc):
        entradas.append({"regra": regra, "esperado": esp, "encontrado": enc,
                         "veredito": "conforme"})

    def desvio(regra, esp, enc):
        entradas.append({"regra": regra, "esperado": esp, "encontrado": enc,
                         "veredito": "desvio",
                         "severidade": severidade_de(baseline, regra)})

    def nao_verificado(regra, esp, motivo):
        entradas.append({"regra": regra, "esperado": esp, "encontrado": None,
                         "veredito": "nao_verificado", "motivo": motivo})

    # --- so.distribuicao
    esp = (esperado.get("so") or {}).get("distribuicao")
    enc = inv["so"]["distribuicao"]
    if enc is None:
        nao_verificado("so.distribuicao", esp, "nao foi possivel ler /etc/os-release")
    elif enc == esp:
        conforme("so.distribuicao", esp, enc)
    else:
        desvio("so.distribuicao", esp, enc)

    # --- so.versao_minima
    esp = (esperado.get("so") or {}).get("versao_minima")
    enc = inv["so"]["versao"]
    if enc is None:
        nao_verificado("so.versao_minima", esp, "nao foi possivel ler /etc/os-release")
    elif comparar_versao(enc, esp) >= 0:
        conforme("so.versao_minima", esp, enc)
    else:
        desvio("so.versao_minima", esp, enc)

    # --- kernel.versao_minima
    esp = (esperado.get("kernel") or {}).get("versao_minima")
    enc = inv["kernel"]["versao"]
    if enc is None:
        nao_verificado("kernel.versao_minima", esp, "nao foi possivel ler uname -r")
    elif comparar_versao(enc, esp) >= 0:
        conforme("kernel.versao_minima", esp, enc)
    else:
        desvio("kernel.versao_minima", esp, enc)

    # --- servicos.ativos / servicos.proibidos
    servicos = inv["servicos"]
    esp_ativos = (esperado.get("servicos") or {}).get("ativos") or []
    esp_proibidos = (esperado.get("servicos") or {}).get("proibidos") or []
    if servicos is None:
        nao_verificado("servicos.ativos", esp_ativos, "nao foi possivel listar unidades do systemd")
        nao_verificado("servicos.proibidos", esp_proibidos, "nao foi possivel listar unidades do systemd")
    else:
        por_nome = {s["nome"]: s for s in servicos}
        faltando = []
        for nome in esp_ativos:
            # O baseline nomeia sem sufixo ("chrony"); a unidade pode ser
            # chrony.service ou chronyd.service.
            achado = None
            for candidato in (nome, nome + ".service", nome + "d.service", nome + ".socket"):
                if candidato in por_nome:
                    achado = por_nome[candidato]
                    break
            if achado is None:
                faltando.append("{}: ausente".format(nome))
            elif achado["estado"] != "active":
                # instalado e parado é desvio diferente de ausente, e o plantão
                # trata os dois de forma diferente
                faltando.append("{}: {}".format(nome, achado["estado"]))
        if faltando:
            desvio("servicos.ativos", esp_ativos, ", ".join(faltando))
        else:
            conforme("servicos.ativos", esp_ativos, "todos ativos")

        presentes = [n for n in esp_proibidos
                     if n in por_nome and por_nome[n]["estado"] == "active"]
        if presentes:
            desvio("servicos.proibidos", esp_proibidos,
                   ", ".join("{}: active".format(n) for n in presentes))
        else:
            conforme("servicos.proibidos", esp_proibidos, "nenhum ativo")

    # --- swap.habilitado
    esp = (esperado.get("swap") or {}).get("habilitado")
    enc = inv["swap"]["habilitado"]
    if enc is None:
        nao_verificado("swap.habilitado", esp, "nao foi possivel ler /proc/swaps")
    elif enc == esp:
        conforme("swap.habilitado", esp, enc)
    else:
        tamanho = inv["swap"]["tamanho"]
        desvio("swap.habilitado", esp,
               "{}{}".format(enc, " ({})".format(tamanho) if tamanho else ""))

    # --- portas
    portas = inv["portas_em_escuta"]
    cfg = esperado.get("portas_em_escuta") or {}
    esp_publicas = cfg.get("publicas_permitidas") or []
    esp_internas = cfg.get("somente_rede_interna") or []
    if portas is None:
        nao_verificado("portas_em_escuta.publicas_permitidas", esp_publicas,
                       "nao foi possivel listar portas em escuta")
        nao_verificado("portas_em_escuta.somente_rede_interna", esp_internas,
                       "nao foi possivel listar portas em escuta")
    else:
        publicas = {p["porta"] for p in portas if p["bind"] in BINDS_PUBLICOS}
        indevidas = sorted(publicas - set(esp_publicas) - set(esp_internas))
        if indevidas:
            desvio("portas_em_escuta.publicas_permitidas", esp_publicas,
                   "publicas fora da lista: {}".format(
                       ", ".join(str(p) for p in indevidas)))
        else:
            conforme("portas_em_escuta.publicas_permitidas", esp_publicas,
                     "nenhuma porta publica fora da lista")

        expostas = sorted(p for p in esp_internas if p in publicas)
        if expostas:
            desvio("portas_em_escuta.somente_rede_interna", esp_internas,
                   ", ".join("{} em 0.0.0.0".format(p) for p in expostas))
        else:
            conforme("portas_em_escuta.somente_rede_interna", esp_internas,
                     "nenhuma exposta publicamente")

    # --- chaves_ssh.emitidas_por
    esp = (esperado.get("chaves_ssh") or {}).get("emitidas_por")
    chaves = inv["chaves_ssh"]
    if chaves is None:
        nao_verificado("chaves_ssh.emitidas_por", esp,
                       "nao foi possivel ler ~/.ssh/authorized_keys")
    else:
        estranhas = []
        for chave in chaves:
            ident = chave["identificacao"]
            if ident is None:
                # Chave que existe e não se pode atribuir a ninguém é exatamente
                # o risco que a regra pega — é desvio, não "não verificado".
                estranhas.append("chave sem identificação")
            elif esp and esp not in ident:
                estranhas.append(ident)
        if estranhas:
            desvio("chaves_ssh.emitidas_por", esp, ", ".join(estranhas))
        else:
            conforme("chaves_ssh.emitidas_por", esp,
                     "{} chave(s), todas da plataforma".format(len(chaves)))

    # --- ssh.login_de_root
    esp = (esperado.get("ssh") or {}).get("login_de_root")
    enc = inv["ssh"]["login_de_root"]
    if enc is None:
        nao_verificado("ssh.login_de_root", esp, MOTIVO_PRIVILEGIO)
    elif enc == esp:
        conforme("ssh.login_de_root", esp, enc)
    else:
        desvio("ssh.login_de_root", esp, enc)

    # --- ntp.sincronizado
    esp = (esperado.get("ntp") or {}).get("sincronizado")
    enc = inv["ntp"]["sincronizado"]
    if enc is None:
        nao_verificado("ntp.sincronizado", esp, "nao foi possivel ler o estado de sincronizacao")
    elif enc == esp:
        conforme("ntp.sincronizado", esp, enc)
    else:
        desvio("ntp.sincronizado", esp, enc)

    return entradas


def resumir(conformidade):
    resumo = {"conforme": 0, "desvio": 0, "nao_verificado": 0, "por_severidade": {}}
    for e in conformidade:
        resumo[e["veredito"]] += 1
        if e["veredito"] == "desvio":
            sev = e.get("severidade", "medio")
            resumo["por_severidade"][sev] = resumo["por_severidade"].get(sev, 0) + 1
    return resumo


# ------------------------------------------------------------------- saídas

ORDEM_SEVERIDADE = {"critico": 0, "alto": 1, "medio": 2}
ROTULO_SEVERIDADE = {"critico": "crítico", "alto": "alto", "medio": "médio"}


def como_texto(valor):
    if valor is None:
        return "—"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, list):
        return ", ".join(str(v) for v in valor)
    return str(valor)


def render_markdown(relatorio, versao_baseline):
    host = relatorio["host"]
    instante = host["coletado_em"].replace("T", " ").replace("Z", "")
    linhas = [
        "# Inventário — {} ({})".format(host["hostname"] or "?", host["endereco"]),
        "Coletado em {} UTC · baseline v{}".format(instante, versao_baseline),
        "",
    ]

    desvios = [e for e in relatorio["conformidade"] if e["veredito"] == "desvio"]
    if desvios:
        desvios.sort(key=lambda e: ORDEM_SEVERIDADE.get(e.get("severidade"), 9))
        linhas += ["## Desvios", "",
                   "| Severidade | Regra | Esperado | Encontrado |",
                   "|---|---|---|---|"]
        for e in desvios:
            linhas.append("| {} | {} | {} | {} |".format(
                ROTULO_SEVERIDADE.get(e.get("severidade"), e.get("severidade")),
                e["regra"], como_texto(e["esperado"]), como_texto(e["encontrado"])))
        linhas.append("")

    nao_verificados = [e for e in relatorio["conformidade"]
                       if e["veredito"] == "nao_verificado"]
    if nao_verificados:
        linhas += ["## Não verificado", "", "| Regra | Motivo |", "|---|---|"]
        for e in nao_verificados:
            linhas.append("| {} | {} |".format(e["regra"], e.get("motivo", "—")))
        linhas.append("")

    conformes = [e["regra"] for e in relatorio["conformidade"]
                 if e["veredito"] == "conforme"]
    if conformes:
        linhas += ["## Conforme", "", " · ".join(conformes), ""]

    if not desvios and not nao_verificados:
        linhas += ["Host conforme: nenhum desvio.", ""]

    return "\n".join(linhas)


# ---------------------------------------------------------------------- CLI

def argumentos(argv):
    p = argparse.ArgumentParser(
        description="Inventário e drift de VM do parque da Metacortex.",
        epilog="Códigos: 0 conforme · 1 desvio · 2 inalcançável · 3 erro de uso.")
    p.add_argument("--host", required=True, help="endereço da VM")
    p.add_argument("--user", required=True, help="usuário da coleta")
    p.add_argument("--key", required=True, help="caminho da chave privada")
    p.add_argument("--baseline", default="baseline.yaml")
    p.add_argument("--formato", choices=("json", "markdown", "ambos"), default="markdown")
    p.add_argument("--porta", type=int, default=22)
    # 20s cobre o handshake numa rede do parque sem travar um laço sobre N hosts.
    p.add_argument("--timeout", type=int, default=20)
    p.add_argument("--strict", action="store_true",
                   help="promove nao_verificado a falha (sai 1)")
    return p.parse_args(argv)


def main(argv=None):
    args = argumentos(argv)

    if not os.path.exists(args.key):
        print("ERRO: chave privada não encontrada em <chave>", file=sys.stderr)
        return SAIDA_USO
    try:
        with open(args.baseline, encoding="utf-8") as fh:
            baseline = yaml.safe_load(fh)
    except FileNotFoundError:
        print("ERRO: baseline '{}' não encontrado".format(args.baseline), file=sys.stderr)
        return SAIDA_USO
    except yaml.YAMLError as e:
        print("ERRO: baseline '{}' não é YAML válido: {}".format(
            args.baseline, str(e).splitlines()[0]), file=sys.stderr)
        return SAIDA_USO
    if not isinstance(baseline, dict) or "esperado" not in baseline:
        print("ERRO: baseline sem a chave 'esperado'", file=sys.stderr)
        return SAIDA_USO

    blocos, erro = coletar(args.host, args.user, args.key, args.porta, args.timeout)
    if erro:
        # Host inalcançável não produz relatório: produz mensagem e código 2, que
        # nunca pode ser confundido com o 0 de host conforme.
        print("ERRO: {} — {}".format(args.host, depurar(erro, args.key)), file=sys.stderr)
        return SAIDA_INALCANCAVEL

    inv = montar_inventario(blocos)
    conformidade = avaliar(inv, baseline)
    relatorio = {
        "host": {
            "endereco": args.host,
            "hostname": blocos["HOSTNAME"],
            "coletado_em": datetime.datetime.now(datetime.timezone.utc)
                           .strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "inventario": inv,
        "conformidade": conformidade,
        "resumo": resumir(conformidade),
    }

    if args.formato in ("json", "ambos"):
        print(json.dumps(relatorio, indent=2, ensure_ascii=False))
    if args.formato == "ambos":
        print()
    if args.formato in ("markdown", "ambos"):
        print(render_markdown(relatorio, baseline.get("versao", "?")))

    if relatorio["resumo"]["desvio"]:
        return SAIDA_DESVIO
    if args.strict and relatorio["resumo"]["nao_verificado"]:
        return SAIDA_DESVIO
    return SAIDA_CONFORME


if __name__ == "__main__":
    sys.exit(main())
