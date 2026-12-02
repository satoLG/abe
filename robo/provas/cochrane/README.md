# Prova cega contra gabarito Cochrane

20 perguntas de 5 revisões Cochrane. O avaliador recebe o texto sem resumo, tabelas Summary of findings,
discussão, conclusões e menções ao grau de certeza (`apagar_pistas.py`). O gabarito é o GRADE publicado.

## Rodada 2026-12-02 (Claude Sonnet 5.5, skill `avaliar-evidencia`)

| Medida | Resultado |
|---|---|
| Certeza idêntica | 8/20 |
| Certeza com diferença de até um nível | 18/20 |
| Avaliador mais severo / mais generoso | 12 / 0 |
| Mesma direção | 18/20 |
| Mesmo selo | 16/20 (responder sempre "Sem evidência suficiente" daria 15/20) |
| Trechos citados encontrados no texto | 83/83 |

Dos 3 itens que o gabarito tornaria "Consolidado", o avaliador não deu o selo a nenhum.

## Limites
- O modelo pode ter visto essas revisões no treinamento: o texto é cego, a memória do modelo não.
- Retirar as tabelas de resumo também retira alguns números (no item q15, a margem de erro).
- A direção do gabarito foi derivada por nós da margem de erro publicada.
- Nenhum item com certeza alta. Amostra pequena, uma única rodada (sem medir variação entre rodadas).
- Não ajustar a skill olhando só este conjunto; separar um conjunto guardado antes.
