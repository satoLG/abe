"""Transforma uma avaliação em mudanças no catálogo. Só entra o que tem trecho conferido."""
import re
import unicodedata

NOMES = {'consolidado': 'Consolidado', 'promissor': 'Promissor', 'debate': 'Em debate', 'consenso': 'Consenso de especialistas',
         'insuficiente': 'Sem evidência suficiente', 'contra': 'Evidência contra'}
MODELOS = {'claude-sonnet-5-5': 'Claude Sonnet 5.5'}


def texto(valor, limite=1500):
    return re.sub(r'\s+', ' ', valor).strip()[:limite] if isinstance(valor, str) else ''


def nome_modelo(ids):
    principal = next((m for m in ids if 'sonnet' in m), ids[0] if ids else 'desconhecido')
    return MODELOS.get(principal, principal)


def id_fonte(artigo, existentes):
    base = unicodedata.normalize('NFKD', artigo['sobrenome']).encode('ascii', 'ignore').decode().lower()
    base = re.sub(r'[^a-z0-9]+', '-', base).strip('-') or 'estudo'
    novo = f"{base}-{artigo['ano']}-{artigo['pmid']}"
    return novo if novo not in existentes else novo + '-b'


def ficha(fid, artigo, temas, julgamento, hoje):
    return {
        'id': fid, 'titulo': artigo['titulo'], 'autores': artigo['autores'], 'ano': artigo['ano'], 'veiculo': artigo['veiculo'],
        'tipo': artigo['tipo'], 'nivel_evidencia': artigo['nivel'], 'temas': temas, 'faixa_etaria': 'todas', 'idioma': 'en',
        'url': f"https://pmc.ncbi.nlm.nih.gov/articles/{artigo['pmc']}/" if artigo['pmc'] else f"https://pubmed.ncbi.nlm.nih.gov/{artigo['pmid']}/", 'doi': artigo['doi'], 'pmid': artigo['pmid'],
        'acesso': 'aberto' if artigo['pmc'] else 'pago', 'status_verificacao': 'texto_lido',
        'achados_via_busca': texto(julgamento.get('resumo_da_fonte')),
        'limitacoes_conhecidas': texto(julgamento.get('limitacoes_da_fonte')),
        'verificar': ['conferência por especialista'], 'lido_em': hoje,
    }


def subir_versao(catalogo):
    maior, menor = catalogo['versao'].split('.')
    catalogo['versao'] = f'{maior}.{int(menor) + 1}'


def aplicar(afirmacoes, fontes, resultado, veredito, novas, modelo, hoje, motivo_extra=''):
    """Altera `afirmacoes` e `fontes` no lugar.

    novas: {id_da_fonte: {'artigo': dados do PubMed, 'temas': [...], 'afirmacoes': [ids]}}
    Devolve (mudancas, recusadas): textos para o relatório.
    """
    vereditos = {v['id']: v for v in veredito}
    por_id = {a['id']: a for a in afirmacoes['afirmacoes']}
    conhecidas = {f['id'] for f in fontes['fontes']}
    mudancas, recusadas, acrescentadas = [], [], False
    for av in resultado['avaliacoes']:
        a, v = por_id.get(av['id']), vereditos.get(av['id'])
        if a is None or v is None:
            continue
        if not v['valido']:
            recusadas.append(f"{a['id']}: avaliação descartada, há trecho citado que não existe no texto.")
            continue
        julgados = {f.get('fonte'): f for f in av.get('fontes', [])}
        candidatas = [f for f, n in novas.items() if a['id'] in n['afirmacoes'] and f not in a['fontes']]
        entram = [f for f in candidatas if julgados.get(f, {}).get('responde') is True and julgados[f].get('evidencias')]
        if candidatas and not entram:
            recusadas.append(f"{a['id']}: o estudo lido não responde a esta pergunta; nada muda.")
            continue
        site = av.get('texto_para_o_site') or {}
        campos = {c: texto(site.get(c)) for c in ('porque', 'numeros', 'ressalva')}
        if not all(campos.values()):
            recusadas.append(f"{a['id']}: a avaliação veio sem os textos para o site; nada muda.")
            continue
        for f in entram:
            if f not in conhecidas:
                fontes['fontes'].append(ficha(f, novas[f]['artigo'], novas[f]['temas'], julgados[f], hoje))
                conhecidas.add(f)
                acrescentadas = True
        antigo = a['selo']  # None: pergunta nova, ainda sem selo
        if antigo is None and not entram:
            recusadas.append(f"{a['id']}: nenhum estudo lido responde a esta pergunta; ela não entra.")
            continue
        a.update(campos)
        a['fontes'] = a['fontes'] + entram
        a['avaliado_em'] = hoje
        a['avaliacao'] = {'data': hoje, 'metodo': 'GRADE e regra fixa', 'modelo': modelo, 'certeza': v['certeza'],
                          'direcao': v['direcao'], 'trechos_conferidos': v['trechos']}
        if antigo is None:
            a['selo'] = v['selo']
            mudancas.append(f"{a['id']}: pergunta nova, selo {NOMES[v['selo']]}.")
        elif v['selo'] != antigo:
            motivo = texto(av.get('motivo_da_mudanca'), 400) or 'Reavaliação do conjunto de estudos.'
            a.setdefault('historico', []).append({'data': hoje, 'de': antigo, 'para': v['selo'], 'motivo': (motivo + ' ' + motivo_extra).strip()})
            a['selo'] = v['selo']
            mudancas.append(f"{a['id']}: selo muda de {NOMES[antigo]} para {NOMES[v['selo']]}.")
        else:
            mudancas.append(f"{a['id']}: selo continua {NOMES[antigo]}; textos e fontes atualizados.")
    if mudancas:
        subir_versao(afirmacoes)
        afirmacoes['atualizado_em'] = hoje
    if acrescentadas:
        subir_versao(fontes)
    return mudancas, recusadas
