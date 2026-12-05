# Acervo local

Registros e resumos de tudo sobre autismo no PubMed desde 2016, mais o texto completo do que é de **acesso aberto** no PMC. Não usa modelo de linguagem. O banco (`acervo.db`, SQLite) fica fora do repositório.

- `python3 acervo.py ciclo` faz o que estiver pendente: resumos mês a mês, textos (diretrizes, revisões e ensaios primeiro) e, uma vez por semana, o que entrou ou mudou. Pensado para o cron, a cada 30 minutos, com `flock -n`.
- Trabalho pesado só na janela que o NCBI pede: fim de semana, ou 21h às 5h no horário do leste dos EUA. Enquanto o pesquisador roda, o acervo espera.
- Pode cair no meio: continua de onde parou. Texto com erro é tentado até três vezes. Para com menos de 20 GB livres ou 20 falhas seguidas.
- `situacao` mostra o placar; compare "registros guardados" com a contagem do PubMed. `buscar "palavras"` procura em títulos e resumos.
- Texto fechado fica só com o resumo. Os textos são para leitura local; republicar depende da licença de cada artigo.

Testes: `python robo/testes/acervo_test.py`.
