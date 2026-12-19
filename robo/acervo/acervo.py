"""Acervo local: tudo sobre autismo no PubMed desde 2016, e o texto completo do que é de acesso aberto.

Não usa nenhum modelo de linguagem. Só a API pública do NCBI e SQLite. Nenhum dado pessoal é enviado.

    python3 acervo.py resumos [--desde AAAA-MM] [--ate AAAA-MM]   registros e resumos, mês a mês
    python3 acervo.py novidades                                   o que entrou ou mudou desde a última vez
    python3 acervo.py textos [--limite N]                         texto completo do acesso aberto
    python3 acervo.py ciclo                                       tudo o que estiver pendente (para o cron)
    python3 acervo.py situacao                                    placar
    python3 acervo.py buscar "palavras"                           busca no acervo
    python3 acervo.py temas [--refazer]                           marca o tema de cada estudo (regras fixas, temas.py)
    python3 acervo.py mapa [--saida ARQUIVO]                      contagem por tema e ano, e as revisões de cada tema

Pode ser interrompido a qualquer momento: continua de onde parou.
"""
import argparse
import calendar
import json
import os
import shutil
import sqlite3
import sys
import time
import urllib.error
import zlib
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pubmed  # noqa: E402
import temas as marcador  # noqa: E402

BANCO = Path(os.environ.get('ABE_ACERVO', Path.home() / '.hermes/profiles/pesquisador/abe-dados/acervo.db'))
TRAVA_PESQUISADOR = Path.home() / '.hermes/logs/abe/cron.trava'
CONSULTA = '(autism[tiab] OR autistic[tiab] OR "autism spectrum disorder"[mh])'
ABERTO = ' AND pubmed pmc open access[filter]'
PRIMEIRO_ANO = 2016
TETO_BUSCA = 9999          # o PubMed não pagina além disso
LOTE = 200
ESPERAS = (5, 30, 120, 300)
PAUSA_EXTRA = 0.3          # soma-se à pausa de pubmed.pedir
DISCO_MINIMO = 20 * 1024 ** 3
FALHAS_SEGUIDAS = 20

ESQUEMA = """
CREATE TABLE IF NOT EXISTS artigos (
  pmid INTEGER PRIMARY KEY, pmc TEXT, doi TEXT, titulo TEXT NOT NULL, resumo TEXT NOT NULL,
  ano INTEGER, veiculo TEXT, autores TEXT, idioma TEXT, publicacoes TEXT, termos TEXT,
  tipo TEXT NOT NULL, nivel TEXT, retratado INTEGER NOT NULL, alertas TEXT,
  aberto INTEGER NOT NULL DEFAULT 0, texto_estado TEXT, tentativas INTEGER NOT NULL DEFAULT 0,
  atualizado TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS artigos_texto ON artigos (aberto, texto_estado);
CREATE TABLE IF NOT EXISTS textos (pmid INTEGER PRIMARY KEY, texto BLOB NOT NULL, caracteres INTEGER NOT NULL, baixado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meses (mes TEXT PRIMARY KEY, encontrados INTEGER NOT NULL, feito TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS busca USING fts5 (titulo, resumo, content='artigos', content_rowid='pmid',
  tokenize='porter unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS artigos_ai AFTER INSERT ON artigos BEGIN
  INSERT INTO busca (rowid, titulo, resumo) VALUES (new.pmid, new.titulo, new.resumo); END;
CREATE TRIGGER IF NOT EXISTS artigos_au AFTER UPDATE OF titulo, resumo ON artigos BEGIN
  INSERT INTO busca (busca, rowid, titulo, resumo) VALUES ('delete', old.pmid, old.titulo, old.resumo);
  INSERT INTO busca (rowid, titulo, resumo) VALUES (new.pmid, new.titulo, new.resumo); END;
"""

agora = lambda: datetime.now(timezone.utc).isoformat(timespec='seconds')


def abrir(caminho=BANCO):
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(caminho, timeout=60)
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript(ESQUEMA)
    return db


def ler_meta(db, chave):
    linha = db.execute('SELECT valor FROM meta WHERE chave=?', (chave,)).fetchone()
    return linha[0] if linha else None


def gravar_meta(db, chave, valor):
    with db:
        db.execute('INSERT INTO meta VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor', (chave, str(valor)))


def fora_de_pico(momento=None):
    """Janela que o NCBI pede para trabalhos grandes: fim de semana, ou 21h às 5h no horário do leste dos EUA."""
    local = (momento or datetime.now(timezone.utc)).astimezone(ZoneInfo('America/New_York'))
    return local.weekday() >= 5 or local.hour >= 21 or local.hour < 5


def ceder_a_vez():
    """Enquanto o pesquisador estiver rodando, o acervo espera, para os dois não disputarem o limite do NCBI."""
    try:
        import fcntl
    except ImportError:
        return
    while TRAVA_PESQUISADOR.exists():
        with open(TRAVA_PESQUISADOR) as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(f, fcntl.LOCK_UN)
                return
            except BlockingIOError:
                pass
        time.sleep(60)


def pedir(rota, **parametros):
    ceder_a_vez()
    for espera in (*ESPERAS, None):
        try:
            time.sleep(PAUSA_EXTRA)
            raiz = pubmed.pedir(rota, **parametros)
            erro = raiz.find('.//ERROR')
            if rota == 'esearch.fcgi' and (raiz.find('./Count') is None or erro is not None):
                raise ValueError('busca recusada: ' + (erro.text if erro is not None and erro.text else 'sem contagem'))
            return raiz
        except (urllib.error.URLError, ET.ParseError, ValueError, TimeoutError, ConnectionError) as e:
            definitivo = isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429
            if espera is None or definitivo:
                raise
            print(f'  falha na API ({e}); nova tentativa em {espera}s', flush=True)
            time.sleep(espera)


def procurar(termo, inicio, fim, tipo_data='pdat'):
    """Todos os PMIDs do período. Divide o período quando passa do teto da API."""
    raiz = pedir('esearch.fcgi', db='pubmed', term=termo, datetype=tipo_data, retmax=TETO_BUSCA,
                 mindate=inicio.strftime('%Y/%m/%d'), maxdate=fim.strftime('%Y/%m/%d'))
    total = int(raiz.findtext('./Count'))
    if total <= TETO_BUSCA:
        return [int(e.text) for e in raiz.findall('./IdList/Id')]
    if inicio >= fim:
        raise RuntimeError(f'{total} registros em um único dia ({inicio}); a busca precisa ser dividida de outro jeito')
    meio = inicio + (fim - inicio) // 2
    return sorted(set(procurar(termo, inicio, meio, tipo_data)) | set(procurar(termo, meio + timedelta(days=1), fim, tipo_data)))


def classificar(art):
    tipos = set(art['publicacoes'])
    if tipos & {'Guideline', 'Practice Guideline'}:
        return 'diretriz', None
    if art['tipo']:
        return art['tipo'], art['nivel']
    if 'Clinical Trial Protocol' in tipos:
        return 'protocolo', None
    if tipos & {'Comment', 'Editorial', 'Letter', 'News'}:
        return 'opiniao', None
    if 'Review' in tipos:
        return 'revisao_narrativa', None
    return 'outro', None


def registros(raiz):
    """Junta o que pubmed.ler_artigos devolve com idioma e termos MeSH, e o tipo usado no acervo."""
    for no, art in zip(raiz.findall('./PubmedArticle'), pubmed.ler_artigos(raiz)):
        tipo, nivel = classificar(art)
        retratado = 'Retracted Publication' in art['publicacoes'] or any(a['tipo'] == 'retratação' for a in art['alertas'])
        yield {
            'pmid': int(art['pmid']), 'pmc': art['pmc'], 'doi': art['doi'], 'titulo': art['titulo'], 'resumo': art['resumo'],
            'ano': art['ano'], 'veiculo': art['veiculo'], 'autores': art['autores'],
            'idioma': no.findtext('./MedlineCitation/Article/Language'),
            'publicacoes': json.dumps(art['publicacoes'], ensure_ascii=False),
            'termos': json.dumps([pubmed.limpo(t) for t in no.findall('./MedlineCitation/MeshHeadingList/MeshHeading/DescriptorName')], ensure_ascii=False),
            'tipo': tipo, 'nivel': nivel, 'retratado': int(retratado),
            'alertas': json.dumps(art['alertas'], ensure_ascii=False), 'atualizado': agora(),
        }


def guardar(db, novos):
    colunas = ('pmid pmc doi titulo resumo ano veiculo autores idioma publicacoes termos '
               'tipo nivel retratado alertas atualizado').split()
    sql = (f"INSERT INTO artigos ({', '.join(colunas)}) VALUES ({', '.join(':' + c for c in colunas)}) "
           f"ON CONFLICT(pmid) DO UPDATE SET {', '.join(f'{c}=excluded.{c}' for c in colunas[1:])}")
    with db:
        db.executemany(sql, novos)


def baixar_registros(db, pmids):
    for i in range(0, len(pmids), LOTE):
        raiz = pedir('efetch.fcgi', db='pubmed', id=','.join(map(str, pmids[i:i + LOTE])), retmode='xml')
        guardar(db, list(registros(raiz)))


def marcar_abertos(db, pmids):
    with db:
        db.executemany('UPDATE artigos SET aberto=1 WHERE pmid=?', ((p,) for p in pmids))


def meses(desde, ate):
    ano, mes = desde
    while (ano, mes) <= ate:
        yield ano, mes
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)


def resumos(db, desde=None, ate=None, so_na_janela=False):
    """Preenchimento inicial. Devolve True quando todos os meses pedidos estão feitos."""
    hoje = date.today()
    feitos = {m for (m,) in db.execute('SELECT mes FROM meses')}
    for ano, mes in meses(desde or (PRIMEIRO_ANO, 1), ate or (hoje.year, 12)):
        chave = f'{ano}-{mes:02}'
        if chave in feitos:
            continue
        if so_na_janela and not fora_de_pico():
            return False
        inicio, fim = date(ano, mes, 1), date(ano, mes, calendar.monthrange(ano, mes)[1])
        pmids = procurar(CONSULTA, inicio, fim)
        baixar_registros(db, pmids)
        marcar_abertos(db, procurar(CONSULTA + ABERTO, inicio, fim))
        with db:
            db.execute('INSERT OR REPLACE INTO meses VALUES (?, ?, ?)', (chave, len(pmids), agora()))
        print(f'{chave}: {len(pmids)} registros', flush=True)
    if not ler_meta(db, 'novidades_ate'):
        gravar_meta(db, 'novidades_ate', db.execute('SELECT substr(min(feito), 1, 10) FROM meses').fetchone()[0])
    return True


def conferir(db):
    """Compara o que foi guardado com a contagem do período inteiro, para saber se algum mês deixou buraco."""
    raiz = pedir('esearch.fcgi', db='pubmed', term=CONSULTA, datetype='pdat', retmax=0,
                 mindate=f'{PRIMEIRO_ANO}/01/01', maxdate=f'{date.today().year}/12/31')
    gravar_meta(db, 'total_no_pubmed', raiz.findtext('./Count'))
    gravar_meta(db, 'conferido', agora())


def novidades(db, hoje=None):
    hoje = hoje or date.today()
    ultimo = ler_meta(db, 'novidades_ate')
    if not ultimo:
        print('Antes das novidades é preciso terminar o preenchimento inicial (resumos).')
        return
    dia = date.fromisoformat(ultimo)  # repete o último dia: ele pode ter sido lido pela metade
    termo = f'{CONSULTA} AND {PRIMEIRO_ANO}:{hoje.year + 1}[dp]'
    while dia <= hoje:
        pmids = procurar(termo, dia, dia, 'mdat')
        baixar_registros(db, pmids)
        marcar_abertos(db, procurar(termo + ABERTO, dia, dia, 'mdat'))
        gravar_meta(db, 'novidades_ate', dia.isoformat())
        print(f'novidades de {dia}: {len(pmids)} registros', flush=True)
        dia += timedelta(days=1)
    gravar_meta(db, 'novidades_rodada', hoje.isoformat())
    conferir(db)


PENDENTES = """
SELECT pmid, pmc FROM artigos
WHERE aberto=1 AND pmc IS NOT NULL AND retratado=0
  AND (texto_estado IS NULL OR (texto_estado='erro' AND tentativas<3))
ORDER BY tentativas, CASE tipo WHEN 'diretriz' THEN 0 WHEN 'meta_analise' THEN 1 WHEN 'revisao_sistematica' THEN 2
  WHEN 'ensaio_clinico' THEN 3 ELSE 4 END, ano DESC, pmid DESC
LIMIT ?
"""


def textos(db, limite=None, so_na_janela=False):
    feitos = seguidas = 0
    while limite is None or feitos < limite:
        lote = db.execute(PENDENTES, (min(100, limite - feitos) if limite else 100,)).fetchall()
        if not lote:
            break
        for pmid, pmc in lote:
            if so_na_janela and not fora_de_pico():
                print(f'fim da janela fora de pico: {feitos} textos nesta rodada')
                return
            if shutil.disk_usage(BANCO.parent if BANCO.parent.exists() else Path.home()).free < DISCO_MINIMO:
                raise SystemExit('Parei: menos de 20 GB livres no disco.')
            try:
                raiz = pedir('efetch.fcgi', db='pmc', id=pmc.removeprefix('PMC'))
                corpo = raiz.find('.//body')
                texto = pubmed.para_texto(raiz) if corpo is not None else ''
                estado, seguidas = ('ok' if texto else 'sem_corpo'), 0
            except Exception as e:  # um artigo com problema não pode parar a fila
                texto, estado, seguidas = '', 'erro', seguidas + 1
                print(f'  {pmc}: {e}', flush=True)
            with db:
                if estado == 'ok':
                    db.execute('INSERT OR REPLACE INTO textos VALUES (?, ?, ?, ?)', (pmid, zlib.compress(texto.encode()), len(texto), agora()))
                db.execute('UPDATE artigos SET texto_estado=?, tentativas=tentativas+1 WHERE pmid=?', (estado, pmid))
            feitos += 1
            if seguidas >= FALHAS_SEGUIDAS:
                raise SystemExit(f'Parei: {seguidas} falhas seguidas.')
            if feitos % 500 == 0:
                print(f'{feitos} textos nesta rodada', flush=True)
    print(f'textos: {feitos} nesta rodada', flush=True)


def ciclo(db):
    if not fora_de_pico():
        return
    primeira = not ler_meta(db, 'conferido')
    if not resumos(db, so_na_janela=True):
        return
    if primeira:
        conferir(db)
    rodada = ler_meta(db, 'novidades_rodada')
    if not primeira and (not rodada or date.today() - date.fromisoformat(rodada) >= timedelta(days=7)):
        novidades(db)
    if db.execute(PENDENTES, (1,)).fetchone():
        textos(db, so_na_janela=True)
    marcador.marcar(db)  # só local, sem rede: marca o tema do que entrou


def situacao(db):
    um = lambda sql: db.execute(sql).fetchone()[0]
    print(f"registros guardados: {um('SELECT count(*) FROM artigos')} (PubMed no período: {ler_meta(db, 'total_no_pubmed') or 'não conferido'})")
    print(f"meses feitos: {um('SELECT count(*) FROM meses')}")
    print(f"""com resumo: {um("SELECT count(*) FROM artigos WHERE resumo<>''")}""")
    print(f"de acesso aberto: {um('SELECT count(*) FROM artigos WHERE aberto=1')}")
    for estado, n in db.execute("SELECT coalesce(texto_estado, 'na fila'), count(*) FROM artigos WHERE aberto=1 AND pmc IS NOT NULL GROUP BY 1"):
        print(f'  texto {estado}: {n}')
    print(f"retratados: {um('SELECT count(*) FROM artigos WHERE retratado=1')}")
    for tipo, n in db.execute('SELECT tipo, count(*) FROM artigos GROUP BY tipo ORDER BY 2 DESC'):
        print(f'  {tipo}: {n}')
    print(f"novidades lidas até: {ler_meta(db, 'novidades_ate') or '-'}")
    if Path(BANCO).exists():
        print(f'tamanho do banco: {Path(BANCO).stat().st_size / 1024 ** 2:.0f} MB')


def buscar(db, palavras, limite=10):
    consulta = ' '.join('"' + p.replace('"', '') + '"' for p in palavras.split())
    return db.execute('SELECT a.pmid, a.ano, a.tipo, a.titulo FROM busca JOIN artigos a ON a.pmid=busca.rowid '
                      'WHERE busca MATCH ? AND a.retratado=0 ORDER BY bm25(busca, 4.0, 1.0) LIMIT ?', (consulta, limite)).fetchall()


def texto_de(db, pmid):
    """Texto completo guardado no acervo, ou None."""
    linha = db.execute('SELECT texto FROM textos WHERE pmid=?', (int(pmid),)).fetchone()
    return zlib.decompress(linha[0]).decode() if linha else None


def mes_de(texto):
    ano, mes = texto.split('-')
    return int(ano), int(mes)


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument('modo', choices=['resumos', 'novidades', 'textos', 'ciclo', 'situacao', 'buscar', 'temas', 'mapa'])
    args.add_argument('palavras', nargs='?')
    args.add_argument('--desde', type=mes_de)
    args.add_argument('--ate', type=mes_de)
    args.add_argument('--limite', type=int)
    args.add_argument('--refazer', action='store_true', help='modo temas: marca tudo de novo')
    args.add_argument('--saida', help='modo mapa: arquivo JSON (padrão: na tela)')
    a = args.parse_args()
    db = abrir()
    if a.modo == 'resumos':
        resumos(db, a.desde, a.ate)
        if not a.desde and not a.ate:
            conferir(db)
    elif a.modo == 'novidades':
        novidades(db)
    elif a.modo == 'textos':
        textos(db, a.limite)
    elif a.modo == 'ciclo':
        ciclo(db)
    elif a.modo == 'temas':
        marcador.marcar(db, a.refazer)
    elif a.modo == 'mapa':
        dados = json.dumps(marcador.mapa(db), ensure_ascii=False, indent=1)
        if a.saida:
            Path(a.saida).write_text(dados + '\n', encoding='utf-8')
            print(f'mapa gravado em {a.saida}')
        else:
            print(dados)
    elif a.modo == 'buscar':
        for linha in buscar(db, a.palavras or ''):
            print(*linha, sep=' | ')
    else:
        situacao(db)


if __name__ == '__main__':
    main()
