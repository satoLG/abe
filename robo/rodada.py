#!/usr/bin/env python3
"""Rodadas do pesquisador do ABE. Nada vai direto para o site: o resultado é sempre uma proposta (pull request).

Uso: rodada.py semanal [--ensaio] [--dias 120]   busca erratas e estudos novos, lê até 2 e propõe
     rodada.py semanal --fonte acervo [--desde 2016]
                                                 escolhe os estudos no acervo local (robo/acervo), de 2016 em diante,
                                                 em vez de só nos últimos dias do PubMed
     rodada.py rejeicoes [--ensaio]               refaz propostas rejeitadas, levando o comentário em conta
     rodada.py temas [--ensaio] [--pergunta P]    atende o tema pedido há mais tempo na tela de admin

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
MARCA_TEMA = '<!-- abe:tema -->'
MAX_NOVAS_PERGUNTAS = 3
LEITURAS_POR_PERGUNTA = 3
ESCOLHAS_POR_PERGUNTA = 8
CANDIDATOS_POR_PERGUNTA = 40
MAX_LEITURAS = 2
MAX_PERGUNTAS = 6


def rodar(*cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def ler(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def gravar(p, dados):
    Path(p).write_text(json.dumps(dados, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def estado():
    base = {'pmids_vistos': [], 'alertas_vistos': [], 'rejeicoes_tratadas': [], 'temas_tratados': []}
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


def claude(tarefa, entrada):
    """Roda avaliar.sh (Claude Sonnet da assinatura) e devolve a pasta com o resultado."""
    saida = rodar('bash', str(ROBO / 'avaliar.sh'), str(entrada), tarefa, env={**os.environ, 'ABE_SAIDA': str(LOGS)})
    print(saida)
    return Path(re.search(r'^saida: (.+)$', saida, re.M).group(1))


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
        return claude('avaliar', entrada)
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
        endereco = rodar('gh', 'pr', 'create', '--base', 'main', '--head', ramo, '--title', titulo, '--body', corpo[:20000], cwd=REPO).strip()
        print(endereco)
        return endereco
    finally:
        if not ensaio:
            rodar('git', 'checkout', '-qf', 'main', cwd=REPO)


def acervo_local():
    """Banco do acervo local (robo/acervo), ou None se ele não existir nesta máquina."""
    sys.path.insert(0, str(ROBO / 'acervo'))
    import acervo
    return acervo if acervo.BANCO.exists() else None


def achar_no_pubmed(buscas, conhecidos, dias):
    achados = {}
    for b in buscas:
        for pmid in pubmed.buscar(b['consulta'], dias):
            if pmid not in conhecidos:
                achados.setdefault(pmid, b)
    return achados, [a for a in pubmed.artigos(list(achados)) if a['tipo'] and a['ano']]


def achar_no_acervo(db, buscas, conhecidos, desde):
    """Mesmas buscas, mas nos temas marcados do acervo. Estudos com texto já guardado vêm primeiro."""
    from temas import candidatos as do_tema
    achados, lista = {}, []
    for b in buscas:
        for art in do_tema(db, b['id'], conhecidos, desde):
            if art['pmid'] not in achados:
                achados[art['pmid']] = b
                lista.append(art)
    return achados, lista


def semanal(ensaio, dias, fonte='pubmed', desde=2016):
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
    buscas = ler(ROBO / 'buscas.json')['buscas']
    acervo, db = None, None
    if fonte == 'acervo':
        acervo = acervo_local()
        if not acervo:
            raise SystemExit('--fonte acervo: o banco do acervo não existe nesta máquina.')
        db = acervo.abrir()
        achados, candidatos = achar_no_acervo(db, buscas, conhecidos, desde)
    else:
        achados, candidatos = achar_no_pubmed(buscas, conhecidos, dias)
        candidatos.sort(key=lambda a: (a['nivel'], -int(a['pmid'])))

    novas, ids, sem_texto, vistos = {}, [], [], []
    for art in candidatos:
        if len(novas) == MAX_LEITURAS:
            break
        busca = achados[art['pmid']]
        juntas = ids + [i for i in busca['afirmacoes'] if i not in ids]
        if len(juntas) > MAX_PERGUNTAS:
            continue
        conteudo = (acervo.texto_de(db, art['pmid']) if acervo else None) or pubmed.texto_completo(art['pmc'])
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


def pedidos_abertos():
    lista = json.loads(rodar('gh', 'issue', 'list', '--state', 'open', '--limit', '50', '--json', 'number,body', cwd=REPO))
    return sorted((i for i in lista if i['body'].startswith(MARCA_TEMA)), key=lambda i: i['number'])


def encerrar(numero, retorno):
    rodar('gh', 'issue', 'close', str(numero), '--comment', retorno[:5000], cwd=REPO)


def planejar(pergunta, afirmacoes):
    """O Claude transforma a pergunta livre em perguntas de sim ou não e em consultas ao PubMed."""
    entrada = Path(tempfile.mkdtemp(prefix='abe-pedido-'))
    try:
        gravar(entrada / 'pedido.json', {'pergunta': pergunta,
                                         'temas_do_site': sorted({a['tema'] for a in afirmacoes['afirmacoes']} | {'Mitos e crenças'}),
                                         'perguntas_do_site': [{'id': a['id'], 'texto': a['texto']} for a in afirmacoes['afirmacoes']]})
        return ler(claude('planejar', entrada) / 'resultado.json')
    finally:
        shutil.rmtree(entrada, ignore_errors=True)


def esqueletos(plano, existentes):
    """Perguntas novas, ainda sem selo, e as consultas de cada uma. Descarta o que vier incompleto."""
    novas, consultas, usados = [], {}, set(existentes)
    for item in plano.get('afirmacoes') or []:
        frase, curta = texto(item.get('texto'), 300), texto(item.get('curta'), 60)
        buscas = [texto(b, 400) for b in item.get('buscas') or [] if texto(b, 400)][:3]
        if not (frase.endswith('?') and curta and buscas) or len(novas) == MAX_NOVAS_PERGUNTAS:
            continue
        base = re.sub(r'[^a-z0-9]+', '-', str(item.get('id', '')).lower()).strip('-')[:50] or 'tema'
        pid, n = base, 2
        while pid in usados:
            pid, n = f'{base}-{n}', n + 1
        usados.add(pid)
        novas.append({'id': pid, 'tema': texto(item.get('tema'), 60) or 'Mitos e crenças', 'curta': curta, 'texto': frase,
                      'selo': None, 'idade': texto(item.get('idade'), 120) or 'todas', 'porque': '', 'numeros': '', 'ressalva': '', 'fontes': []})
        consultas[pid] = buscas
    return novas, consultas


def candidatos_do_tema(consultas):
    """Resumos que podem responder: junta as consultas, alternando entre elas, revisões e demais estudos."""
    listas = [pubmed.buscar_tema(c, so_revisoes) for so_revisoes in (True, False) for c in consultas]
    pmids = []
    for posicao in range(max((len(x) for x in listas), default=0)):
        for lista in listas:
            if posicao < len(lista) and lista[posicao] not in pmids:
                pmids.append(lista[posicao])
    achados = {a['pmid']: a for a in pubmed.artigos(pmids[:CANDIDATOS_POR_PERGUNTA])}
    return [achados[p] for p in pmids if p in achados and achados[p]['ano'] and achados[p]['resumo'] and pubmed.desenho(achados[p])]


def selecionar(perguntas, candidatos):
    """O Claude lê os resumos e ordena os que valem a leitura. Devolve {id da pergunta: [pmid]}."""
    entrada = Path(tempfile.mkdtemp(prefix='abe-selecao-'))
    try:
        gravar(entrada / 'pedido.json', {'maximo_por_pergunta': ESCOLHAS_POR_PERGUNTA, 'perguntas': [
            {'id': a['id'], 'texto': a['texto'], 'idade': a['idade'], 'candidatos': [
                {'pmid': c['pmid'], 'titulo': c['titulo'], 'ano': c['ano'], 'desenho': pubmed.desenho(c)[0],
                 'texto_aberto': bool(c['pmc']), 'resumo': c['resumo'][:1500]} for c in candidatos[a['id']]]}
            for a in perguntas]})
        escolhas = ler(claude('selecionar', entrada) / 'resultado.json').get('escolhas') or {}
    finally:
        shutil.rmtree(entrada, ignore_errors=True)
    validos = {i: {c['pmid'] for c in lista} for i, lista in candidatos.items()}
    return {i: list(dict.fromkeys(str(p) for p in lista if str(p) in validos[i]))[:ESCOLHAS_POR_PERGUNTA]
            for i, lista in escolhas.items() if i in validos}


def reunir_estudos(perguntas, consultas, fontes):
    """Até LEITURAS_POR_PERGUNTA textos completos por pergunta, na ordem escolhida a partir dos resumos."""
    candidatos = {a['id']: candidatos_do_tema(consultas[a['id']]) for a in perguntas}
    escolhas = selecionar(perguntas, candidatos) if any(candidatos.values()) else {}
    catalogo = {f['pmid']: f['id'] for f in fontes['fontes'] if f.get('pmid')}
    ids = {f['id'] for f in fontes['fontes']}
    novas, por_pmid, sem_texto = {}, {}, {}
    for a in perguntas:
        artigos = {c['pmid']: c for c in candidatos[a['id']]}
        lidos = 0
        for pmid in escolhas.get(a['id'], []):
            if lidos == LEITURAS_POR_PERGUNTA:
                break
            art = artigos[pmid]
            fid = por_pmid.get(pmid)
            if not fid:
                manual = TEXTOS / f'pmid-{pmid}.txt'  # texto convertido de um PDF baixado pelo responsável
                if manual.exists():
                    conteudo = manual.read_text(encoding='utf-8')
                else:
                    conteudo = pubmed.texto_completo(art['pmc']) if art['pmc'] else None
                if not conteudo:
                    sem_texto[pmid] = f"{art['titulo']} ({art['ano']}) https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
                    continue
                fid = catalogo.get(pmid) or id_fonte(art, ids)
                ids.add(fid)
                por_pmid[pmid] = fid
                guardar_texto(fid, conteudo)
                tipo, nivel = pubmed.desenho(art)
                novas[fid] = {'artigo': {**art, 'tipo': tipo, 'nivel': nivel}, 'temas': ['pedido'], 'afirmacoes': [], 'texto': conteudo}
            novas[fid]['afirmacoes'].append(a['id'])
            lidos += 1
    return novas, list(sem_texto.values())


def atender(pergunta, ensaio):
    """Devolve o retorno em texto para quem pediu."""
    hoje = date.today().isoformat()
    afirmacoes, fontes = ler(REPO / 'catalogo' / 'afirmacoes.json'), ler(REPO / 'catalogo' / 'fontes.json')
    plano = planejar(pergunta, afirmacoes)
    recado = texto(plano.get('resposta_ao_pedido'), 1200)
    repetidas = [i for i in plano.get('ja_respondidas') or [] if any(a['id'] == i for a in afirmacoes['afirmacoes'])]
    if repetidas:
        recado += ' Já respondido no site: ' + ', '.join(repetidas) + '.'
    perguntas, consultas = esqueletos(plano, {a['id'] for a in afirmacoes['afirmacoes']})
    if not perguntas:
        retorno = f'Nenhuma pergunta nova aberta. {recado}'.strip()
        print(retorno)
        return retorno
    novas, sem_texto = reunir_estudos(perguntas, consultas, fontes)
    com_estudo = {i for n in novas.values() for i in n['afirmacoes']}
    sem_estudo = [f"{a['texto']} (nenhum texto completo encontrado)" for a in perguntas if a['id'] not in com_estudo]
    afirmacoes['afirmacoes'] += perguntas
    correcoes = (ROBO / 'correcoes.md').read_text(encoding='utf-8') if (ROBO / 'correcoes.md').exists() else ''
    mudancas, avisos, pasta, _ = avaliar_e_aplicar(com_estudo, novas, afirmacoes, fontes, hoje, correcoes=correcoes) if com_estudo else ([], [], None, {})
    afirmacoes['afirmacoes'] = [a for a in afirmacoes['afirmacoes'] if a['selo']]
    titulo = f'Tema pedido: {" ".join(pergunta.split())[:70]}'
    corpo = relatorio(titulo, [
        ('Pedido', [' '.join(pergunta.split())]),
        ('Como o pedido foi entendido', [recado] if recado else []),
        ('Perguntas montadas', [a['texto'] for a in perguntas]),
        ('Estudos lidos', [f"{n['artigo']['titulo']} ({n['artigo']['ano']}) https://pubmed.ncbi.nlm.nih.gov/{n['artigo']['pmid']}/" for n in novas.values()]),
        ('Mudanças propostas', mudancas),
        ('O que não entrou', sem_estudo + avisos),
        ('Achados que dependem de você baixar o PDF', sem_texto[:10]),
    ])
    if not mudancas:
        print(corpo)
        return corpo
    endereco = propor(titulo, corpo, afirmacoes, fontes, pasta, ensaio)
    return f'Proposta aberta para você decidir: {endereco}\n{recado}'.strip()


def temas(ensaio, pergunta=None):
    if pergunta:
        atender(pergunta, ensaio)
        return
    memoria = estado()
    fila = [i for i in pedidos_abertos() if i['number'] not in memoria['temas_tratados']]
    if not fila or propostas('open'):  # sai calado: a checagem roda de 15 em 15 minutos
        return
    pedido = fila[0]
    print(f"== temas {datetime.now():%Y-%m-%d %H:%M} pedido {pedido['number']}")
    # marca antes de rodar: pedido que falha não pode se repetir sozinho, gastando a assinatura
    if not ensaio:
        memoria['temas_tratados'].append(pedido['number'])
        gravar(ESTADO, memoria)
    try:
        retorno = atender(pedido['body'][len(MARCA_TEMA):].strip(), ensaio)
    except Exception:
        if not ensaio:
            encerrar(pedido['number'], 'A pesquisa falhou no notebook e não será repetida sozinha. Envie o pedido de novo.')
        raise
    if not ensaio:
        encerrar(pedido['number'], retorno)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument('modo', choices=['semanal', 'rejeicoes', 'temas'])
    args.add_argument('--ensaio', action='store_true')
    args.add_argument('--dias', type=int, default=120)
    args.add_argument('--fonte', choices=['pubmed', 'acervo'], default='pubmed',
                      help='modo semanal: onde procurar estudos novos (padrão: pubmed, como antes)')
    args.add_argument('--desde', type=int, default=2016, help='modo semanal com --fonte acervo: primeiro ano')
    args.add_argument('--pergunta', help='modo temas: atende este texto em vez da fila')
    a = args.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    import fcntl  # só no notebook (Linux): impede duas rodadas ao mesmo tempo
    with open(LOGS / 'rodada.trava', 'w') as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('outra rodada está em andamento')
        if a.modo != 'temas':
            print(f'== {a.modo} {datetime.now():%Y-%m-%d %H:%M}')
        try:
            if a.modo == 'temas':
                temas(a.ensaio, a.pergunta)
            elif a.modo == 'semanal':
                semanal(a.ensaio, a.dias, a.fonte, a.desde)
            else:
                rejeicoes(a.ensaio)
        except subprocess.CalledProcessError as e:
            sys.exit(f'falhou: {" ".join(map(str, e.cmd[:3]))}\n{e.stdout}\n{e.stderr}')
