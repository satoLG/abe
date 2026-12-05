"""Testes do acervo sem rede: python robo/testes/acervo_test.py"""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'acervo'))
import acervo  # noqa: E402

XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>111</PMID><Article>
<Journal><JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue><ISOAbbreviation>Rev X</ISOAbbreviation></Journal>
<ArticleTitle>Sleep interventions for autistic children.</ArticleTitle><Abstract><AbstractText>{resumo}</AbstractText></Abstract>
<Language>eng</Language><PublicationTypeList><PublicationType>{tipo}</PublicationType></PublicationTypeList></Article>
<MeshHeadingList><MeshHeading><DescriptorName>Sleep</DescriptorName></MeshHeading></MeshHeadingList></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pmc">PMC9</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""


def registro(resumo='Melatonin was studied.', tipo='Practice Guideline'):
    return list(acervo.registros(ET.fromstring(XML.format(resumo=resumo, tipo=tipo))))


class Acervo(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.db = acervo.abrir(Path(self.pasta.name) / 'a.db')

    def tearDown(self):
        self.db.close()
        self.pasta.cleanup()

    def test_guarda_classifica_e_busca(self):
        acervo.guardar(self.db, registro())
        self.assertEqual(self.db.execute('SELECT tipo, idioma, pmc FROM artigos').fetchone(), ('diretriz', 'eng', 'PMC9'))
        self.assertEqual(acervo.buscar(self.db, 'melatonin')[0][0], 111)

    def test_atualizar_preserva_texto_e_refaz_o_indice(self):
        acervo.guardar(self.db, registro())
        acervo.marcar_abertos(self.db, [111])
        self.db.execute("UPDATE artigos SET texto_estado='ok'")
        acervo.guardar(self.db, registro(resumo='Light therapy instead.', tipo='Retracted Publication'))
        self.assertEqual(self.db.execute('SELECT aberto, texto_estado, retratado FROM artigos').fetchone(), (1, 'ok', 1))
        self.db.execute("INSERT INTO busca (busca, rank) VALUES ('integrity-check', 1)")
        self.assertEqual(self.db.execute("SELECT count(*) FROM busca WHERE busca MATCH 'melatonin'").fetchone()[0], 0)

    def test_periodo_grande_e_dividido(self):
        def falso(rota, **p):
            um_dia = p['mindate'] == p['maxdate']
            total = 1 if um_dia else 20000
            return ET.fromstring(f"<r><Count>{total}</Count><IdList><Id>{int(p['mindate'][-2:])}</Id></IdList></r>")
        with mock.patch.object(acervo, 'pedir', falso):
            self.assertEqual(acervo.procurar('x', date(2020, 1, 1), date(2020, 1, 4)), [1, 2, 3, 4])

    def test_janela_fora_de_pico(self):
        try:
            acervo.ZoneInfo('America/New_York')
        except KeyError:
            self.skipTest('sem base de fusos neste sistema (Windows sem o pacote tzdata)')
        utc = lambda *a: datetime(*a, tzinfo=timezone.utc)
        self.assertTrue(acervo.fora_de_pico(utc(2026, 12, 5, 15)))   # sábado
        self.assertFalse(acervo.fora_de_pico(utc(2026, 12, 7, 15)))  # segunda, 10h no leste dos EUA
        self.assertTrue(acervo.fora_de_pico(utc(2026, 12, 8, 3)))    # segunda, 22h no leste dos EUA

    def test_texto_com_erro_volta_para_a_fila_ate_tres_vezes(self):
        acervo.guardar(self.db, registro())
        acervo.marcar_abertos(self.db, [111])
        with mock.patch.object(acervo, 'pedir', side_effect=OSError('rede')):
            for _ in range(4):
                acervo.textos(self.db, limite=1)
        self.assertEqual(self.db.execute('SELECT texto_estado, tentativas FROM artigos').fetchone(), ('erro', 3))


if __name__ == '__main__':
    unittest.main()
