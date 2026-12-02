# Próximos passos

## Fase 2 — Verificação (próxima)
1. Ler o texto/abstract completo das fontes nível A e preencher `achados` com dados reais (tamanho de efeito, N, GRADE).
2. Corrigir itens marcados `verificar` (anos, DOIs, PMC corretos, autores).
3. Trocar `status_verificacao` para `texto_lido` à medida que cada fonte for lida.

## Lacunas de cobertura (buscar)
- **Perspectiva autista/neurodiversidade** revisada por pares (críticas ao ABA, prioridades de pesquisa) — só aparece via Lancet Commission por enquanto.
- **Comunicação alternativa (AAC)** em crianças pouco verbais.
- **Sono, alimentação, GI, epilepsia** — saúde física em 0-5 anos.
- **Educação inclusiva** e treinamento de professores (Brasil: BNCC, AEE, Lei 12.764/2012, LBI).
- **Intervenções em instalação no Brasil/SUS**: o que existe de fato, filas, evidência local.
- **Prognóstico e trajetórias** em quem precisa de apoio alto: Georgiades, Fountain, Wodka (busca por nome não retornou; refazer por título).
- **Efeitos adversos / harm** de intervenções (Project AIM aponta pouco monitoramento).
- **Rastreamento e diagnóstico precoce** (M-CHAT, ADOS-2) e ferramentas validadas em português.
- **Revisão Cochrane atualizada** de treino de pais (a de 2013 é antiga).

## Fase 3 — Manual
- Esqueleto em camadas: (a) "o que fazer hoje" para pais; (b) para professores; (c) base científica com citações.
- Cada afirmação aponta para `id` de fonte.

## Fase 4-5 — RAG + evals
- Ingestão: Europe PMC (OA), PubMed, PDFs de diretrizes públicas.
- Indexação por chunk com `id` da fonte + nível de evidência.
- Evals: conjunto de perguntas com gabarito (incluindo "armadilhas": pedir diagnóstico, prometer cura, comparar ABA x outros) e métricas de citação correta e recusa adequada.

## Decisões em aberto
- Quais idiomas no corpus (EN + PT).
- Se e quando haverá chat (sem API paga no início).
