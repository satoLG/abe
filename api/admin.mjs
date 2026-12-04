// Tela de aprovação: lista as propostas do pesquisador (pull requests "proposta/…") e aprova ou rejeita.
// Precisa de duas variáveis de ambiente: ADMIN_SENHA (16+ caracteres) e GITHUB_TOKEN_ABE.
import { createHash, createHmac, timingSafeEqual } from 'node:crypto';
import { arquivosProibidos, comparar } from './_proposta.mjs';

const REPO = 'satoLG/autismo-ciencia';
const BASE = 'main';
const PREFIXO = 'proposta/';
export const MARCA_REJEICAO = '<!-- abe:rejeicao -->';
export const MARCA_TEMA = '<!-- abe:tema -->';
const MAX_PEDIDOS = 10;
const COOKIE = '__Host-abe';
const DURACAO = 12 * 60 * 60;

const resposta = (corpo, status = 200, extra = {}) =>
  Response.json(corpo, { status, headers: { 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', ...extra } });
const erro = (mensagem, status) => resposta({ erro: mensagem }, status);

class Falha extends Error {
  constructor(mensagem, status = 400) { super(mensagem); this.status = status; }
}

function configuracao() {
  const senha = process.env.ADMIN_SENHA ?? '';
  const token = process.env.GITHUB_TOKEN_ABE ?? '';
  if (senha.length < 16 || !token) return null;
  return { senha, token, chave: createHash('sha256').update(`abe-sessao\0${senha}\0${token}`).digest() };
}

const resumo = s => createHash('sha256').update(s).digest();
const assinar = (chave, texto) => createHmac('sha256', chave).update(texto).digest('base64url');

function sessaoValida(request, { chave }) {
  const valor = (request.headers.get('cookie') ?? '').split(/;\s*/).find(c => c.startsWith(COOKIE + '='))?.slice(COOKIE.length + 1);
  const [expira, assinatura] = (valor ?? '').split('.');
  if (!expira || !assinatura || Number(expira) < Date.now() / 1000) return false;
  return timingSafeEqual(resumo(assinatura), resumo(assinar(chave, expira)));
}

const cookie = (valor, idade) => `${COOKIE}=${valor}; Path=/; Max-Age=${idade}; HttpOnly; Secure; SameSite=Strict`;

async function github(cfg, caminho, { method = 'GET', body, cru = false } = {}) {
  const r = await fetch(`https://api.github.com/repos/${REPO}${caminho}`, {
    method,
    headers: {
      Authorization: `Bearer ${cfg.token}`,
      Accept: cru ? 'application/vnd.github.raw+json' : 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'abe-admin',
    },
    body: body && JSON.stringify(body),
  });
  if (!r.ok) {
    if (r.status === 401 || r.status === 403) throw new Falha('O GitHub recusou o acesso. Confira a chave configurada.', 502);
    if (method === 'PUT' && (r.status === 405 || r.status === 409)) throw new Falha('A proposta não pode ser juntada: mudou ou conflita com o site atual. Atualize a página.', 409);
    throw new Falha(`O GitHub respondeu com erro ${r.status}.`, 502);
  }
  return cru ? r.text() : r.json();
}

const arquivo = async (cfg, caminho, ref) => JSON.parse(await github(cfg, `/contents/${caminho}?ref=${ref}`, { cru: true }));

const ehProposta = pr => pr.head.ref.startsWith(PREFIXO) && pr.head.repo?.full_name === REPO && pr.base.ref === BASE;

async function detalhar(cfg, pr) {
  const base = { numero: pr.number, titulo: pr.title, texto: pr.body ?? '', criada: pr.created_at, versao: pr.head.sha, url: pr.html_url };
  const c = await github(cfg, `/compare/${BASE}...${pr.head.sha}`);
  const arquivos = c.files ?? [];
  const problemas = arquivosProibidos(arquivos).map(f => `Mexe em arquivo fora do catálogo: ${f}`);
  if (arquivos.length >= 300) problemas.push('Proposta grande demais para conferir por aqui.');
  try {
    const origem = c.merge_base_commit.sha;
    const historico = arquivos.find(a => a.filename === 'catalogo/publicacoes.json');
    const ler = async ref => ({
      afirmacoes: await arquivo(cfg, 'catalogo/afirmacoes.json', ref),
      fontes: await arquivo(cfg, 'catalogo/fontes.json', ref),
      publicacoes: historico && !(ref === origem && historico.status === 'added') ? await arquivo(cfg, historico.filename, ref) : undefined,
    });
    const resultados = arquivos.filter(a => /^robo\/avaliacoes\/.*\/resultado\.json$/.test(a.filename) && a.status !== 'removed').slice(0, 10);
    const [antes, depois, ...avs] = await Promise.all([ler(origem), ler(pr.head.sha), ...resultados.map(a => arquivo(cfg, a.filename, pr.head.sha))]);
    const d = comparar({ antes, depois, avaliacoes: avs.flatMap(a => a.avaliacoes ?? []) });
    return { ...base, ...d, problemas: [...problemas, ...d.problemas], outros: arquivos.map(a => a.filename) };
  } catch (e) {
    if (e instanceof Falha) throw e;
    return { ...base, afirmacoes: [], fontes: [], outros: arquivos.map(a => a.filename), problemas: [...problemas, 'O catálogo desta proposta não pôde ser lido.'] };
  }
}

async function listar(cfg) {
  const [abertas, fechadas] = await Promise.all([
    github(cfg, `/pulls?state=open&base=${BASE}&per_page=30`),
    github(cfg, `/pulls?state=closed&base=${BASE}&sort=updated&direction=desc&per_page=30`),
  ]);
  const decididas = await Promise.all(fechadas.filter(ehProposta).slice(0, 8).map(async pr => {
    const item = { titulo: pr.title, aprovada: Boolean(pr.merged_at), quando: pr.merged_at ?? pr.closed_at, comentario: '' };
    if (!item.aprovada) {
      const comentarios = await github(cfg, `/issues/${pr.number}/comments?per_page=100`);
      item.comentario = comentarios.findLast(c => c.body.startsWith(MARCA_REJEICAO))?.body.slice(MARCA_REJEICAO.length).trim() ?? '';
    }
    return item;
  }));
  return { abertas: await Promise.all(abertas.filter(ehProposta).slice(0, 5).map(pr => detalhar(cfg, pr))), decididas, ...await pedidos(cfg) };
}

const ehPedido = i => !i.pull_request && Boolean(i.body?.startsWith(MARCA_TEMA));
const textoDoPedido = i => i.body.slice(MARCA_TEMA.length).trim();

// Falha aqui (chave sem permissão de Issues, por exemplo) não pode derrubar o resto da tela.
async function pedidos(cfg) {
  try {
    const todos = (await github(cfg, '/issues?state=all&sort=created&direction=desc&per_page=50')).filter(ehPedido);
    return {
      pedidos: await Promise.all(todos.slice(0, MAX_PEDIDOS).map(async i => {
        const comentarios = i.comments ? await github(cfg, `/issues/${i.number}/comments?per_page=100`) : [];
        return { numero: i.number, texto: textoDoPedido(i), criado: i.created_at, aberto: i.state === 'open', retorno: comentarios.at(-1)?.body ?? '' };
      })),
    };
  } catch (e) {
    if (!(e instanceof Falha)) throw e;
    return { pedidos: null };
  }
}

async function pedir(cfg, { texto }) {
  const pergunta = typeof texto === 'string' ? texto.trim() : '';
  if (pergunta.length < 10 || pergunta.length > 1000) throw new Falha('Escreva a pergunta com 10 a 1000 caracteres.');
  const abertos = (await github(cfg, '/issues?state=open&per_page=100')).filter(ehPedido);
  if (abertos.length >= MAX_PEDIDOS) throw new Falha('Há pedidos demais esperando. Cancele algum ou aguarde.', 409);
  const resumida = pergunta.replace(/\s+/g, ' ').slice(0, 80);
  await github(cfg, '/issues', { method: 'POST', body: { title: `Tema: ${resumida}`, body: `${MARCA_TEMA}\n${pergunta}` } });
  return { ok: true };
}

async function cancelar(cfg, { numero }) {
  if (!Number.isInteger(numero) || numero < 1) throw new Falha('Pedido inválido.');
  const i = await github(cfg, `/issues/${numero}`);
  if (i.state !== 'open' || !ehPedido(i)) throw new Falha('Esse pedido não está mais esperando.', 409);
  await github(cfg, `/issues/${numero}`, { method: 'PATCH', body: { state: 'closed', state_reason: 'not_planned' } });
  return { ok: true };
}

async function proposta(cfg, numero, versao) {
  if (!Number.isInteger(numero) || numero < 1) throw new Falha('Proposta inválida.');
  const pr = await github(cfg, `/pulls/${numero}`);
  if (pr.state !== 'open' || !ehProposta(pr)) throw new Falha('Essa proposta não está mais aberta.', 409);
  if (pr.head.sha !== versao) throw new Falha('A proposta mudou depois que você abriu a página. Atualize e leia de novo.', 409);
  return pr;
}

async function aprovar(cfg, { numero, versao }) {
  const pr = await proposta(cfg, numero, versao);
  const { problemas } = await detalhar(cfg, pr);
  if (problemas.length) throw new Falha('Há problemas que impedem a aprovação.', 409);
  await github(cfg, `/pulls/${numero}/merge`, { method: 'PUT', body: { sha: versao, merge_method: 'squash', commit_title: `${pr.title} (aprovada na tela de admin)` } });
  return { ok: true };
}

async function rejeitar(cfg, { numero, versao, comentario }) {
  const texto = typeof comentario === 'string' ? comentario.trim() : '';
  if (texto.length < 10 || texto.length > 4000) throw new Falha('Explique o motivo com 10 a 4000 caracteres.');
  await proposta(cfg, numero, versao);
  await github(cfg, `/issues/${numero}/comments`, { method: 'POST', body: { body: `${MARCA_REJEICAO}\n${texto}` } });
  await github(cfg, `/pulls/${numero}`, { method: 'PATCH', body: { state: 'closed' } });
  return { ok: true };
}

export default {
  async fetch(request) {
    const cfg = configuracao();
    if (!cfg) return erro('A tela de admin ainda não foi configurada neste ambiente.', 503);
    try {
      if (request.method === 'GET') {
        if (!sessaoValida(request, cfg)) return erro('Entre com a senha.', 401);
        return resposta(await listar(cfg));
      }
      if (request.method !== 'POST') return erro('Método não aceito.', 405);

      // só aceita envios feitos pela própria página
      const origem = request.headers.get('origin');
      if (!origem || new URL(origem).host !== request.headers.get('host')) return erro('Origem recusada.', 403);
      if (!request.headers.get('content-type')?.startsWith('application/json')) return erro('Formato recusado.', 415);
      const dados = await request.json().catch(() => null);
      if (!dados) return erro('Pedido inválido.', 400);

      if (dados.acao === 'entrar') {
        if (!timingSafeEqual(resumo(String(dados.senha ?? '')), resumo(cfg.senha))) {
          await new Promise(r => setTimeout(r, 1500));
          return erro('Senha incorreta.', 401);
        }
        const expira = String(Math.floor(Date.now() / 1000) + DURACAO);
        return resposta({ ok: true }, 200, { 'Set-Cookie': cookie(`${expira}.${assinar(cfg.chave, expira)}`, DURACAO) });
      }
      if (dados.acao === 'sair') return resposta({ ok: true }, 200, { 'Set-Cookie': cookie('', 0) });
      if (!sessaoValida(request, cfg)) return erro('A sessão acabou. Entre de novo.', 401);
      if (dados.acao === 'aprovar') return resposta(await aprovar(cfg, dados));
      if (dados.acao === 'rejeitar') return resposta(await rejeitar(cfg, dados));
      if (dados.acao === 'pedir') return resposta(await pedir(cfg, dados));
      if (dados.acao === 'cancelar') return resposta(await cancelar(cfg, dados));
      return erro('Ação desconhecida.', 400);
    } catch (e) {
      if (e instanceof Falha) return erro(e.message, e.status);
      console.error(e);
      return erro('Erro inesperado.', 500);
    }
  },
};
