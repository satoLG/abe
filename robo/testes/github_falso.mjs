// GitHub de mentira para testar a tela de admin sem rede: uma proposta aberta e uma rejeitada.
import { readFileSync } from 'node:fs';

const RAIZ = new URL('../../', import.meta.url);
const ler = c => JSON.parse(readFileSync(new URL(c, RAIZ), 'utf8'));
const HEAD = 'a'.repeat(40);
const ORIGEM = 'b'.repeat(40);

export function criarGitHub({ arquivosExtras = [], alterar, historico, semIssues = false } = {}) {
  const antes = { 'catalogo/afirmacoes.json': ler('catalogo/afirmacoes.json'), 'catalogo/fontes.json': ler('catalogo/fontes.json') };
  const depois = structuredClone(antes);
  if (historico) {
    antes['catalogo/publicacoes.json'] = { publicacoes: historico.antes };
    depois['catalogo/publicacoes.json'] = { publicacoes: historico.depois };
  }
  const alvo = depois['catalogo/afirmacoes.json'].afirmacoes.find(a => a.id === 'pais-linguagem');
  const fonte = { ...depois['catalogo/fontes.json'].fontes.find(f => f.status_verificacao === 'texto_lido'), id: 'fonte-de-teste', titulo: 'Estudo inventado só para teste <img src=x onerror=alert(1)>' };
  depois['catalogo/fontes.json'].fontes.push(fonte);
  (alvo.historico ??= []).push({ data: '2026-12-02', de: alvo.selo, para: 'promissor', motivo: 'Motivo de teste.' });
  Object.assign(alvo, { selo: 'promissor', porque: 'Texto novo de teste.', fontes: [...alvo.fontes, fonte.id] });
  alterar?.(depois);
  const resultado = { avaliacoes: [{ id: alvo.id, justificativa_simples: 'Justificativa de teste.', fontes: [{ fonte: fonte.id, evidencias: [{ o_que: 'Número de teste', trecho: 'This is a made up quote used only for testing the screen.' }] }] }] };
  const arquivos = [
    { filename: 'catalogo/afirmacoes.json', status: 'modified' },
    { filename: 'catalogo/fontes.json', status: 'modified' },
    { filename: 'robo/avaliacoes/2026-12-02/teste/resultado.json', status: 'added' },
    ...arquivosExtras,
  ];
  const repo = { full_name: 'satoLG/autismo-ciencia' };
  const pr = (number, extra) => ({
    number, title: 'Proposta de teste ' + number, body: 'Resumo da rodada de teste.\nSegunda linha.', created_at: '2026-12-02T10:00:00Z',
    html_url: 'https://github.com/exemplo', base: { ref: 'main' }, head: { ref: 'proposta/teste-' + number, sha: HEAD, repo },
    state: 'open', merged_at: null, ...extra,
  });
  const prs = [pr(7), pr(5, { state: 'closed', closed_at: '2026-12-01T10:00:00Z' })];
  const comentarios = { 5: [{ body: '<!-- abe:rejeicao -->\nO estudo citado é com crianças mais velhas.' }], 7: [] };
  const chamadas = [];
  const pedidos = [{ number: 11, state: 'open', created_at: '2026-12-04T10:00:00Z', comments: 0, body: '<!-- abe:tema -->\nPedido inventado: <b>tal coisa</b> ajuda?' }];
  const issues = () => [...pedidos, { number: 12, state: 'open', body: 'Issue comum, sem a marca.' }];

  async function responder(url, opcoes = {}) {
    const u = new URL(url);
    const caminho = u.pathname.replace('/repos/satoLG/autismo-ciencia', '');
    const metodo = opcoes.method ?? 'GET';
    const corpo = opcoes.body && JSON.parse(opcoes.body);
    chamadas.push({ metodo, caminho, corpo });
    let m;
    if (caminho === '/issues') {
      if (semIssues) return new Response('proibido', { status: 403 });
      if (metodo === 'POST') pedidos.push({ number: 13, state: 'open', created_at: '2026-12-04T11:00:00Z', comments: 0, ...corpo });
      return Response.json(issues());
    }
    if ((m = caminho.match(/^\/issues\/(\d+)$/))) {
      const i = issues().find(x => x.number === +m[1]);
      if (metodo === 'PATCH') Object.assign(i, corpo);
      return Response.json(i);
    }
    if (caminho === '/pulls') return Response.json(prs.filter(p => p.state === u.searchParams.get('state')));
    if (caminho.startsWith('/compare/')) return Response.json({ merge_base_commit: { sha: ORIGEM }, files: arquivos });
    if (caminho.startsWith('/contents/')) {
      const nome = caminho.slice('/contents/'.length);
      return Response.json(nome.startsWith('robo/') ? resultado : (u.searchParams.get('ref') === HEAD ? depois : antes)[nome]);
    }
    if ((m = caminho.match(/^\/pulls\/(\d+)\/merge$/))) {
      Object.assign(prs.find(p => p.number === +m[1]), { state: 'closed', merged_at: '2026-12-02T12:00:00Z' });
      return Response.json({ merged: true });
    }
    if ((m = caminho.match(/^\/pulls\/(\d+)$/))) {
      const p = prs.find(x => x.number === +m[1]);
      if (metodo === 'PATCH') Object.assign(p, corpo, { closed_at: '2026-12-02T12:00:00Z' });
      return Response.json(p);
    }
    if ((m = caminho.match(/^\/issues\/(\d+)\/comments$/))) {
      if (metodo === 'POST') comentarios[m[1]].push(corpo);
      return Response.json(comentarios[m[1]] ?? []);
    }
    return new Response('não existe', { status: 404 });
  }
  return { responder, chamadas, HEAD };
}
