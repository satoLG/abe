# ABE — Autismo Baseado em Evidências

Projeto para reunir, classificar e explicar o que a ciência atual sabe sobre cuidados em autismo, por faixa etária, em linguagem útil para pais, professores e cuidadores. Ponto de partida: intervenção precoce (0–5 anos).

## Princípios (inegociáveis)
1. **Citação verificável.** Nenhuma afirmação sem fonte do catálogo. Sem fonte: "não há base no acervo".
2. **Graduação de evidência.** Toda fonte tem nível (ver `catalogo/SCHEMA.md`). O agente diz se algo é consenso, controverso ou lacuna.
3. **Mostrar os dois lados.** Em temas controversos (ex.: ABA vs. abordagens naturalistas/desenvolvimentais, intensidade de horas), apresentar evidência a favor, contra e incerteza.
4. **Não é aconselhamento clínico.** Explica evidência e ajuda a formular perguntas para a equipe. Não prescreve tratamento.
5. **Honestidade sobre verificação.** Cada fonte tem `status_verificacao`. Só `texto_lido` autoriza resumir resultados em detalhe.
6. **Vozes autistas e familiares** entram no corpus (prioridades de pesquisa, perspectivas), não só estudos clínicos.
7. **Privacidade.** Nenhum dado pessoal ou clínico de qualquer pessoa entra no corpus.

## Fases
| Fase | Entrega | Estado |
|---|---|---|
| 1 | Catálogo de fontes + esquema | **iniciado** (`catalogo/fontes.json`, 40 entradas) |
| 2 | Verificação: ler texto completo de cada fonte, preencher resumo e limitações | em andamento (9 lidas) |
| 3 | Manual em camadas (pais / professores / profissionais) sobre o catálogo | pendente |
| 4 | Ingestão (Europe PMC / PubMed OA) + RAG + agente com citações | pendente |
| 5 | Evals: perguntas com gabarito, medir alucinação, citação correta, recusa | pendente |

## Estrutura
- `index.html` — site estático que lê o catálogo (sem build, sem banco)
- `evidencias.html` — síntese por afirmação, com selo (lê `catalogo/afirmacoes.json`)
- `mapa.html` — mapa da pesquisa de 2016 a 2026: consenso, debates, o que mudou e linha do tempo (lê `catalogo/mapa.json`)
- `metodo.html` — critérios de certeza das afirmações
- `selos.svg`, `selos.js` — medalhas dos selos
- `catalogo/SCHEMA.md` — campos e níveis de evidência
- `catalogo/fontes.json` — fontes semente
- `PROXIMOS-PASSOS.md` — verificação, lacunas, fases seguintes

## Créditos
- Botão sol/lua adaptado de [argyleink/gui-challenges](https://github.com/argyleink/gui-challenges/tree/main/theme-switch), licença Apache-2.0 (SVG e animação modificados).
