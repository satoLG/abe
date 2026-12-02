# Pesquisador do ABE

- `skills/avaliar-evidencia/` — método de avaliação (RoB 2, ROBINS-I, AMSTAR 2, GRADE).
- `selo.py` — calcula o selo por regra fixa e confere os trechos citados.
- `avaliar.sh` — roda a avaliação com o Claude Sonnet mais atual (apelido `sonnet`), sem Bash e sem rede.
- `perfil/SOUL.md` — instruções do perfil `pesquisador`.

Regra do selo:

| Direção e certeza | Selo |
|---|---|
| discordância entre estudos de qualidade | Em debate |
| favorável, alta ou moderada | Consolidado |
| favorável, baixa | Promissor |
| contra, alta ou moderada | Evidência contra |
| resto, com consenso de diretriz | Consenso de especialistas |
| resto | Sem evidência suficiente |

Esta pasta fica fora do site (`.vercelignore`). Não há agendamento ainda.
