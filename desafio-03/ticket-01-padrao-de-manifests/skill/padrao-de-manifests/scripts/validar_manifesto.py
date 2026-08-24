#!/usr/bin/env python3
"""Confere manifests contra o Padrão de Manifests da Metacortex.

Cobre só o que é mecânico e específico da casa. As regras 2.1, 3.1, 3.2 e 3.6
ficam de fora de propósito: `trivy config` já as cobre integralmente e
reimplementar seria manter duas versões da mesma verificação.

    python3 validar_manifesto.py manifests/            # diretório
    python3 validar_manifesto.py deployment.yaml       # arquivo
    python3 validar_manifesto.py - < manifesto.yaml    # stdin

Saída: ERRO para regra obrigatória ou proibida, AVISO para recomendada.
Códigos de retorno: 0 sem erro, 1 com erro, 2 entrada inválida.
"""
import pathlib
import re
import sys

try:
    import yaml
except ImportError:
    print("INDISPONIVEL: PyYAML não instalado. Instale com: pip install pyyaml")
    sys.exit(2)

# --- constantes do padrão -------------------------------------------------
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")                 # regra 1.1
AMBIENTES = ("dev", "stg", "prod")                              # regra 1.2
NAMESPACE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*-(dev|stg|prod)$")
ROTULOS = (                                                     # regra 1.3
    "app.kubernetes.io/name",
    "app.kubernetes.io/instance",
    "app.kubernetes.io/part-of",
    "app.kubernetes.io/managed-by",
)
MANAGED_BY = ("platform", "argocd", "helm")                     # regra 1.3
REGISTRY = "registry.metacortex.io/"                            # regra 3.7
NOMES_GENERICOS = ("app", "main", "container", "server")        # regra 1.6
REPLICAS_MIN_PROD = 2                                           # regra 2.3

WORKLOADS = ("Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "ReplicaSet")
# Só Deployment/StatefulSet/DaemonSet/ReplicaSet têm selector.matchLabels;
# Job e CronJob geram o seletor sozinhos.
COM_SELETOR = ("Deployment", "StatefulSet", "DaemonSet", "ReplicaSet")

# regra 3.3 — heurística de segredo em texto puro
CHAVE_SENSIVEL = re.compile(r"(pass|senha|secret|token|api[-_]?key|credential|private)", re.I)
URL_COM_SENHA = re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:]+:[^/\s@]+@", re.I)

erros, avisos = [], []


def erro(onde, regra, msg):
    erros.append("ERRO  {:<4} {} — {}".format(regra, onde, msg))


def aviso(onde, regra, msg):
    avisos.append("AVISO {:<4} {} — {}".format(regra, onde, msg))


def template_do_pod(obj):
    """Devolve (metadata, spec) do template do pod, ou (None, None)."""
    spec = obj.get("spec") or {}
    if obj.get("kind") == "CronJob":
        spec = ((spec.get("jobTemplate") or {}).get("spec")) or {}
    tpl = spec.get("template") or {}
    if not tpl:
        return None, None
    return (tpl.get("metadata") or {}), (tpl.get("spec") or {})


def ambiente_do_namespace(ns):
    m = NAMESPACE.match(ns or "")
    return m.group(2) if m else None


def checa_identidade(onde, obj):
    md = obj.get("metadata") or {}
    nome = md.get("name", "")
    if not KEBAB.match(str(nome)):
        erro(onde, "1.1", "nome '{}' não está em kebab-case".format(nome))

    ns = nome if obj.get("kind") == "Namespace" else md.get("namespace")
    if not ns:
        aviso(onde, "1.2", "sem namespace declarado; o Construct não cria namespace implícito")
    elif not NAMESPACE.match(str(ns)):
        erro(onde, "1.2", "namespace '{}' fora de <cliente>-<ambiente> (ambientes: {})"
             .format(ns, ", ".join(AMBIENTES)))

    labels = md.get("labels") or {}
    faltando = [r for r in ROTULOS if r not in labels]
    if faltando:
        erro(onde, "1.3", "faltam os rótulos: {}".format(", ".join(faltando)))
    mb = labels.get("app.kubernetes.io/managed-by")
    if mb and mb not in MANAGED_BY:
        erro(onde, "1.3", "managed-by '{}' fora de {}".format(mb, ", ".join(MANAGED_BY)))

    if not (md.get("annotations") or {}).get("metacortex.io/owner"):
        aviso(onde, "1.5", "sem anotação metacortex.io/owner")


def checa_container(onde, c):
    nome = c.get("name", "?")
    alvo = "{} [container {}]".format(onde, nome)

    if nome in NOMES_GENERICOS:
        aviso(alvo, "1.6", "nome genérico; use o nome do componente (api, worker, scheduler)")

    img = str(c.get("image", ""))
    if not img.startswith(REGISTRY):
        erro(alvo, "3.7", "imagem '{}' fora de {} — imagem pública entra pelo Loom"
             .format(img, REGISTRY))

    # 2.2 só a existência; se a probe aponta para endpoint que a aplicação expõe
    # é decisão de quem lê o projeto, não do script.
    for probe in ("readinessProbe", "livenessProbe"):
        if probe not in c:
            erro(alvo, "2.2", "sem {}".format(probe))
    r, l = c.get("readinessProbe"), c.get("livenessProbe")
    if r and l and r == l:
        aviso(alvo, "2.2", "readiness e liveness idênticas; se o endpoint checa banco, "
                           "banco lento vira reinício em massa")

    for e in c.get("env") or []:
        if not isinstance(e, dict) or "value" not in e:
            continue
        valor = str(e.get("value", ""))
        if CHAVE_SENSIVEL.search(str(e.get("name", ""))) or URL_COM_SENHA.search(valor):
            erro(alvo, "3.3", "env '{}' com valor em texto puro; use valueFrom.secretKeyRef"
                 .format(e.get("name")))


def checa_workload(onde, obj, indice):
    md_pod, spec_pod = template_do_pod(obj)
    if spec_pod is None:
        return

    ns = (obj.get("metadata") or {}).get("namespace")
    env = ambiente_do_namespace(ns)
    labels_pod = (md_pod or {}).get("labels") or {}

    faltando = [r for r in ROTULOS if r not in labels_pod]
    if faltando:
        erro(onde, "1.3", "template do pod sem os rótulos: {}".format(", ".join(faltando)))

    # 1.4 — o erro mais comum do parque.
    if obj.get("kind") in COM_SELETOR:
        sel = ((obj.get("spec") or {}).get("selector") or {}).get("matchLabels") or {}
        if not sel:
            erro(onde, "1.4", "sem spec.selector.matchLabels")
        for k, v in sel.items():
            if labels_pod.get(k) != v:
                erro(onde, "1.4", "seletor {}={} não casa com o rótulo do pod ({})"
                     .format(k, v, labels_pod.get(k, "ausente")))

    if obj.get("kind") == "Deployment" and env == "prod":
        replicas = (obj.get("spec") or {}).get("replicas", 1)
        if not isinstance(replicas, int) or replicas < REPLICAS_MIN_PROD:
            erro(onde, "2.3", "replicas={} em prod; mínimo {}"
                 .format(replicas, REPLICAS_MIN_PROD))
        st = (obj.get("spec") or {}).get("strategy") or {}
        ru = st.get("rollingUpdate") or {}
        if st.get("type") != "RollingUpdate" or str(ru.get("maxUnavailable")) != "0":
            erro(onde, "2.4", "prod exige RollingUpdate com maxUnavailable: 0")
        nome = (obj.get("metadata") or {}).get("name")
        if isinstance(replicas, int) and replicas > 1 and (ns, nome) not in indice["pdb"]:
            aviso(onde, "2.5", "prod com {} réplicas e sem PodDisruptionBudget".format(replicas))

    sa = spec_pod.get("serviceAccountName")
    if not sa or sa == "default":
        aviso(onde, "3.5", "usa a ServiceAccount default do namespace")
    automount = spec_pod.get("automountServiceAccountToken")
    if automount is None:
        automount = indice["sa"].get((ns, sa))
    if automount is not False:
        erro(onde, "3.4", "sem automountServiceAccountToken: false no pod nem na ServiceAccount")

    for c in (spec_pod.get("initContainers") or []) + (spec_pod.get("containers") or []):
        if isinstance(c, dict):
            checa_container(onde, c)


def checa_service(onde, obj, indice):
    spec = obj.get("spec") or {}
    if spec.get("type") == "ExternalName":
        return
    sel = spec.get("selector") or {}
    ns = (obj.get("metadata") or {}).get("namespace")
    if not sel:
        erro(onde, "1.4", "Service sem seletor")
        return
    candidatos = indice["pods"].get(ns, [])
    if not candidatos:
        aviso(onde, "1.4", "nenhum workload deste namespace na entrada; "
                           "seletor não pôde ser cruzado")
        return
    if not any(all(l.get(k) == v for k, v in sel.items()) for l in candidatos):
        erro(onde, "1.4", "nenhum pod da entrada casa com o seletor {} — "
                          "o Service sobe sem Endpoints e não entrega tráfego".format(dict(sel)))


def checa_configmap(onde, obj):
    for k, v in (obj.get("data") or {}).items():
        if CHAVE_SENSIVEL.search(str(k)) or URL_COM_SENHA.search(str(v)):
            erro(onde, "3.3", "chave '{}' parece sensível; ConfigMap não guarda segredo"
                 .format(k))


def carrega(alvos):
    """Lê os manifests. Devolve (docs, problemas_de_leitura)."""
    docs, problemas = [], []
    fontes = []
    for alvo in alvos:
        if alvo == "-":
            fontes.append(("<stdin>", sys.stdin.read()))
            continue
        p = pathlib.Path(alvo)
        if not p.exists():
            problemas.append("INDISPONIVEL: '{}' não existe".format(alvo))
            continue
        arquivos = sorted(list(p.rglob("*.yaml")) + list(p.rglob("*.yml"))) if p.is_dir() else [p]
        if not arquivos:
            problemas.append("INDISPONIVEL: nenhum .yaml ou .yml em '{}'".format(alvo))
        for arq in arquivos:
            try:
                fontes.append((str(arq), arq.read_text(encoding="utf-8")))
            except OSError as e:
                problemas.append("INDISPONIVEL: não consegui ler '{}': {}".format(arq, e))

    for nome, texto in fontes:
        try:
            carregados = list(yaml.safe_load_all(texto))
        except yaml.YAMLError as e:
            linha = getattr(getattr(e, "problem_mark", None), "line", None)
            onde = " (linha {})".format(linha + 1) if linha is not None else ""
            problemas.append("INVALIDO: '{}' não é YAML válido{}".format(nome, onde))
            continue
        for obj in carregados:
            if isinstance(obj, dict) and obj.get("kind"):
                docs.append((nome, obj))
            elif obj is not None:
                problemas.append("IGNORADO: documento sem 'kind' em '{}'".format(nome))
    return docs, problemas


def main(argv):
    alvos = argv or ["manifests"]
    docs, problemas = carrega(alvos)

    for p in problemas:
        print(p)
    if not docs:
        print("\nNenhum objeto Kubernetes para conferir.")
        return 2

    indice = {"pods": {}, "pdb": set(), "sa": {}}
    for _, obj in docs:
        ns = (obj.get("metadata") or {}).get("namespace")
        kind = obj.get("kind")
        if kind in WORKLOADS:
            md_pod, _ = template_do_pod(obj)
            if md_pod:
                indice["pods"].setdefault(ns, []).append(md_pod.get("labels") or {})
        elif kind == "PodDisruptionBudget":
            sel = ((obj.get("spec") or {}).get("selector") or {}).get("matchLabels") or {}
            # O PDB casa com o workload pelo rótulo de componente, não pelo nome
            # do objeto: os dois podem divergir sem quebrar nada.
            indice["pdb"].add((ns, sel.get("app.kubernetes.io/name")))
        elif kind == "ServiceAccount":
            indice["sa"][(ns, (obj.get("metadata") or {}).get("name"))] = \
                obj.get("automountServiceAccountToken")

    for arq, obj in docs:
        onde = "{}:{}/{}".format(arq, obj.get("kind"),
                                 (obj.get("metadata") or {}).get("name"))
        checa_identidade(onde, obj)
        kind = obj.get("kind")
        if kind in WORKLOADS:
            checa_workload(onde, obj, indice)
        elif kind == "Service":
            checa_service(onde, obj, indice)
        elif kind == "ConfigMap":
            checa_configmap(onde, obj)

    for linha in erros + avisos:
        print(linha)

    print("\n{} objeto(s) — {} erro(s), {} aviso(s)".format(len(docs), len(erros), len(avisos)))
    print("Não conferido aqui (é do `trivy config`): 2.1 resources, 3.1 tag, "
          "3.2 securityContext, 3.6 host/privileged.")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
