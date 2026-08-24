---
name: padrao-de-manifests
description: Escrever ou conferir manifests de Kubernetes segundo o Padrão de Manifests da Metacortex — nomenclatura, rótulos, seletor, resiliência e segurança. Use ao criar Deployment/Service/ConfigMap para um cliente do parque, ao revisar um YAML antes de subir, ou quando perguntarem se um manifesto está no padrão da casa. Não use para diagnosticar workload que já está rodando no cluster.
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
---

# Padrão de manifests da Metacortex

Duas ferramentas, sem sobreposição: o script cobre as 15 regras da casa, o Trivy
cobre 4 regras do Bloco 3. Rode as duas, sempre, nos dois modos.

```bash
python3 scripts/validar_manifesto.py CAMINHO   # 1.x, 2.2-2.5, 3.3, 3.4, 3.5, 3.7
trivy config DIRETORIO                          # 2.1, 3.1, 3.2, 3.6
```

Confira `trivy --version` antes; se faltar, instale por
https://trivy.dev/latest/getting-started/installation/ e siga só com o script,
avisando quais regras ficaram sem conferência.

Ignore KSV-0125 quando a imagem for `registry.metacortex.io`: é o registry do
parque, e a lista de registries confiáveis do Trivy não o conhece.

## O que nenhuma das duas sabe

Porta, endpoint de probe, valor de `resources` e destino do segredo saem da
aplicação, não do YAML. Abra o projeto antes de responder qualquer uma delas:
`references/regras-que-exigem-ler-o-projeto.md`.

## Modo

- Escrever manifesto novo → `references/escrever-manifesto-novo.md`
- Conferir manifesto existente → `references/conferir-manifesto-existente.md`

O padrão completo, quando precisar citar a regra na íntegra, está em
`references/padrao-completo.md`.
