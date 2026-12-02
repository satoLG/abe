"""Histórico público (catalogo/publicacoes.json): o que cada publicação mudou, calculado dos próprios arquivos."""

TEXTOS = ('porque', 'numeros', 'ressalva')


def entrada(antes, depois, data, titulo, pid):
    """antes/depois: (afirmacoes, fontes) já lidos do JSON. Devolve None se nada visível mudou."""
    af_antes = {a['id']: a for a in antes[0]['afirmacoes']} if antes[0] else {}
    fo_antes = {f['id']: f for f in antes[1]['fontes']} if antes[1] else {}
    perguntas = []
    for a in (depois[0]['afirmacoes'] if depois[0] else []):
        v = af_antes.get(a['id'])
        if v == a:
            continue
        item = {'id': a['id'], 'pergunta': a['texto'], 'selo': a['selo']}
        if v is None:
            item['nova'] = True
            perguntas.append(item)
            continue
        partes = []
        if v['selo'] != a['selo']:
            item['selo_antes'] = v['selo']
            ultimo = (a.get('historico') or [{}])[-1]
            if ultimo.get('para') == a['selo']:
                item['motivo'] = ultimo.get('motivo', '')
        if v['texto'] != a['texto']:
            partes.append('pergunta reescrita')
        if any(v.get(c) != a.get(c) for c in TEXTOS):
            partes.append('resposta atualizada')
        if set(a.get('fontes', [])) - set(v.get('fontes', [])):
            partes.append('estudo acrescentado')
        if not partes and 'selo_antes' not in item:
            if v.get('avaliacao') == a.get('avaliacao'):
                continue
            partes.append('reavaliada')
        item['partes'] = partes
        perguntas.append(item)
    estudos = []
    for f in (depois[1]['fontes'] if depois[1] else []):
        v = fo_antes.get(f['id'])
        if v == f:
            continue
        lido = f.get('status_verificacao') == 'texto_lido'
        if v is None:
            situacao = 'novo, lido no texto completo' if lido else 'novo no catálogo'
        elif lido and v.get('status_verificacao') != 'texto_lido':
            situacao = 'passou a lido no texto completo'
        else:
            situacao = 'ficha corrigida'
        estudos.append({'id': f['id'], 'titulo': f['titulo'], 'ano': f['ano'], 'situacao': situacao})
    if not (perguntas or estudos):
        return None
    return {'id': pid, 'data': data, 'titulo': titulo, 'perguntas': perguntas, 'estudos': estudos}


def acrescentar(historico, nova):
    """Só acrescenta: publicações antigas nunca são reescritas."""
    if nova:
        historico['publicacoes'].append(nova)
    return historico
