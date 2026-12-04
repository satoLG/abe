"""Consultas ao PubMed e ao PMC (API pública do NCBI). Nenhum dado pessoal é enviado."""
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

API = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'
ALERTAS = {'RetractionIn': 'retratação', 'ExpressionOfConcernIn': 'nota de preocupação', 'ErratumIn': 'errata', 'UpdateIn': 'versão atualizada'}
TIPOS = [('Meta-Analysis', 'meta_analise', 'A'), ('Systematic Review', 'revisao_sistematica', 'A'), ('Randomized Controlled Trial', 'ensaio_clinico', 'B')]
TEXTO_MINIMO = 12000
limpo = lambda e: re.sub(r'\s+', ' ', ''.join(e.itertext())).strip() if e is not None else ''


def pedir(rota, **parametros):
    parametros['tool'] = 'abe'
    time.sleep(0.4)  # limite de uso da API
    with urllib.request.urlopen(API + rota + '?' + urllib.parse.urlencode(parametros), timeout=120) as r:
        return ET.fromstring(r.read())


def buscar(consulta, dias, maximo=15):
    termo = (f'({consulta}) AND (autism[tiab] OR autistic[tiab]) AND (child*[tiab] OR preschool*[tiab]) '
             'AND (meta-analysis[pt] OR systematic review[pt] OR randomized controlled trial[pt]) '
             'AND pubmed pmc[sb] NOT clinical trial protocol[pt] NOT protocol[ti]')
    x = pedir('esearch.fcgi', db='pubmed', term=termo, reldate=dias, datetype='edat', retmax=maximo, sort='pub_date')
    return [e.text for e in x.findall('./IdList/Id')]


def buscar_tema(consulta, so_revisoes, maximo=15):
    """Busca para um tema pedido: sem limite de data nem de faixa etária, por relevância."""
    # sem exigir texto aberto: estudo importante fechado precisa aparecer como pedido de PDF
    termo = f'({consulta}) AND (autism[tiab] OR autistic[tiab]) NOT protocol[ti]'
    if so_revisoes:
        termo += ' AND (meta-analysis[pt] OR systematic review[pt])'
    x = pedir('esearch.fcgi', db='pubmed', term=termo, retmax=maximo, sort='relevance')
    return [e.text for e in x.findall('./IdList/Id')]


def desenho(art):
    """Tipo e nível para um tema pedido, que aceita estudo observacional. None: não serve como evidência."""
    tipos = set(art['publicacoes'])
    if tipos & {'Retracted Publication', 'Comment', 'Editorial', 'Letter', 'News', 'Clinical Trial Protocol'} \
            or any(a['tipo'] == 'retratação' for a in art['alertas']):
        return None
    if art['tipo']:
        return art['tipo'], art['nivel']
    if 'Review' in tipos:  # revisão narrativa
        return None
    return 'observacional', 'C'


def ler_artigos(raiz):
    saida = []
    for a in raiz.findall('./PubmedArticle'):
        tipos = {limpo(t) for t in a.iter('PublicationType')}
        achado = next((t for t in TIPOS if t[0] in tipos), None)
        ids = {i.get('IdType'): i.text for i in a.findall('./PubmedData/ArticleIdList/ArticleId')}
        nomes = [f"{limpo(n.find('LastName'))} {limpo(n.find('Initials'))}".strip()
                 for n in a.findall('./MedlineCitation/Article/AuthorList/Author') if n.find('LastName') is not None]
        data = a.find('./MedlineCitation/Article/Journal/JournalIssue/PubDate')
        ano = re.search(r'(19|20)\d\d', limpo(data))
        saida.append({
            'pmid': limpo(a.find('./MedlineCitation/PMID')),
            'pmc': ids.get('pmc'),
            'doi': ids.get('doi'),
            'titulo': limpo(a.find('./MedlineCitation/Article/ArticleTitle')).rstrip('.'),
            'autores': ', '.join(nomes[:3]) + (' et al.' if len(nomes) > 3 else ''),
            'sobrenome': nomes[0].rsplit(' ', 1)[0] if nomes else 'autor',
            'ano': int(ano.group()) if ano else None,
            'veiculo': limpo(a.find('./MedlineCitation/Article/Journal/ISOAbbreviation')),
            'publicacoes': sorted(tipos),
            'resumo': ' '.join(limpo(t) for t in a.findall('./MedlineCitation/Article/Abstract/AbstractText')),
            'tipo': achado[1] if achado else None,
            'nivel': achado[2] if achado else None,
            'alertas': [{'tipo': ALERTAS[c.get('RefType')], 'referencia': limpo(c.find('RefSource')), 'pmid': limpo(c.find('PMID'))}
                        for c in a.iter('CommentsCorrections') if c.get('RefType') in ALERTAS],
        })
    return saida


def artigos(pmids):
    return ler_artigos(pedir('efetch.fcgi', db='pubmed', id=','.join(pmids), retmode='xml')) if pmids else []


def para_texto(raiz):
    """Texto do artigo a partir do XML do PMC, com tabelas linha a linha."""
    saida = []

    def andar(e):
        t = e.tag
        if t in ('ref-list', 'contrib-group', 'journal-meta', 'permissions', 'license'):
            return
        if t in ('title', 'article-title'):
            saida.append('\n## ' + limpo(e))
        elif t == 'p' and not any(e.find('.//' + x) is not None for x in ('table-wrap', 'fig', 'list')):
            saida.append(limpo(e))
        elif t == 'tr':
            saida.append(' | '.join(limpo(c) for c in e))
        elif t == 'label':
            saida.append(limpo(e))
        else:
            for f in e:
                andar(f)

    andar(raiz)
    return '\n'.join(s for s in saida if s)


def texto_completo(pmc):
    """Devolve o texto, ou None quando o PMC não entrega o corpo do artigo."""
    if not pmc:
        return None
    raiz = pedir('efetch.fcgi', db='pmc', id=pmc.removeprefix('PMC'))
    corpo = raiz.find('.//body')
    if corpo is None or len(limpo(corpo)) < TEXTO_MINIMO:
        return None
    return para_texto(raiz)
