"""Compara a avaliação cega com o gabarito.

Uso: pontuar.py PASTA_COM_AS_SAIDAS   (cada subpasta com veredito.json)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from selo import selo  # noqa: E402

NIVEIS = ['muito_baixa', 'baixa', 'moderada', 'alta']


def main(pasta):
    gab = {x['id']: x for x in json.loads((Path(__file__).parent / 'gabarito.json').read_text(encoding='utf-8'))['itens']}
    av = {}
    for v in Path(pasta).rglob('veredito.json'):
        for x in json.loads(v.read_text(encoding='utf-8')):
            av[x['id']] = x
    linhas = []
    for i, g in gab.items():
        a = av[i]
        esperado = selo({'grade': {'certeza': g['certeza']}, 'direcao': g['direcao']})
        linhas.append({'id': i, 'certeza_gabarito': g['certeza'], 'certeza': a['certeza'],
                       'distancia': NIVEIS.index(a['certeza']) - NIVEIS.index(g['certeza']),
                       'direcao_gabarito': g['direcao'], 'direcao': a['direcao'],
                       'selo_gabarito': esperado, 'selo': a['selo'], 'trechos': a['trechos'],
                       'trechos_falhos': len(a['trechos_nao_encontrados'])})
    n = len(linhas)
    resumo = {
        'itens': n,
        'certeza_igual': sum(x['distancia'] == 0 for x in linhas),
        'certeza_ate_um_nivel': sum(abs(x['distancia']) <= 1 for x in linhas),
        'mais_severo': sum(x['distancia'] < 0 for x in linhas),
        'mais_generoso': sum(x['distancia'] > 0 for x in linhas),
        'direcao_igual': sum(x['direcao'] == x['direcao_gabarito'] for x in linhas),
        'selo_igual': sum(x['selo'] == x['selo_gabarito'] for x in linhas),
        'trechos': sum(x['trechos'] for x in linhas),
        'trechos_falhos': sum(x['trechos_falhos'] for x in linhas),
    }
    print(json.dumps({'resumo': resumo, 'itens': linhas}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main(sys.argv[1])
