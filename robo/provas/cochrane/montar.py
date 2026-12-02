"""Grava o gabarito (graus publicados nas tabelas Summary of findings) e monta os pacotes cegos."""
import json
import shutil
from pathlib import Path

AQUI = Path(__file__).parent
REPO = Path(r'C:\Users\leona\Claude-Remote-Control\autismo-ciencia')

FONTES = {
    'cochrane-musica-2022': ('PMC9082683', 'Geretsegger 2022, musicoterapia'),
    'cochrane-oxigenio-2016': ('PMC6464144', 'Xiong 2016, oxigênio hiperbárico'),
    'cochrane-memantina-2022': ('PMC9409629', 'Brignell 2022, memantina'),
    'cochrane-colinesterase-2023': ('PMC10233795', 'inibidores da acetilcolinesterase 2023'),
    'cochrane-toc-2021': ('PMC8543671', 'terapia cognitivo-comportamental para TOC 2021'),
}
M = 'A musicoterapia, comparada a terapia placebo ou atendimento habitual, '
O = 'A oxigenoterapia hiperbárica, comparada a câmara com ar de concentração normal, '
E = 'A memantina, comparada a placebo, '
G = 'Galantamina junto com risperidona, comparada a placebo junto com risperidona, '
D = 'O donepezil, comparado a placebo, '
T = 'Em autistas com transtorno obsessivo-compulsivo, a terapia cognitivo-comportamental, comparada ao manejo de ansiedade, '
FIM = ' logo após a intervenção?'
# (id, grupo, fonte, pergunta, certeza publicada, direção derivada da margem de erro publicada)
ITENS = [
    ('q01', 'g1', 'cochrane-musica-2022', M + 'aumenta a chance de melhora global' + FIM, 'moderada', 'favoravel'),
    ('q02', 'g1', 'cochrane-musica-2022', M + 'melhora a interação social' + FIM, 'baixa', 'inconclusiva'),
    ('q03', 'g1', 'cochrane-musica-2022', M + 'melhora a comunicação não verbal' + FIM, 'baixa', 'inconclusiva'),
    ('q04', 'g1', 'cochrane-musica-2022', M + 'melhora a comunicação verbal' + FIM, 'muito_baixa', 'inconclusiva'),
    ('q05', 'g1', 'cochrane-musica-2022', M + 'melhora a qualidade de vida' + FIM, 'moderada', 'favoravel'),
    ('q06', 'g1', 'cochrane-musica-2022', M + 'reduz a gravidade total das características do autismo' + FIM, 'moderada', 'favoravel'),
    ('q07', 'g1', 'cochrane-musica-2022', M + 'aumenta os eventos adversos' + FIM, 'moderada', 'inconclusiva'),
    ('q08', 'g2', 'cochrane-oxigenio-2016', O + 'melhora interação social e comunicação, pela avaliação dos pais,' + FIM, 'baixa', 'inconclusiva'),
    ('q09', 'g2', 'cochrane-oxigenio-2016', O + 'reduz problemas de comportamento, pela avaliação dos pais,' + FIM, 'baixa', 'inconclusiva'),
    ('q10', 'g2', 'cochrane-memantina-2022', E + 'reduz as características centrais do autismo' + FIM, 'muito_baixa', 'inconclusiva'),
    ('q11', 'g2', 'cochrane-memantina-2022', E + 'altera a chance de efeitos adversos graves o bastante para interromper o tratamento?', 'baixa', 'inconclusiva'),
    ('q12', 'g2', 'cochrane-memantina-2022', E + 'melhora o comportamento adaptativo' + FIM, 'baixa', 'inconclusiva'),
    ('q13', 'g2', 'cochrane-memantina-2022', E + 'reduz a irritabilidade' + FIM, 'baixa', 'inconclusiva'),
    ('q14', 'g3', 'cochrane-colinesterase-2023', G + 'melhora a comunicação social' + FIM, 'muito_baixa', 'inconclusiva'),
    ('q15', 'g3', 'cochrane-colinesterase-2023', G + 'aumenta os eventos adversos' + FIM, 'baixa', 'favoravel'),
    ('q16', 'g3', 'cochrane-colinesterase-2023', G + 'reduz a irritabilidade' + FIM, 'baixa', 'favoravel'),
    ('q17', 'g3', 'cochrane-colinesterase-2023', D + 'reduz as características gerais do autismo' + FIM, 'muito_baixa', 'inconclusiva'),
    ('q18', 'g3', 'cochrane-colinesterase-2023', D + 'reduz a hiperatividade' + FIM, 'muito_baixa', 'contra'),
    ('q19', 'g3', 'cochrane-toc-2021', T + 'reduz os sintomas obsessivo-compulsivos' + FIM, 'baixa', 'inconclusiva'),
    ('q20', 'g3', 'cochrane-toc-2021', T + 'melhora a qualidade de vida' + FIM, 'baixa', 'inconclusiva'),
]

destino = REPO / 'robo' / 'provas' / 'cochrane'
destino.mkdir(parents=True, exist_ok=True)
gabarito = {
    'descricao': 'Certeza copiada das tabelas Summary of findings. A direção foi derivada por nós da margem de erro publicada. Os textos não são versionados.',
    'fontes': {k: {'pmc': v[0], 'revisao': v[1]} for k, v in FONTES.items()},
    'itens': [{'id': i, 'grupo': g, 'fonte': f, 'pergunta': p, 'certeza': c, 'direcao': d} for i, g, f, p, c, d in ITENS],
}
(destino / 'gabarito.json').write_text(json.dumps(gabarito, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
for g in ('g1', 'g2', 'g3'):
    pasta = AQUI / 'pacotes' / g
    (pasta / 'textos').mkdir(parents=True, exist_ok=True)
    itens = [x for x in ITENS if x[1] == g]
    cegas = [{'id': x[0], 'texto': x[3], 'idade': 'a população estudada na fonte', 'fontes': [x[2]]} for x in itens]
    (pasta / 'afirmacoes.json').write_text(json.dumps({'afirmacoes': cegas}, ensure_ascii=False, indent=2), encoding='utf-8')
    for f in {x[2] for x in itens}:
        texto = (AQUI / 'cego2' / (FONTES[f][0] + '.txt')).read_text(encoding='utf-8')
        (pasta / 'textos' / (f + '.txt')).write_text(texto, encoding='utf-8')
    print(g, len(itens), sum(p.stat().st_size for p in (pasta / 'textos').iterdir()))
