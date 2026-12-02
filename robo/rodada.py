#!/usr/bin/env python3
"""Rodadas do pesquisador do ABE. Nada vai direto para o site: o resultado é sempre uma proposta (pull request).

Uso: rodada.py semanal [--ensaio] [--dias 120]   busca erratas e estudos novos, lê até 2 e propõe
     rodada.py rejeicoes [--ensaio]               refaz propostas rejeitadas, levando o comentário em conta

--ensaio: faz tudo, mas não cria commit, não envia nada e não marca nada como visto.
Roda no notebook, dentro de uma cópia do repositório que acompanha a main.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

import pubmed
from aplicar import aplicar, id_fonte, nome_modelo, texto
from publicacoes import acrescentar, entrada

ROBO = Path(__file__).resolve().parent
REPO = ROBO.parent
TEXTOS = Path(os.environ.get('ABE_TEXTOS', Path.home() / '.hermes/profiles/pesquisador/abe-textos'))
LOGS = Path(os.environ.get('ABE_LOGS', Path.home() / '.hermes/logs/abe'))
ESTADO = LOGS / 'estado.json'
MARCA = '<!-- abe:rejeicao -->'
MAX_LEITURAS = 2
MAX_PERGUNTAS = 6


def rodar(*cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def ler(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def gravar(p, dados):
    Path(p).write_text(json.dumps(dados, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def estado():
    base = {'pmids_vistos': [], 'alertas_vistos': [], 'rejeicoes_tratadas': []}
    return {**base, **(ler(ESTADO) if ESTADO.exists() else {})}


def propostas(situacao):
    lista = json.loads(rodar('gh', 'pr', 'list', '--state', situacao, '--base', 'main', '--limit', '50',
                             '--json', 'number,title,headRefName,mergedAt,comments,isCrossRepository', cwd=REPO))
    return [p for p in lista if p['headRefName'].startswith('proposta/') and not p['isCrossRepository']]


def obter_texto(fonte):
    """Texto completo de uma fonte já no catálogo: do cache local, ou baixado do PMC."""
    arquivo = TEXTOS / (fonte['id'] + '.txt')
    if arquivo.exists():
        return arquivo.read_text(encoding='utf-8')
    pmc = re.search(r'PMC\d+', fonte.get('url') or '')
    conteudo = pubmed.texto_completo(pmc.group()) if pmc else None
    if conteudo:
        guardar_texto(fonte['id'], conteudo)
    return conteudo


def guardar_texto(fid, conteudo):
    TEXTOS.mkdir(parents=True, exist_ok=True)
    (TEXTOS / (fid + '.txt')).write_text(conteudo, encoding='utf-8')


def avaliar(perguntas, textos, correcoes):
    """Roda avaliar.sh (Claude Sonnet da assinatura) e devolve a pasta com o resultado."""
    entrada = Path(tempfile.mkdtemp(prefix='abe-entrada-'))
    try:
        (entrada / 'textos').mkdir()
        gravar(entrada / 'afirmacoes.json', {'afirmacoes': perguntas})
        for fid, conteudo in textos.items():
            (entrada / 'textos' / (fid + '.txt')).write_text(conteudo, encoding='utf-8')
        if correcoes:
            (entrada / 'correcoes.md').write_text(correcoes, encoding='utf-8')
        saida = rodar('bash', str(ROBO / 'avaliar.sh'), str(entrada), env={**os.environ, 'ABE_SAIDA': str(LOGS)})
        print(saida)
        return Path(re.search(r'^saida: (.+)$', saida, re.M).group(1))
    finally:
        shutil.rmtree(entrada, ignore_errors=True)


def montar_pedido(ids, novas, afirmacoes, fontes, observacao=''):
    """Perguntas sem o selo atual (avaliação às cegas) e os textos de todas as fontes de cada uma."""
    catalogo = {f['id']: f for f in fontes['fontes']}
    perguntas, textos, faltas = [], {}, []
    for a in afirmacoes['afirmacoes']:
        if a['id'] not in ids:
            continue
        extras = [f for f, n in novas.items() if a['id'] in n['afirmacoes'] and f not in a['fontes']]
        todas = a['fontes'] + extras
        conteudos = {f: novas[f]['texto'] if f in novas else obter_texto(catalogo[f]) for f in todas}
        sem = [f for f, c in conteudos.items() if not c]
        if sem:
            faltas.append(f"{a['id']}: não avaliada, falta o texto completo de {', '.join(sem)}.")
            continue
        textos.update(conteudos)
        pergunta = {'id': a['id'], 'texto': a['texto'], 'idade': a['idade'], 'fontes': todas, 'fontes_novas': extras}
        if observacao:
            pergunta['observacao_do_responsavel'] = observacao
        perguntas.append(pergunta)
    return perguntas, textos, faltas


def avaliar_e_aplicar(ids, novas, afirmacoes, fontes, hoje, observacao='', correcoes=''):
    perguntas, textos, faltas = montar_pedido(ids, novas, afirmacoes, fontes, observacao)
    if not perguntas:
        return [], faltas, None, {}
    pasta = avaliar(perguntas, textos, correcoes)
    resultado = ler(pasta / 'resultado.json')
    pedidas = {p['id'] for p in perguntas}
    resultado['avaliacoes'] = [a for a in resultado['avaliacoes'] if a.get('id') in pedidas]
    motivo = 'Revisto depois do comentário do responsável.' if observacao else ''
    mudancas, recusadas = aplicar(afirmacoes, fontes, resultado, ler(pasta / 'veredito.json'), novas,
                                  nome_modelo(ler(pasta / 'modelo.json')['modelos']), hoje, motivo)
    respostas = {a['id']: texto(a.get('resposta_ao_comentario'), 800) for a in resultado['avaliacoes'] if observacao}
    return mudancas, faltas + recusadas, pasta, respostas


def relatorio(titulo, secoes):
    partes = [f'# {titulo}']
    for nome, itens in secoes:
        if itens:
            partes.append(f'## {nome}\n' + '\n'.join(f'- {i}' for i in itens))
    return '\n\n'.join(partes) + '\n'


def propor(titulo, corpo, afirmacoes, fontes, pasta, ensaio, correcoes=None):
    """Grava os arquivos num ramo proposta/… e abre o pull request."""
    carimbo = datetime.now().strftime('%Y%m%d-%H%M%S')
    ramo = 'proposta/' + carimbo
    destino = REPO if not ensaio else Path(tempfile.mkdtemp(prefix='abe-ensaio-'))
    if not ensaio:
        rodar('git', 'checkout', '-q', '-B', ramo, 'origin/main', cwd=REPO)
    try:
        (destino / 'catalogo').mkdir(parents=True, exist_ok=True)
        (destino / 'robo' / 'propostas').mkdir(parents=True, exist_ok=True)
        # o histórico público entra na própria proposta: só vai ao ar se ela for aprovada
        antes = ler(REPO / 'catalogo' / 'afirmacoes.json'), ler(REPO / 'catalogo' / 'fontes.json')
        arquivo = REPO / 'catalogo' / 'publicacoes.json'
        historico = ler(arquivo) if arquivo.exists() else {'publicacoes': []}
        acrescentar(historico, entrada(antes, (afirmacoes, fontes), date.today().isoformat(), titulo, carimbo))
        gravar(destino / 'catalogo' / 'publicacoes.json', historico)
        gravar(destino / 'catalogo' / 'afirmacoes.json', afirmacoes)
        gravar(destino / 'catalogo' / 'fontes.json', fontes)
        (destino / 'robo' / 'propostas' / f'{carimbo}.md').write_text(corpo, encoding='utf-8')
        if correcoes is not None:
            (destino / 'robo' / 'correcoes.md').write_text(correcoes, encoding='utf-8')
        if pasta:
            guarda = destino / 'robo' / 'avaliacoes' / date.today().isoformat() / pasta.name
            guarda.mkdir(parents=True, exist_ok=True)
            for nome in ('resultado.json', 'veredito.json', 'modelo.json'):
                shutil.copy(pasta / nome, guarda / nome)
        if ensaio:
            print(f'ENSAIO: proposta gravada em {destino}\n\n{titulo}\n\n{corpo}')
            return
        rodar('git', 'add', 'catalogo', 'robo/propostas', 'robo/avaliacoes', *(['robo/correcoes.md'] if correcoes is not None else []), cwd=REPO)
        rodar('git', '-c', 'user.name=Pesquisador ABE', '-c', 'user.email=pesquisador@abe.invalid', 'commit', '-qm', titulo, cwd=REPO)
        rodar('git', 'push', '-q', 'origin', ramo, cwd=REPO)
        print(rodar('gh', 'pr', 'create', '--base', 'main', '--head', ramo, '--title', titulo, '--body', corpo[:20000], cwd=REPO))
    finally:
        if not ensaio:
            rodar('git', 'checkout', '-qf', 'main', cwd=REPO)


def semanal(ensaio, dias):
    if propostas('open'):
        print('Já há proposta esperando decisão; nada novo é aberto.')
        return
    hoje = date.today().isoformat()
    memoria = estado()
    afirmacoes, fontes = ler(REPO / 'catalogo' / 'afirmacoes.json'), ler(REPO / 'catalogo' / 'fontes.json')

    lidas = {f['pmid']: f['id'] for f in fontes['fontes'] if f.get('pmid') and f.get('status_verificacao') == 'texto_lido'}
    alertas, chaves = [], []
    for art in pubmed.artigos(list(lidas)):
        for al in art['alertas']:
            chave = f"{art['pmid']}:{al['tipo']}:{al['pmid'] or al['referencia']}"
            if chave not in memoria['alertas_vistos']:
                chaves.append(chave)
                link = f" https://pubmed.ncbi.nlm.nih.gov/{al['pmid']}/" if al['pmid'] else ''
                alertas.append(f"{lidas[art['pmid']]}: {al['tipo']} ({al['referencia']}){link}")

    conhecidos = {f.get('pmid') for f in fontes['fontes']} | set(memoria['pmids_vistos'])
    achados = {}
    for b in ler(ROBO / 'buscas.json')['buscas']:
        for pmid in pubmed.buscar(b['consulta'], dias):
            if pmid not in conhecidos:
                achados.setdefault(pmid, b)
    candidatos = [a for a in pubmed.artigos(list(achados)) if a['tipo'] and a['ano']]
    candidatos.sort(key=lambda a: (a['nivel'], -int(a['pmid'])))

    novas, ids, sem_texto, vistos = {}, [], [], []
    for art in candidatos:
        if len(novas) == MAX_LEITURAS:
            break
        busca = achados[art['pmid']]
        juntas = ids + [i for i in busca['afirmacoes'] if i not in ids]
        if len(juntas) > MAX_PERGUNTAS:
            continue
        conteudo = pubmed.texto_completo(art['pmc'])
        vistos.append(art['pmid'])
        if not conteudo:
            sem_texto.append(f"{art['titulo']} ({art['ano']}): sem texto completo automático. https://pubmed.ncbi.nlm.nih.gov/{art['pmid']}/")
            continue
        fid = id_fonte(art, {f['id'] for f in fontes['fontes']} | set(novas))
        guardar_texto(fid, conteudo)
        novas[fid] = {'artigo': art, 'temas': busca['temas'], 'afirmacoes': busca['afirmacoes'], 'texto': conteudo}
        ids = juntas

    print(f'alertas novos: {len(alertas)}; candidatos: {len(candidatos)}; leituras: {len(novas)}; sem texto: {len(sem_texto)}')
    if not (alertas or novas or sem_texto):
        print('Nada novo.')
        return

    correcoes = (ROBO / 'correcoes.md').read_text(encoding='utf-8') if (ROBO / 'correcoes.md').exists() else ''
    mudancas, avisos, pasta, _ = avaliar_e_aplicar(ids, novas, afirmacoes, fontes, hoje, correcoes=correcoes) if novas else ([], [], None, {})
    if any('retratação' in a for a in alertas):
        titulo = f'ATENÇÃO: retratação em fonte usada ({hoje})'
    elif mudancas:
        titulo = f'Rodada de {hoje}: {len(mudancas)} pergunta(s) atualizada(s)'
    else:
        titulo = f'Rodada de {hoje}: avisos, sem mudança nas respostas'
    corpo = relatorio(titulo, [
        ('Avisos sobre fontes já usadas', alertas),
        ('Estudos lidos', [f"{n['artigo']['titulo']} ({n['artigo']['ano']}) https://pubmed.ncbi.nlm.nih.gov/{n['artigo']['pmid']}/" for n in novas.values()]),
        ('Mudanças propostas', mudancas),
        ('O que não entrou', avisos),
        ('Achados que dependem de você baixar o PDF', sem_texto[:10]),
    ])
    propor(titulo, corpo, afirmacoes, fontes, pasta, ensaio)
    if not ensaio:
        memoria['pmids_vistos'] += vistos
        memoria['alertas_vistos'] += chaves
        gravar(ESTADO, memoria)


def comentario_de_rejeicao(proposta):
    marcados = [c['body'] for c in proposta['comments'] if c['body'].startswith(MARCA)]
    return marcados[-1][len(MARCA):].strip() if marcados else ''


def rejeicoes(ensaio):
    memoria = estado()
    pendentes = [p for p in propostas('closed') if not p['mergedAt'] and p['number'] not in memoria['rejeicoes_tratadas']
                 and comentario_de_rejeicao(p)]
    if not pendentes:
        print('Nenhuma rejeição nova.')
        return
    if propostas('open'):
        print('Há proposta aberta; a rejeição fica para a próxima checagem.')
        return
    p = min(pendentes, key=lambda x: x['number'])
    comentario = comentario_de_rejeicao(p)
    hoje = date.today().isoformat()
    afirmacoes, fontes = ler(REPO / 'catalogo' / 'afirmacoes.json'), ler(REPO / 'catalogo' / 'fontes.json')

    # recupera o que a proposta rejeitada queria mudar
    rodar('git', 'fetch', '-q', 'origin', f"pull/{p['number']}/head", cwd=REPO)
    rejeitadas = json.loads(rodar('git', 'show', 'FETCH_HEAD:catalogo/afirmacoes.json', cwd=REPO))
    rej_fontes = json.loads(rodar('git', 'show', 'FETCH_HEAD:catalogo/fontes.json', cwd=REPO))
    atuais = {a['id']: a for a in afirmacoes['afirmacoes']}
    mudadas = [a for a in rejeitadas['afirmacoes'] if a['id'] in atuais and a != atuais[a['id']]]
    fichas = {f['id']: f for f in rej_fontes['fontes']}
    existentes = {f['id'] for f in fontes['fontes']}
    novas = {}
    for a in mudadas:
        for fid in a['fontes']:
            if fid in existentes:
                continue
            f = fichas[fid]
            conteudo = obter_texto(f)
            if conteudo:
                artigo = {'titulo': f['titulo'], 'autores': f['autores'], 'ano': f['ano'], 'veiculo': f['veiculo'], 'tipo': f['tipo'],
                          'nivel': f['nivel_evidencia'], 'pmc': re.search(r'PMC\d+', f['url']).group(), 'doi': f['doi'], 'pmid': f['pmid']}
                novas.setdefault(fid, {'artigo': artigo, 'temas': f['temas'], 'afirmacoes': [], 'texto': conteudo})['afirmacoes'].append(a['id'])

    arquivo = ROBO / 'correcoes.md'
    correcoes = arquivo.read_text(encoding='utf-8') if arquivo.exists() else '# Comentários do responsável sobre propostas rejeitadas\n'
    citado = '\n'.join('> ' + linha for linha in comentario.splitlines())
    correcoes += f"\n## {hoje}, proposta {p['number']}: {p['title']}\n\n{citado}\n"

    mudancas, avisos, pasta, respostas = avaliar_e_aplicar([a['id'] for a in mudadas], novas, afirmacoes, fontes, hoje,
                                                           observacao=comentario, correcoes=correcoes)
    titulo = f"Revisão da proposta {p['number']} depois do seu comentário"
    corpo = relatorio(titulo, [
        ('Seu comentário', [' '.join(comentario.split())]),
        ('Respostas do pesquisador', [f'{i}: {r}' for i, r in respostas.items() if r]),
        ('Mudanças propostas', mudancas or ['Nenhuma resposta do site muda. Aprovar só guarda o seu comentário para as próximas rodadas.']),
        ('O que não entrou', avisos),
    ])
    propor(titulo, corpo, afirmacoes, fontes, pasta, ensaio, correcoes=correcoes)
    if not ensaio:
        memoria['rejeicoes_tratadas'].append(p['number'])
        gravar(ESTADO, memoria)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument('modo', choices=['semanal', 'rejeicoes'])
    args.add_argument('--ensaio', action='store_true')
    args.add_argument('--dias', type=int, default=120)
    a = args.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    import fcntl  # só no notebook (Linux): impede duas rodadas ao mesmo tempo
    with open(LOGS / 'rodada.trava', 'w') as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('outra rodada está em andamento')
        print(f'== {a.modo} {datetime.now():%Y-%m-%d %H:%M}')
        try:
            semanal(a.ensaio, a.dias) if a.modo == 'semanal' else rejeicoes(a.ensaio)
        except subprocess.CalledProcessError as e:
            sys.exit(f'falhou: {" ".join(map(str, e.cmd[:3]))}\n{e.stdout}\n{e.stderr}')
