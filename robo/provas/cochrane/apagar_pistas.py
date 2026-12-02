"""Apaga do texto de uma revisão Cochrane as marcas que entregam o grau de certeza.

Antes disto são retirados do artigo: resumo, resumo em linguagem simples, tabelas Summary of findings,
discussão, conclusões dos autores e apêndices.
"""
import re


def apagar_pistas(s):
    nivel = r'(?:very[ -]low|low|moderate|high)'
    s = re.sub(r'\([^()]*(?:certainty|quality (?:of )?(?:the )?evidence|[- ]quality evidence|GRADE)[^()]*\)', '', s, flags=re.I)
    s = re.sub(r'\[[^\[\]]*(?:certainty|[- ]quality evidence|GRADE)[^\[\]]*\]', '', s, flags=re.I)
    s = re.sub(r'(?:there (?:is|was) )?' + nivel + r'[- ](?:certainty|quality)(?: of)?(?: the)? evidence(?: (?:that|suggests?(?: that)?|from|of|for))?', '', s, flags=re.I)
    s = re.sub(r'(?:the )?evidence is (?:very )?uncertain (?:about|whether)(?: the effects? of)?', 'regarding', s, flags=re.I)
    frases = re.split(r'(?<=[.!?])\s+(?=[A-Z(])', s)
    frases = [f for f in frases if not re.search(r'certainty|\bGRADE|downgrad|quality of (?:the )?evidence|[- ]quality evidence', f, re.I)]
    s = ' '.join(frases)
    s = re.sub(r'\b(?:probably|likely|possibly) ', '', s)
    s = re.sub(r'\b(?:may|might) (?=(?:not )?(?:increase|improve|reduce|decrease|result|have|make|lead|slightly|be))', 'did ', s)
    return s
