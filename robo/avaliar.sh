#!/usr/bin/env bash
# Avaliação de evidência do ABE com o Claude Sonnet mais atual (apelido "sonnet" do Claude Code).
#
# Uso: avaliar.sh PASTA_DE_ENTRADA
#   PASTA_DE_ENTRADA/afirmacoes.json  (sem os selos atuais, para a avaliação ser às cegas)
#   PASTA_DE_ENTRADA/textos/<id-da-fonte>.txt
# O Claude roda como o usuário "agent", sem Bash e sem rede: só lê e grava na pasta do trabalho.
set -euo pipefail

BASE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
ENTRADA="$(cd "$1" && pwd)"
CLAUDE_BIN=/home/agent/.local/bin/claude
MODELO=sonnet
STAMP="$(date +%Y%m%d-%H%M%S)"
JOB="/home/agent/work/abe-$STAMP-$$"
SAIDA="${ABE_SAIDA:-$HOME/.hermes/logs/abe}/$STAMP-$$"
mkdir -p "$SAIDA"

# só roda com o login da assinatura Claude; nunca com chave de API (que seria cobrada à parte)
sudo -n -u agent -H "$CLAUDE_BIN" auth status | python3 -c '
import json, sys
d = json.load(sys.stdin)
if d.get("authMethod") != "claude.ai" or not d.get("subscriptionType"):
    sys.exit("o Claude Code nao esta logado pela assinatura; avaliacao cancelada")
print("assinatura Claude:", d["subscriptionType"])'

sudo -n mkdir -p "$JOB/.claude/skills"
sudo -n cp -r "$BASE/skills/avaliar-evidencia" "$JOB/.claude/skills/"
sudo -n cp -r "$ENTRADA/textos" "$ENTRADA/afirmacoes.json" "$JOB/"
[ -f "$ENTRADA/correcoes.md" ] && sudo -n cp "$ENTRADA/correcoes.md" "$JOB/"
sudo -n chown -R agent:agent "$JOB"

PROMPT='Use a skill avaliar-evidencia (.claude/skills/avaliar-evidencia/SKILL.md; leia também references/ferramentas.md).
Avalie TODAS as afirmações de afirmacoes.json usando os textos em textos/<id-da-fonte>.txt indicados em cada uma.
Leia cada texto por inteiro, em partes se precisar. Grave a saída em resultado.json, como a skill descreve.'

sudo -n -u agent -H bash -c "unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN && cd '$JOB' && timeout ${ABE_TIMEOUT:-2400} $CLAUDE_BIN -p \"\$0\" --model $MODELO \
  --permission-mode acceptEdits --allowedTools 'Read Write Edit Glob Grep Skill' --disallowedTools 'Bash WebFetch WebSearch' \
  --max-turns ${ABE_MAX_TURNS:-80} --output-format json" "$PROMPT" > "$SAIDA/execucao.json"

mkdir -p "$SAIDA/textos"
cp "$ENTRADA"/textos/*.txt "$SAIDA/textos/"
cp "$ENTRADA/afirmacoes.json" "$SAIDA/"
sudo -n -u agent cat "$JOB/resultado.json" > "$SAIDA/resultado.json"

# registra qual modelo realmente rodou e recusa se não for Sonnet
python3 - "$SAIDA" <<'PY'
import json, sys
d = json.load(open(sys.argv[1] + '/execucao.json'))
modelos = list(d.get('modelUsage', {}))
json.dump({'modelos': modelos, 'turnos': d.get('num_turns')}, open(sys.argv[1] + '/modelo.json', 'w'))
if not any('sonnet' in m for m in modelos):
    sys.exit(f'modelo inesperado: {modelos}')
print('modelo:', ', '.join(modelos))
PY

python3 "$BASE/selo.py" "$SAIDA"
echo "saida: $SAIDA"
