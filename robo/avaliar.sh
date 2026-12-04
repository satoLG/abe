#!/usr/bin/env bash
# Avaliação de evidência do ABE com o Claude Sonnet mais atual (apelido "sonnet" do Claude Code).
#
# Uso: avaliar.sh PASTA_DE_ENTRADA [avaliar|planejar|selecionar]
#   planejar: PASTA_DE_ENTRADA/pedido.json vira perguntas e consultas (skill planejar-tema)
#   PASTA_DE_ENTRADA/afirmacoes.json  (sem os selos atuais, para a avaliação ser às cegas)
#   PASTA_DE_ENTRADA/textos/<id-da-fonte>.txt
# O Claude roda como o usuário "agent", sem Bash e sem rede: só lê e grava na pasta do trabalho.
set -euo pipefail

BASE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
ENTRADA="$(cd "$1" && pwd)"
TAREFA="${2:-avaliar}"
case "$TAREFA" in
  avaliar) SKILL=avaliar-evidencia ;;
  planejar) SKILL=planejar-tema ;;
  selecionar) SKILL=selecionar-estudos ;;
  *) echo "tarefa desconhecida: $TAREFA" >&2; exit 2 ;;
esac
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
sudo -n cp -r "$BASE/skills/$SKILL" "$JOB/.claude/skills/"
sudo -n cp -r "$ENTRADA/." "$JOB/"
sudo -n chown -R agent:agent "$JOB"

if [ "$TAREFA" = selecionar ]; then
  PROMPT='Use a skill selecionar-estudos (.claude/skills/selecionar-estudos/SKILL.md). Leia pedido.json por inteiro, em partes se precisar, e grave a saída em resultado.json, como a skill descreve.'
elif [ "$TAREFA" = planejar ]; then
  PROMPT='Use a skill planejar-tema (.claude/skills/planejar-tema/SKILL.md). Leia pedido.json e grave a saída em resultado.json, como a skill descreve.'
else
  PROMPT='Use a skill avaliar-evidencia (.claude/skills/avaliar-evidencia/SKILL.md; leia também references/ferramentas.md).
Avalie TODAS as afirmações de afirmacoes.json usando os textos em textos/<id-da-fonte>.txt indicados em cada uma.
Leia cada texto por inteiro, em partes se precisar. Grave a saída em resultado.json, como a skill descreve.'
fi

sudo -n -u agent -H bash -c "unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN && cd '$JOB' && timeout ${ABE_TIMEOUT:-2400} $CLAUDE_BIN -p \"\$0\" --model $MODELO \
  --permission-mode acceptEdits --allowedTools 'Read Write Edit Glob Grep Skill' --disallowedTools 'Bash WebFetch WebSearch' \
  --max-turns ${ABE_MAX_TURNS:-80} --output-format json" "$PROMPT" > "$SAIDA/execucao.json"

cp -r "$ENTRADA/." "$SAIDA/"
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

if [ "$TAREFA" = avaliar ]; then python3 "$BASE/selo.py" "$SAIDA"; fi
echo "saida: $SAIDA"
