"""Marca o tema de cada estudo do acervo por regras fixas (termos MeSH e palavras do título e do resumo).

Não usa modelo de linguagem. Um estudo pode ter vários temas; um estudo sem nenhum fica só em "outros".
As marcas "int:<id>" seguem os ids de robo/buscas.json, para o pesquisador achar candidatos de cada pergunta.

    python3 acervo.py temas [--refazer]     marca o que ainda não foi marcado (ou tudo, com --refazer)
    python3 acervo.py mapa [--saida ARQ]    contagem por tema, ano e tipo, e as revisões de cada tema, em JSON
"""
import json
import re
from collections import defaultdict

VERSAO = '1'

# tema: (termos MeSH que bastam, expressões no título ou no resumo)
REGRAS = {
    'diagnostico': (
        {'Diagnostic and Statistical Manual of Mental Disorders', 'International Classification of Diseases'},
        [r'\bDSM-?5(-TR)?\b', r'\bICD-?11\b', r'diagnostic criteria', r'\bADOS(-2)?\b', r'\bADI-R\b', r'diagnostic (stability|assessment|accuracy)',
         r'severity level', r'level(s)? of support', r'profound autism'],
    ),
    'prevalencia': (
        {'Prevalence', 'Incidence'},
        [r'\bprevalence\b', r'\bincidence\b', r'epidemiolog'],
    ),
    'genetica': (
        {'Genetic Predisposition to Disease', 'Exome Sequencing', 'Genome-Wide Association Study', 'DNA Copy Number Variations',
         'Whole Genome Sequencing', 'Mutation', 'Polymorphism, Single Nucleotide'},
        [r'\bgenetic', r'\bgenom', r'\bexome\b', r'\bheritab', r'\bcopy number\b', r'\bde novo\b', r'\bpolygenic\b', r'\bGWAS\b'],
    ),
    'ambiente': (
        {'Prenatal Exposure Delayed Effects', 'Maternal Exposure', 'Environmental Exposure', 'Vaccines', 'Measles-Mumps-Rubella Vaccine'},
        [r'prenatal exposure', r'during pregnancy', r'\bmaternal (infection|diabetes|obesity|age)\b', r'paternal age', r'\bvaccin',
         r'acetaminophen|paracetamol', r'valpro', r'air pollution', r'preterm birth', r'environmental (risk|exposure|factor)'],
    ),
    'rastreamento': (
        {'Mass Screening', 'Early Diagnosis'},
        [r'\bscreening\b', r'\bM-CHAT', r'early (detection|identification|diagnosis|signs)', r'eye[- ]tracking', r'\binfant siblings?\b',
         r'age (at|of) diagnosis'],
    ),
    'intervencao': (
        {'Early Intervention, Educational', 'Behavior Therapy', 'Applied Behavior Analysis', 'Psychotherapy', 'Drug Therapy'},
        [r'\bintervention', r'\btherapy\b', r'\btreatment\b', r'\btraining\b', r'\bprogram(me)?\b'],
    ),
    'medicamentos': (
        {'Antipsychotic Agents', 'Risperidone', 'Aripiprazole', 'Oxytocin', 'Bumetanide', 'Methylphenidate', 'Melatonin'},
        [r'risperidone|aripiprazole|antipsychotic', r'\boxytocin\b', r'bumetanide', r'methylphenidate|atomoxetine|guanfacine', r'\bmelatonin\b',
         r'cannabidiol|\bCBD\b', r'pharmacolog', r'placebo-controlled', r'leucovorin|folinic'],
    ),
    'saude': (
        {'Epilepsy', 'Sleep Wake Disorders', 'Gastrointestinal Diseases', 'Anxiety Disorders', 'Depression', 'Attention Deficit Disorder with Hyperactivity',
         'Feeding and Eating Disorders', 'Mortality', 'Suicide'},
        [r'\bepilep', r'\bseizure', r'\bsleep\b', r'\binsomnia\b', r'gastrointestinal|\bconstipation\b', r'\banxiety\b', r'\bdepressi', r'\bADHD\b',
         r'attention[- ]deficit', r'feeding|food selectiv|picky eating|\bARFID\b', r'\bmortality\b', r'\bsuicid', r'co-?occurring|comorbid',
         r'mental health'],
    ),
    'adultos': (
        {'Adult', 'Aged', 'Middle Aged', 'Employment'},
        [r'\bautistic adults?\b', r'\badults? (with|on the) autism', r'\badulthood\b', r'\bolder adults?\b', r'\bageing\b|\baging\b', r'\bemployment\b',
         r'transition to adulthood', r'late diagnos', r'adult diagnos'],
    ),
    'genero': (
        {'Sex Factors', 'Sex Characteristics'},
        [r'\bsex differences?\b', r'\bgender differences?\b', r'\bfemale autism\b', r'\bautistic (women|girls|females)\b', r'\b(women|girls|females) with autism\b',
         r'\bcamouflag', r'\bmasking\b', r'female protective', r'male-to-female'],
    ),
    'neurodiversidade': (
        {'Community-Based Participatory Research'},
        [r'neurodivers', r'participatory', r'co-?produc', r'autistic (voices|perspectives|community)', r'lived experience', r'identity-first',
         r'person-first', r'\bstigma\b', r'\bableis'],
    ),
    'brasil': (
        {'Brazil'},
        [r'\bBrazil', r'\bBrasil'],
    ),
    'crianca': (
        {'Child', 'Child, Preschool', 'Infant'},
        [r'\bchild', r'\bpreschool', r'\btoddler', r'\binfant'],
    ),
    # Uma marca por busca do pesquisador (robo/buscas.json).
    'int:naturalistas': (set(), [r'naturalistic developmental behavio', r'Early Start Denver Model', r'\bESDM\b', r'\bJASPER\b', r'pivotal response']),
    'int:falam-pouco': (
        {'Communication Aids for Disabled'},
        [r'minimally verbal', r'augmentative and alternative communication', r'\bAAC\b', r'picture exchange', r'\bPECS\b', r'speech-generating device'],
    ),
    'int:pais': (set(), [r'parent-(mediated|implemented)', r'caregiver-(mediated|implemented)', r'parent training', r'\bPACT\b']),
    'int:comportamental': (
        {'Applied Behavior Analysis'},
        [r'early intensive behavio', r'\bEIBI\b', r'applied behavio(u)?r analysis', r'\bABA\b', r'discrete trial'],
    ),
    'int:horas': (set(), [r'(intervention|treatment) intensity', r'hours of (intervention|treatment|therapy)', r'(intervention|treatment) dosage']),
    'int:seguranca': (set(), [r'adverse (events|effects)', r'\bharms?\b', r'side effects']),
    'int:tecnologia': (set(), [r'\brobot', r'computer-based', r'\btablet', r'virtual reality', r'serious game', r'\bapp\b|mobile application']),
    'int:outras': (
        set(),
        [r'sensory integration', r'music therapy', r'animal-assisted|equine|hippotherapy|\bdog\b', r'\bTEACCH\b'],
    ),
}

PADROES = {tema: re.compile('|'.join(expr), re.I) for tema, (_, expr) in REGRAS.items()}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS temas (pmid INTEGER NOT NULL, tema TEXT NOT NULL, PRIMARY KEY (pmid, tema));
CREATE INDEX IF NOT EXISTS temas_tema ON temas (tema);
CREATE TABLE IF NOT EXISTS temas_feitos (pmid INTEGER PRIMARY KEY, versao TEXT NOT NULL);
"""


def temas_de(titulo, resumo, termos):
    """Temas de um estudo. termos: lista de termos MeSH."""
    texto = f'{titulo} {resumo}'
    termos = set(termos)
    achados = {t for t, (mesh, _) in REGRAS.items() if termos & mesh or PADROES[t].search(texto)}
    # "intervenção" só pelo título ou por MeSH: no resumo, quase todo estudo fala em tratamento.
    if 'intervencao' in achados and not (termos & REGRAS['intervencao'][0] or PADROES['intervencao'].search(titulo)):
        achados.discard('intervencao')
    if any(t.startswith('int:') for t in achados):
        achados.add('intervencao')
    # "adultos" por MeSH só quando não for também um estudo de crianças
    if 'adultos' in achados and 'crianca' in achados and not PADROES['adultos'].search(texto):
        achados.discard('adultos')
    return achados or {'outros'}


def marcar(db, refazer=False, lote=2000):
    db.executescript(ESQUEMA)
    if refazer:
        with db:
            db.execute('DELETE FROM temas')
            db.execute('DELETE FROM temas_feitos')
    sql = ('SELECT a.pmid, a.titulo, a.resumo, a.termos FROM artigos a LEFT JOIN temas_feitos f ON f.pmid=a.pmid '
           'WHERE f.pmid IS NULL OR f.versao<>? LIMIT ?')
    total = 0
    while True:
        linhas = db.execute(sql, (VERSAO, lote)).fetchall()
        if not linhas:
            break
        with db:
            for pmid, titulo, resumo, termos in linhas:
                db.execute('DELETE FROM temas WHERE pmid=?', (pmid,))
                db.executemany('INSERT INTO temas VALUES (?, ?)', ((pmid, t) for t in temas_de(titulo, resumo, json.loads(termos or '[]'))))
                db.execute('INSERT OR REPLACE INTO temas_feitos VALUES (?, ?)', (pmid, VERSAO))
        total += len(linhas)
    print(f'temas: {total} estudos marcados', flush=True)
    return total


REVISOES = ('meta_analise', 'revisao_sistematica', 'diretriz')


def mapa(db, desde=2016, por_tema=50):
    """Contagem por tema, ano e tipo, e as revisões mais recentes de cada tema (sem retratados)."""
    db.executescript(ESQUEMA)
    contagem = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for tema, ano, tipo, n in db.execute(
            'SELECT t.tema, a.ano, a.tipo, count(*) FROM temas t JOIN artigos a ON a.pmid=t.pmid '
            'WHERE a.retratado=0 AND a.ano>=? GROUP BY 1, 2, 3', (desde,)):
        contagem[tema][ano][tipo] = n
    revisoes = defaultdict(list)
    marcas = ','.join('?' * len(REVISOES))
    for tema, pmid, ano, tipo, titulo, veiculo in db.execute(
            f'SELECT t.tema, a.pmid, a.ano, a.tipo, a.titulo, a.veiculo FROM temas t JOIN artigos a ON a.pmid=t.pmid '
            f'WHERE a.retratado=0 AND a.ano>=? AND a.tipo IN ({marcas}) ORDER BY t.tema, a.ano DESC, a.pmid DESC', (desde, *REVISOES)):
        if len(revisoes[tema]) < por_tema:
            revisoes[tema].append({'pmid': pmid, 'ano': ano, 'tipo': tipo, 'titulo': titulo, 'veiculo': veiculo})
    return {'versao_das_regras': VERSAO, 'desde': desde,
            'contagem': {t: {str(a): dict(tipos) for a, tipos in sorted(anos.items())} for t, anos in sorted(contagem.items())},
            'revisoes': dict(revisoes)}


def candidatos(db, busca_id, conhecidos, desde=2016, limite=40):
    """Estudos do acervo para uma busca do pesquisador: crianças, revisão ou ensaio, sem retratados.

    Primeiro os que já têm texto no acervo, depois os de nível mais alto e os mais recentes."""
    db.executescript(ESQUEMA)
    linhas = db.execute(
        "SELECT a.pmid, a.pmc, a.doi, a.titulo, a.resumo, a.ano, a.veiculo, a.autores, a.publicacoes, a.tipo, a.nivel, a.alertas, "
        "(SELECT 1 FROM textos x WHERE x.pmid=a.pmid) AS tem_texto "
        "FROM artigos a JOIN temas t ON t.pmid=a.pmid AND t.tema=? JOIN temas c ON c.pmid=a.pmid AND c.tema='crianca' "
        "WHERE a.retratado=0 AND a.ano>=? AND a.tipo IN ('meta_analise', 'revisao_sistematica', 'ensaio_clinico') "
        "ORDER BY tem_texto IS NULL, a.nivel, a.ano DESC, a.pmid DESC", ('int:' + busca_id, desde)).fetchall()
    saida = []
    for pmid, pmc, doi, titulo, resumo, ano, veiculo, autores, publicacoes, tipo, nivel, alertas, _ in linhas:
        if str(pmid) in conhecidos:
            continue
        primeiro = (autores or '').split(',')[0].strip()
        saida.append({'pmid': str(pmid), 'pmc': pmc, 'doi': doi, 'titulo': titulo, 'resumo': resumo, 'ano': ano, 'veiculo': veiculo,
                      'autores': autores or '', 'sobrenome': primeiro.rsplit(' ', 1)[0] if ' ' in primeiro else (primeiro or 'autor'),
                      'publicacoes': json.loads(publicacoes or '[]'), 'tipo': tipo, 'nivel': nivel, 'alertas': json.loads(alertas or '[]')})
        if len(saida) == limite:
            break
    return saida
