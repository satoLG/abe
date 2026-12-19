# Acervo local

Registros e resumos de tudo sobre autismo no PubMed desde 2016, mais o texto completo do que é de **acesso aberto** no PMC. Não usa modelo de linguagem. O banco (`acervo.db`, SQLite) fica fora do repositório.

- `python3 acervo.py ciclo` faz o que estiver pendente: resumos mês a mês, textos (diretrizes, revisões e ensaios primeiro) e, uma vez por semana, o que entrou ou mudou. Pensado para o cron, a cada 30 minutos, com `flock -n`.
- Trabalho pesado só na janela que o NCBI pede: fim de semana, ou 21h às 5h no horário do leste dos EUA. Enquanto o pesquisador roda, o acervo espera.
- Pode cair no meio: continua de onde parou. Texto com erro é tentado até três vezes. Para com menos de 20 GB livres ou 20 falhas seguidas.
- `situacao` mostra o placar; compare "registros guardados" com a contagem do PubMed. `buscar "palavras"` procura em títulos e resumos.
- Texto fechado fica só com o resumo. Os textos são para leitura local; republicar depende da licença de cada artigo.

## Temas
- `python3 acervo.py temas` marca o tema de cada estudo (diagnóstico, prevalência, genética, ambiente, rastreamento, intervenção, medicamentos, saúde, adultos, gênero, neurodiversidade, Brasil, criança) e uma marca `int:<id>` para cada busca de `robo/buscas.json`. Regras fixas em `temas.py`: termos MeSH e palavras do título e do resumo, sem modelo de linguagem. O `ciclo` marca sozinho o que entrar. `--refazer` marca tudo de novo (por exemplo depois de mudar as regras).
- `python3 acervo.py mapa --saida mapa.json` grava a contagem por tema, ano e tipo, e as revisões mais recentes de cada tema. É a base para o mapa de conhecimento, controvérsias e evolução dos conceitos.
- `robo/rodada.py semanal --fonte acervo` usa as marcas `int:` para achar candidatos de cada pergunta, preferindo os que já têm texto guardado.

Testes: `python robo/testes/acervo_test.py`.
