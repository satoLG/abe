# Pesquisador do ABE

Pasta fora do site (`.vercelignore`).

## Peças
- `rodada.py` — rodada semanal (erratas, retratações, estudos novos) e revisão de propostas rejeitadas. Só abre propostas (pull requests `proposta/…`).
- `buscas.json` — consultas no PubMed e as perguntas que cada uma pode afetar.
- `pubmed.py`, `aplicar.py` — leitura da API do NCBI e aplicação da avaliação ao catálogo.
- `acervo/` — banco local com tudo sobre autismo no PubMed desde 2016 (`acervo.py`) e a marcação de tema de cada estudo por regras fixas (`temas.py`). `rodada.py semanal --fonte acervo` escolhe os estudos nesse banco, de 2016 em diante, em vez de só nos últimos 120 dias do PubMed. O padrão continua `--fonte pubmed`.
- `publicacoes.py` — monta o histórico público (`catalogo/publicacoes.json`, página `historico.html`). Cada proposta leva a própria entrada; só vai ao ar se aprovada. Mudança feita à mão no catálogo também precisa acrescentar a entrada.
- `skills/avaliar-evidencia/` — método de avaliação (RoB 2, ROBINS-I, AMSTAR 2, GRADE).
- `selo.py` — calcula o selo por regra fixa e confere os trechos citados.
- `avaliar.sh` — roda a avaliação com o Claude Sonnet mais atual (apelido `sonnet`) pela assinatura, sem Bash e sem rede.
- `correcoes.md` — comentários de rejeição, lidos nas avaliações seguintes (criado na primeira rejeição).
- `provas/cochrane/` — prova cega do avaliador.
- `testes/` — `node --test robo/testes/admin.test.mjs`, `python robo/testes/rodada_test.py`, `node robo/testes/servidor.mjs` (tela com GitHub de mentira).

## Temas pedidos
`rodada.py temas` atende pedidos feitos na tela de admin (issues com marca). A skill `skills/planejar-tema/` vira o pedido em perguntas de sim ou não e consultas; a skill `skills/selecionar-estudos/` escolhe pelos resumos; entram até 3 perguntas e 3 textos por pergunta, sem limite de data, aceitando estudo observacional. Estudo sem texto aberto entra se houver `pmid-<número>.txt` (PDF convertido) na pasta de textos. Cada pedido roda uma vez só; se falhar, precisa ser reenviado. Sem pedido, não chama o Claude. A chave da tela e a do notebook precisam da permissão Issues.

## Fluxo
1. O pesquisador abre uma proposta.
2. Em `/admin`, o responsável aprova (junta na `main`, o site publica) ou rejeita com comentário.
3. A checagem diária lê a rejeição, reavalia com o comentário e abre nova proposta.

A tela só aprova mudanças no catálogo, nas avaliações e nas correções; nunca no código.

## Regra do selo

| Direção e certeza | Selo |
|---|---|
| discordância entre estudos de qualidade | Em debate |
| favorável, alta ou moderada | Consolidado |
| favorável, baixa | Promissor |
| contra, alta ou moderada | Evidência contra |
| resto, com consenso de diretriz | Consenso de especialistas |
| resto | Sem evidência suficiente |

## Limites
- Só lê estudos com texto completo entregue pela API do PMC; o resto entra como pendência de PDF.
- No máximo 2 estudos novos e 6 perguntas por rodada.
- Busca não é revisão sistemática: pode deixar estudo de fora.
