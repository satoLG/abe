"""Testes sem rede da aplicação de uma avaliação ao catálogo: python robo/testes/rodada_test.py"""
import copy
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from unittest import mock
from pathlib import Path

ROBO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROBO))
from aplicar import aplicar, id_fonte  # noqa: E402
from publicacoes import acrescentar, entrada  # noqa: E402
from pubmed import desenho, ler_artigos  # noqa: E402
import rodada  # noqa: E402
from rodada import esqueletos  # noqa: E402

CATALOGO = ROBO.parent / 'catalogo'
XML = '''<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>111</PMID><Article><Journal><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue>
<ISOAbbreviation>J Test</ISOAbbreviation></Journal><ArticleTitle>A trial.</ArticleTitle><AuthorList><Author><LastName>Müller</LastName><Initials>A</Initials></Author></AuthorList>
<PublicationTypeList><PublicationType>Randomized Controlled Trial</PublicationType></PublicationTypeList></Article>
<CommentsCorrectionsList><CommentsCorrections RefType="RetractionIn"><RefSource>J Test. 2026</RefSource><PMID>222</PMID></CommentsCorrections></CommentsCorrectionsList></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pmc">PMC999</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>'''


class Aplicar(unittest.TestCase):
    def setUp(self):
        self.af = json.loads((CATALOGO / 'afirmacoes.json').read_text(encoding='utf-8'))
        self.fo = json.loads((CATALOGO / 'fontes.json').read_text(encoding='utf-8'))
        self.art = ler_artigos(ET.fromstring(XML))[0]
        self.fid = id_fonte(self.art, set())
        self.novas = {self.fid: {'artigo': self.art, 'temas': ['x'], 'afirmacoes': ['mais-horas']}}

    def avaliacao(self, responde=True, valido=True):
        resultado = {'avaliacoes': [{'id': 'mais-horas', 'motivo_da_mudanca': 'Motivo.', 'texto_para_o_site': {'porque': 'p', 'numeros': 'n', 'ressalva': 'r'},
                                     'fontes': [{'fonte': self.fid, 'responde': responde, 'evidencias': [{'trecho': 't'}], 'resumo_da_fonte': 'resumo'}]}]}
        veredito = [{'id': 'mais-horas', 'selo': 'promissor', 'valido': valido, 'certeza': 'baixa', 'direcao': 'favoravel', 'trechos': 1}]
        return aplicar(self.af, self.fo, resultado, veredito, self.novas, 'Claude Sonnet 5.5', '2026-12-09')

    def test_pubmed(self):
        self.assertEqual(self.art['nivel'], 'B')
        self.assertEqual(self.fid, 'muller-2026-111')
        self.assertEqual(self.art['alertas'][0]['tipo'], 'retratação')

    def test_muda_selo_com_historico_e_fonte(self):
        antes = self.af['versao']
        mudancas, recusadas = self.avaliacao()
        a = next(x for x in self.af['afirmacoes'] if x['id'] == 'mais-horas')
        self.assertEqual((len(mudancas), recusadas), (1, []))
        self.assertEqual(a['selo'], 'promissor')
        self.assertEqual(a['historico'][-1]['para'], 'promissor')
        self.assertIn(self.fid, a['fontes'])
        self.assertEqual(self.fo['fontes'][-1]['status_verificacao'], 'texto_lido')
        self.assertNotEqual(self.af['versao'], antes)

    def test_nada_muda_se_nao_responde_ou_trecho_falso(self):
        for kw in ({'responde': False}, {'valido': False}):
            self.setUp()
            copia = copy.deepcopy((self.af, self.fo))
            mudancas, recusadas = self.avaliacao(**kw)
            self.assertEqual(mudancas, [])
            self.assertEqual(len(recusadas), 1)
            self.assertEqual((self.af, self.fo), copia)

    def test_historico_publico(self):
        antes = copy.deepcopy((self.af, self.fo))
        self.assertIsNone(entrada(antes, (self.af, self.fo), '2026-12-09', 't', 'id'))
        self.avaliacao()
        e = entrada(antes, (self.af, self.fo), '2026-12-09', 'Rodada', 'id')
        self.assertEqual((e['perguntas'][0]['id'], e['perguntas'][0]['selo']), ('mais-horas', 'promissor'))
        self.assertIn('selo_antes', e['perguntas'][0])
        self.assertEqual(e['estudos'][0]['situacao'], 'novo, lido no texto completo')
        self.assertEqual(len(acrescentar({'publicacoes': [{'id': 'velha'}]}, e)['publicacoes']), 2)

    def test_pergunta_nova(self):
        novas, consultas = esqueletos({'afirmacoes': [
            {'id': 'Mais Horas', 'curta': 'c', 'texto': 'Pergunta de teste?', 'buscas': ['x[tiab]']},
            {'id': 'sem-busca', 'curta': 'c', 'texto': 'Outra?', 'buscas': []}]}, {'mais-horas'})
        self.assertEqual([a['id'] for a in novas], ['mais-horas-2'])
        self.assertEqual(consultas['mais-horas-2'], ['x[tiab]'])
        self.af['afirmacoes'] += novas
        estudo = {self.fid: {'artigo': self.art, 'temas': ['pedido'], 'afirmacoes': ['mais-horas-2']}}
        resultado = {'avaliacoes': [{'id': 'mais-horas-2', 'texto_para_o_site': {'porque': 'p', 'numeros': 'n', 'ressalva': 'r'},
                                     'fontes': [{'fonte': self.fid, 'responde': True, 'evidencias': [{'trecho': 't'}]}]}]}
        veredito = [{'id': 'mais-horas-2', 'selo': 'contra', 'valido': True, 'certeza': 'alta', 'direcao': 'contra', 'trechos': 1}]
        mudancas, recusadas = aplicar(self.af, self.fo, resultado, veredito, estudo, 'm', '2026-12-09')
        self.assertEqual((mudancas, recusadas), (['mais-horas-2: pergunta nova, selo Evidência contra.'], []))
        self.assertNotIn('historico', self.af['afirmacoes'][-1])

    def test_desenho_para_tema(self):
        self.assertEqual(desenho({**self.art, 'alertas': []}), ('ensaio_clinico', 'B'))
        self.assertIsNone(desenho(self.art))  # retratado
        solto = {'tipo': None, 'alertas': [], 'publicacoes': ['Journal Article']}
        self.assertEqual(desenho(solto), ('observacional', 'C'))
        self.assertIsNone(desenho({**solto, 'publicacoes': ['Editorial']}))

    def test_selecao_so_aceita_pmid_candidato_e_pede_pdf(self):
        art = {**self.art, 'alertas': [], 'pmc': None, 'resumo': 'r'}
        with mock.patch.object(rodada, 'candidatos_do_tema', return_value=[art]), \
                mock.patch.object(rodada, 'claude') as claude, \
                mock.patch.object(rodada, 'ler', return_value={'escolhas': {'p': ['999', '111', '111'], 'outra': ['111']}}):
            claude.return_value = Path('.')
            novas, sem_texto = rodada.reunir_estudos([{'id': 'p', 'texto': 't?', 'idade': 'todas'}], {'p': ['x']}, self.fo)
        self.assertEqual(novas, {})
        self.assertEqual(len(sem_texto), 1)


class FonteAcervo(unittest.TestCase):
    def test_buscas_viram_candidatos_do_acervo(self):
        import tempfile
        sys.path.insert(0, str(ROBO / 'acervo'))
        import acervo
        import temas
        with tempfile.TemporaryDirectory() as pasta:
            db = acervo.abrir(Path(pasta) / 'a.db')
            db.execute("INSERT INTO artigos (pmid, titulo, resumo, ano, autores, termos, tipo, nivel, retratado, atualizado, publicacoes, alertas) "
                       "VALUES (5, 'JASPER for preschool children with autism', '', 2019, 'Kasari C', '[]', 'ensaio_clinico', 'B', 0, 'x', '[]', '[]')")
            temas.marcar(db)
            buscas = [{'id': 'naturalistas', 'afirmacoes': ['naturalistas-comunicacao'], 'temas': []},
                      {'id': 'pais', 'afirmacoes': ['pais-interacao'], 'temas': []}]
            achados, lista = rodada.achar_no_acervo(db, buscas, set(), 2016)
            self.assertEqual([a['pmid'] for a in lista], ['5'])
            self.assertEqual(achados['5']['id'], 'naturalistas')
            db.close()


if __name__ == '__main__':
    unittest.main()
