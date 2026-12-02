#!/usr/bin/env python3
"""Calcula o selo por regra fixa e confere se cada trecho citado existe no texto da fonte.

Uso: selo.py pasta_do_trabalho   (com resultado.json e textos/<id-da-fonte>.txt)
Grava veredito.json na mesma pasta.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path


def normal(s):
    s = unicodedata.normalize('NFKC', s)
    s = re.sub('[‐‑‒–—−]', '-', s)
    s = re.sub('[‘’]', "'", s)
    s = re.sub('[“”]', '"', s)
    s = s.replace('·', '.')
    return re.sub(r'\s+', ' ', s).strip().lower()


def selo(av):
    certeza = av['grade']['certeza']
    direcao = av['direcao']
    if av.get('discordancia'):
        return 'debate'
    if direcao == 'favoravel' and certeza in ('alta', 'moderada'):
        return 'consolidado'
    if direcao == 'favoravel' and certeza == 'baixa':
        return 'promissor'
    if direcao == 'contra' and certeza in ('alta', 'moderada'):
        return 'contra'
    if av.get('consenso_de_diretriz'):
        return 'consenso'
    return 'insuficiente'


def conferir(av, textos):
    falhas, total = [], 0
    for f in av.get('fontes', []):
        texto = textos.get(f['fonte'])
        for e in f.get('evidencias', []):
            total += 1
            trecho = normal(e.get('trecho', ''))
            if texto is None or len(trecho) < 15 or trecho not in texto:
                falhas.append({'fonte': f['fonte'], 'trecho': e.get('trecho', '')})
    return total, falhas


def main(pasta):
    pasta = Path(pasta)
    textos = {p.stem: normal(p.read_text(encoding='utf-8')) for p in (pasta / 'textos').glob('*.txt')}
    dados = json.loads((pasta / 'resultado.json').read_text(encoding='utf-8'))
    saida = []
    for av in dados['avaliacoes']:
        total, falhas = conferir(av, textos)
        valido = total > 0 and not falhas
        saida.append({'id': av['id'], 'selo': selo(av), 'valido': valido, 'trechos': total,
                      'trechos_nao_encontrados': falhas, 'certeza': av['grade']['certeza'],
                      'direcao': av['direcao'], 'discordancia': bool(av.get('discordancia'))})
    (pasta / 'veredito.json').write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding='utf-8')
    for v in saida:
        print(f"{v['id']}: {v['selo']} (certeza {v['certeza']}, {v['direcao']}) "
              f"trechos {v['trechos'] - len(v['trechos_nao_encontrados'])}/{v['trechos']}")


if __name__ == '__main__':
    main(sys.argv[1])
