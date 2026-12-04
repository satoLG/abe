// Testes da tela de aprovação: node --test robo/testes/admin.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import admin from '../../api/admin.mjs';
import { criarGitHub } from './github_falso.mjs';

process.env.ADMIN_SENHA = randomBytes(18).toString('base64url');
process.env.GITHUB_TOKEN_ABE = 'token-falso';
const URL_API = 'https://abe.test/api/admin';
const usar = opcoes => { const g = criarGitHub(opcoes); globalThis.fetch = g.responder; return g; };
const enviar = (corpo, cookie, cabecalhos = {}) => admin.fetch(new Request(URL_API, {
  method: 'POST', body: JSON.stringify(corpo),
  headers: { host: 'abe.test', origin: 'https://abe.test', 'content-type': 'application/json', ...(cookie && { cookie }), ...cabecalhos },
}));
const ver = cookie => admin.fetch(new Request(URL_API, { headers: cookie ? { cookie } : {} }));
const entrar = async () => (await enviar({ acao: 'entrar', senha: process.env.ADMIN_SENHA })).headers.get('set-cookie').split(';')[0];

test('sem sessão não vê nem decide', async () => {
  const g = usar();
  assert.equal((await ver()).status, 401);
  assert.equal((await enviar({ acao: 'aprovar', numero: 7, versao: g.HEAD })).status, 401);
  assert.equal((await ver('__Host-abe=9999999999.falsa')).status, 401);
  assert.equal(g.chamadas.length, 0);
});

test('senha errada é recusada', async () => {
  usar();
  const r = await enviar({ acao: 'entrar', senha: 'errada' });
  assert.equal(r.status, 401);
  assert.equal(r.headers.get('set-cookie'), null);
});

test('envio de outra origem é recusado', async () => {
  const g = usar();
  const c = await entrar();
  assert.equal((await enviar({ acao: 'aprovar', numero: 7, versao: g.HEAD }, c, { origin: 'https://outro.test' })).status, 403);
});

test('sem configuração fica desligada', async () => {
  const senha = process.env.ADMIN_SENHA;
  process.env.ADMIN_SENHA = 'curta';
  assert.equal((await ver()).status, 503);
  process.env.ADMIN_SENHA = senha;
});

test('lista mostra a mudança de selo e o comentário anterior', async () => {
  usar();
  const d = await (await ver(await entrar())).json();
  assert.equal(d.abertas.length, 1);
  assert.deepEqual(d.abertas[0].problemas, []);
  assert.equal(d.abertas[0].afirmacoes[0].selo.depois, 'promissor');
  assert.equal(d.abertas[0].afirmacoes[0].trechos.length, 1);
  assert.equal(d.decididas[0].comentario, 'O estudo citado é com crianças mais velhas.');
});

test('aprova a versão que foi vista', async () => {
  const g = usar();
  const r = await enviar({ acao: 'aprovar', numero: 7, versao: g.HEAD }, await entrar());
  assert.equal(r.status, 200);
  assert.equal(g.chamadas.find(c => c.caminho === '/pulls/7/merge').corpo.sha, g.HEAD);
});

test('não aprova versão diferente da vista', async () => {
  const g = usar();
  assert.equal((await enviar({ acao: 'aprovar', numero: 7, versao: 'c'.repeat(40) }, await entrar())).status, 409);
  assert.ok(!g.chamadas.some(c => c.caminho.endsWith('/merge')));
});

test('não aprova proposta que mexe no código do site', async () => {
  const g = usar({ arquivosExtras: [{ filename: 'api/admin.mjs', status: 'modified' }] });
  assert.equal((await enviar({ acao: 'aprovar', numero: 7, versao: g.HEAD }, await entrar())).status, 409);
  assert.ok(!g.chamadas.some(c => c.caminho.endsWith('/merge')));
});

test('não aprova selo sem registro no histórico', async () => {
  const g = usar({ alterar: d => { d['catalogo/afirmacoes.json'].afirmacoes[0].selo = 'consolidado'; } });
  assert.equal((await enviar({ acao: 'aprovar', numero: 7, versao: g.HEAD }, await entrar())).status, 409);
});

test('rejeitar exige comentário, grava e fecha', async () => {
  const g = usar();
  const c = await entrar();
  assert.equal((await enviar({ acao: 'rejeitar', numero: 7, versao: g.HEAD, comentario: 'ruim' }, c)).status, 400);
  assert.equal((await enviar({ acao: 'rejeitar', numero: 7, versao: g.HEAD, comentario: 'O número não bate com a tabela.' }, c)).status, 200);
  assert.match(g.chamadas.find(x => x.metodo === 'POST').corpo.body, /^<!-- abe:rejeicao -->\nO número/);
  assert.equal(g.chamadas.find(x => x.metodo === 'PATCH').corpo.state, 'closed');
});

test('recusa proposta que reescreve o histórico público', async () => {
  const arquivosExtras = [{ filename: 'catalogo/publicacoes.json', status: 'modified' }];
  const antiga = { id: 'x', titulo: 'Publicação antiga' };
  const g = usar({ arquivosExtras, historico: { antes: [antiga], depois: [{ ...antiga, titulo: 'Reescrita' }] } });
  const c = await entrar();
  const d = await (await ver(c)).json();
  assert.deepEqual(d.abertas[0].problemas, ['histórico de publicações antigo foi alterado']);
  assert.equal((await enviar({ acao: 'aprovar', numero: 7, versao: g.HEAD }, c)).status, 409);
});

test('aceita publicação acrescentada ao histórico', async () => {
  const arquivosExtras = [{ filename: 'catalogo/publicacoes.json', status: 'modified' }];
  usar({ arquivosExtras, historico: { antes: [{ id: 'x' }], depois: [{ id: 'x' }, { id: 'y' }] } });
  const d = await (await ver(await entrar())).json();
  assert.deepEqual(d.abertas[0].problemas, []);
});

test('pedido de tema entra na fila com a marca, e só pedido pode ser cancelado', async () => {
  const g = usar();
  const c = await entrar();
  assert.equal((await enviar({ acao: 'pedir', texto: 'curto' }, c)).status, 400);
  assert.equal((await enviar({ acao: 'pedir', texto: 'Vacina causa autismo?' }, c)).status, 200);
  assert.match(g.chamadas.find(x => x.metodo === 'POST').corpo.body, /^<!-- abe:tema -->\nVacina/);
  assert.deepEqual((await (await ver(c)).json()).pedidos.map(p => p.numero), [11, 13]);
  assert.equal((await enviar({ acao: 'cancelar', numero: 12 }, c)).status, 409);
  assert.equal((await enviar({ acao: 'cancelar', numero: 11 }, c)).status, 200);
});

test('chave sem permissão de Issues não derruba a tela', async () => {
  usar({ semIssues: true });
  const d = await (await ver(await entrar())).json();
  assert.equal(d.pedidos, null);
  assert.equal(d.abertas.length, 1);
});
