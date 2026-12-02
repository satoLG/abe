// Descreve o que uma proposta muda, a partir dos próprios arquivos (não do texto que a acompanha),
// e aponta tudo que impede a aprovação.

export const SELOS = ['consolidado', 'promissor', 'debate', 'consenso', 'insuficiente', 'contra'];
const CATALOGO = ['catalogo/afirmacoes.json', 'catalogo/fontes.json', 'catalogo/publicacoes.json'];
const PERMITIDOS = [/^catalogo\/(afirmacoes|fontes|publicacoes)\.json$/, /^robo\/avaliacoes\/[\w./-]+\.json$/, /^robo\/propostas\/[\w.-]+\.md$/, /^robo\/correcoes\.md$/];
const CAMPOS = { texto: 'Pergunta', porque: 'Por quê', numeros: 'Números', ressalva: 'O que isto não diz', idade: 'Idade estudada', curta: 'Nome curto', tema: 'Tema' };

const igual = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const porId = lista => new Map((lista ?? []).map(x => [x.id, x]));

export function arquivosProibidos(arquivos) {
  return arquivos
    .filter(a => a.status === 'renamed' || (a.status === 'removed' && CATALOGO.includes(a.filename)) || !PERMITIDOS.some(r => r.test(a.filename)))
    .map(a => a.filename);
}

export function comparar({ antes, depois, avaliacoes = [] }) {
  const problemas = [];
  const trechos = new Map(avaliacoes.map(a => [a.id, a]));
  const fontesDepois = porId(depois.fontes.fontes);
  const fontesAntes = porId(antes.fontes.fontes);
  const afAntes = porId(antes.afirmacoes.afirmacoes);
  const afDepois = porId(depois.afirmacoes.afirmacoes);

  const publicadas = antes.publicacoes?.publicacoes ?? [];
  if (!igual((depois.publicacoes?.publicacoes ?? []).slice(0, publicadas.length), publicadas)) problemas.push('histórico de publicações antigo foi alterado');

  const afirmacoes = [];
  for (const [id, x] of afDepois) {
    const y = afAntes.get(id);
    if (!SELOS.includes(x.selo)) problemas.push(`${id}: selo desconhecido`);
    for (const campo of ['texto', 'porque', 'numeros', 'ressalva']) {
      if (!x[campo]?.trim()) problemas.push(`${id}: campo "${campo}" vazio`);
    }
    for (const f of x.fontes ?? []) {
      if (fontesDepois.get(f)?.status_verificacao !== 'texto_lido') problemas.push(`${id}: fonte ${f} sem texto completo lido`);
    }
    if (y && igual(x, y)) continue;
    if (y && x.selo !== y.selo) {
      const h = x.historico?.at(-1);
      if (!h || h.de !== y.selo || h.para !== x.selo || !h.motivo) problemas.push(`${id}: selo mudou sem registro no histórico`);
    }
    if (y && !igual((x.historico ?? []).slice(0, y.historico?.length ?? 0), y.historico ?? [])) problemas.push(`${id}: histórico antigo foi alterado`);
    const ev = trechos.get(id);
    afirmacoes.push({
      id,
      pergunta: x.texto,
      nova: !y,
      selo: { antes: y?.selo ?? null, depois: x.selo },
      motivo: y && x.selo !== y.selo ? x.historico?.at(-1)?.motivo ?? '' : '',
      campos: Object.entries(CAMPOS)
        .filter(([c]) => !y || x[c] !== y[c])
        .map(([c, nome]) => ({ nome, antes: y?.[c] ?? null, depois: x[c] ?? '' })),
      fontesNovas: (x.fontes ?? []).filter(f => !y?.fontes?.includes(f)),
      fontesRetiradas: (y?.fontes ?? []).filter(f => !x.fontes?.includes(f)),
      certeza: x.avaliacao?.certeza ?? null,
      justificativa: ev?.justificativa_simples ?? '',
      respostaAoComentario: ev?.resposta_ao_comentario ?? '',
      trechos: (ev?.fontes ?? []).flatMap(f => (f.evidencias ?? []).map(e => ({ fonte: f.fonte, oQue: e.o_que, trecho: e.trecho }))),
    });
  }
  for (const id of afAntes.keys()) if (!afDepois.has(id)) problemas.push(`${id}: pergunta removida`);
  for (const id of fontesAntes.keys()) if (!fontesDepois.has(id)) problemas.push(`${id}: fonte removida`);

  const fontes = [...fontesDepois.values()]
    .filter(f => !igual(f, fontesAntes.get(f.id)))
    .map(f => ({
      id: f.id, nova: !fontesAntes.has(f.id), titulo: f.titulo, ano: f.ano, nivel: f.nivel_evidencia,
      url: /^https:\/\//.test(f.url ?? '') ? f.url : null, status: f.status_verificacao, resumo: f.achados_via_busca ?? '',
    }));

  return { afirmacoes, fontes, problemas };
}
