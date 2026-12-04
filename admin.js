// Tela de aprovação. Todo conteúdo vindo das propostas entra como texto, nunca como HTML.
import { el, NOMES } from './selos.js';

const $ = id => document.getElementById(id);
const data = iso => new Date(iso).toLocaleDateString('pt-BR');
const estado = texto => { $('estado').textContent = texto; };

async function api(corpo) {
  const r = await fetch('api/admin', corpo
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) }
    : undefined);
  const dados = await r.json().catch(() => ({ erro: 'A tela de admin não respondeu.' }));
  if (!r.ok) throw Object.assign(new Error(dados.erro ?? 'Erro.'), { status: r.status });
  return dados;
}

// abas no padrão ARIA, com a seleção seguindo o foco (guia "tabs")
const abas = [...document.querySelectorAll('[role="tab"]')];
const painelDe = aba => document.querySelector(`[role="tabpanel"][aria-labelledby="${aba.id}"]`);

function selecionar(escolhida) {
  for (const aba of abas) {
    const ativa = aba === escolhida;
    const painel = painelDe(aba);
    aba.setAttribute('aria-selected', String(ativa));
    aba.tabIndex = ativa ? 0 : -1;
    if (ativa) { painel.removeAttribute('hidden'); painel.tabIndex = 0; }
    else { painel.hidden = 'until-found'; painel.removeAttribute('tabindex'); }
  }
}

for (const [i, aba] of abas.entries()) {
  aba.addEventListener('click', () => selecionar(aba));
  aba.addEventListener('keydown', e => {
    const destino = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: abas.length - 1 }[e.key];
    if (destino === undefined) return;
    e.preventDefault();
    const outra = abas.at(destino % abas.length);
    selecionar(outra);
    outra.focus();
  });
  painelDe(aba).addEventListener('beforematch', () => selecionar(aba));
}

const contar = (id, nome, n) => { $(id).textContent = n ? `${nome} (${n})` : nome; };

function mostrarEntrada() {
  $('painel').hidden = true;
  selecionar(abas[0]);
  $('abertas').replaceChildren();
  $('decididas').replaceChildren();
  $('pedidos').replaceChildren();
  $('pedir').reset();
  $('entrar').hidden = false;
  $('senha').focus();
}

function falhou(e) {
  if (e.status === 401) mostrarEntrada();
  estado(e.message);
}

async function carregar(aviso = '') {
  estado('Carregando…');
  try {
    const { abertas, decididas, pedidos } = await api();
    $('entrar').hidden = true;
    $('painel').hidden = false;
    $('abertas').replaceChildren(...(abertas.length ? abertas.map(cartao) : [el('p', 'Nenhuma proposta esperando.', 'mut')]));
    $('decididas').replaceChildren(...(decididas.length ? decididas.map(decidida) : [el('li', 'Nenhuma ainda.', 'mut')]));
    $('pedidos').replaceChildren(...(pedidos === null
      ? [el('li', 'Não deu para ler os pedidos. A chave do GitHub precisa da permissão Issues (leitura e escrita).', 'destaque')]
      : pedidos.length ? pedidos.map(pedido) : [el('li', 'Nenhum pedido ainda.', 'mut')]));
    contar('aba-aprovacoes', 'Aprovações', abertas.length);
    contar('aba-temas', 'Pedidos de tema', pedidos?.filter(p => p.aberto).length ?? 0);
    estado(aviso || `${abertas.length} proposta(s) esperando decisão.`);
  } catch (e) {
    if (e.status === 401) { mostrarEntrada(); estado(aviso); } else estado(e.message);
  }
}

function decidida(d) {
  const li = el('li');
  li.append(el('strong', d.aprovada ? 'Aprovada' : 'Rejeitada'), ` em ${data(d.quando)}: ${d.titulo}`);
  if (d.comentario) li.append(el('p', 'Seu comentário: ' + d.comentario, 'preservar mut'));
  return li;
}

function pedido(p) {
  const li = el('li');
  li.append(el('strong', p.aberto ? 'Na fila' : 'Encerrado'), ` · pedido em ${data(p.criado)}`, el('p', p.texto, 'preservar'));
  if (p.retorno) li.append(el('p', p.retorno, 'preservar mut'));
  if (p.aberto) {
    const botao = el('button', 'Cancelar pedido', 'botao');
    botao.type = 'button';
    botao.addEventListener('click', async () => {
      botao.disabled = true;
      try {
        await api({ acao: 'cancelar', numero: p.numero });
        await carregar('Pedido cancelado.');
        $('titulo').focus();
      } catch (e) {
        botao.disabled = false;
        falhou(e);
      }
    });
    li.append(botao);
  }
  return li;
}

const selo = s => el('span', NOMES[s] ?? s, 'selo-nome selo-' + s);

function mudanca(a) {
  const bloco = el('section', '', 'mudanca');
  const linha = el('p');
  if (a.nova) linha.append('Pergunta nova. Selo: ', selo(a.selo.depois));
  else if (a.selo.antes === a.selo.depois) linha.append('Selo continua: ', selo(a.selo.depois));
  else linha.append('Selo muda de ', selo(a.selo.antes), ' para ', selo(a.selo.depois));
  bloco.append(el('h4', a.pergunta), linha);
  if (a.motivo) bloco.append(el('p', 'Motivo: ' + a.motivo));
  if (a.respostaAoComentario) bloco.append(el('p', 'Resposta ao seu comentário: ' + a.respostaAoComentario, 'destaque'));
  if (a.justificativa) bloco.append(el('p', a.justificativa));
  if (a.fontesNovas.length) bloco.append(el('p', 'Fontes que entram: ' + a.fontesNovas.join(', ')));
  if (a.fontesRetiradas.length) bloco.append(el('p', 'Fontes que saem: ' + a.fontesRetiradas.join(', ')));
  if (a.campos.length) {
    const det = el('details');
    det.append(el('summary', `Textos que mudam (${a.campos.length})`));
    for (const c of a.campos) {
      det.append(el('p', c.nome, 'rotulo'));
      if (c.antes !== null) det.append(el('p', 'Antes: ' + c.antes, 'mut'));
      det.append(el('p', 'Depois: ' + c.depois));
    }
    bloco.append(det);
  }
  if (a.trechos.length) {
    const det = el('details');
    det.append(el('summary', `Trechos dos estudos usados na avaliação (${a.trechos.length})${a.certeza ? ' · certeza ' + a.certeza.replace('_', ' ') : ''}`));
    for (const t of a.trechos) {
      const q = el('blockquote', t.trecho, 'trecho');
      q.lang = 'en';
      det.append(el('p', `${t.oQue} (${t.fonte})`), q);
    }
    bloco.append(det);
  }
  return bloco;
}

function fonte(f) {
  const li = el('li');
  const titulo = el(f.url ? 'a' : 'span', f.titulo);
  if (f.url) titulo.href = f.url;
  li.append(el('strong', f.nova ? 'Fonte nova: ' : 'Fonte alterada: '), titulo, ` (${f.ano}) · nível ${f.nivel}`);
  if (f.resumo) li.append(el('p', f.resumo, 'mut'));
  return li;
}

function cartao(p) {
  const art = el('article', '', 'proposta');
  const id = 'p' + p.numero;
  const titulo = el('h3', p.titulo);
  titulo.id = id;
  art.setAttribute('aria-labelledby', id);
  art.append(titulo, el('p', `Criada em ${data(p.criada)}`, 'mut'));
  if (p.texto) art.append(el('p', p.texto, 'preservar'));
  if (p.problemas.length) {
    const aviso = el('div', '', 'destaque');
    const ul = el('ul');
    ul.append(...p.problemas.map(t => el('li', t)));
    aviso.append(el('strong', 'Não dá para aprovar:'), ul);
    art.append(aviso);
  }
  art.append(...p.afirmacoes.map(mudanca));
  if (p.fontes.length) {
    const ul = el('ul', '', 'cartoes');
    ul.append(...p.fontes.map(fonte));
    art.append(ul);
  }
  if (!p.afirmacoes.length && !p.fontes.length) art.append(el('p', 'Nenhuma resposta do site muda. É só relatório ou anotação.', 'mut'));
  const arquivos = el('details');
  const lista = el('ul');
  lista.append(...p.outros.map(n => el('li', n)));
  const ver = el('a', 'Ver proposta completa no GitHub');
  ver.href = p.url;
  arquivos.append(el('summary', 'Arquivos alterados'), lista, ver);
  art.append(arquivos);

  const aprovar = el('button', 'Aprovar', 'botao principal');
  aprovar.type = 'button';
  aprovar.hidden = p.problemas.length > 0;
  aprovar.addEventListener('click', () => confirmar(p, aprovar));
  const botoes = el('div', '', 'botoes');
  botoes.append(aprovar);
  art.append(botoes, rejeicao(p));
  return art;
}

function confirmar(p, botao) {
  const d = $('confirmar');
  const n = p.afirmacoes.length;
  $('confirmar-texto').textContent = `"${p.titulo}": ${n} pergunta(s) alterada(s). O site público é atualizado em alguns minutos.`;
  d.returnValue = '';
  d.addEventListener('close', async () => {
    if (d.returnValue !== 'sim') return;
    botao.disabled = true;
    estado('Publicando…');
    try {
      await api({ acao: 'aprovar', numero: p.numero, versao: p.versao });
      await carregar('Aprovada. O site atualiza em alguns minutos.');
    } catch (e) {
      botao.disabled = false;
      falhou(e);
    }
    $('titulo').focus();
  }, { once: true });
  d.showModal();
}

function rejeicao(p) {
  const det = el('details');
  const form = el('form', '', 'formulario');
  form.method = 'post';
  form.action = 'api/admin';
  const campo = el('textarea');
  campo.id = `motivo-${p.numero}`;
  campo.name = 'comentario';
  campo.required = true;
  campo.minLength = 10;
  campo.maxLength = 4000;
  campo.rows = 5;
  const rotulo = el('label', 'O que está ruim? (obrigatório, 10 caracteres ou mais)');
  rotulo.htmlFor = campo.id;
  const aviso = el('p', '', 'erro-campo');
  aviso.id = campo.id + '-erro';
  const icone = el('span', '✕ ');
  icone.setAttribute('aria-hidden', 'true');
  aviso.append(icone, 'Erro: escreva o motivo com pelo menos 10 caracteres.');
  campo.dataset.error = aviso.id;
  const enviar = el('button', 'Rejeitar e enviar comentário', 'botao');
  enviar.type = 'submit';
  form.append(rotulo, campo, aviso, enviar);
  form.addEventListener('submit', async e => {
    e.preventDefault();
    enviar.disabled = true;
    estado('Enviando…');
    try {
      await api({ acao: 'rejeitar', numero: p.numero, versao: p.versao, comentario: campo.value });
      await carregar('Rejeitada. O pesquisador lê o comentário na próxima checagem.');
      $('titulo').focus();
    } catch (erro) {
      enviar.disabled = false;
      falhou(erro);
    }
  });
  det.append(el('summary', 'Rejeitar'), form);
  return det;
}

// mantém aria-invalid e a mensagem de erro em sincronia com :user-invalid (guia "required-field-feedback")
function sincronizar(campo) {
  if (!campo.matches?.('input[data-error], textarea[data-error]')) return;
  let invalido = false;
  try { invalido = campo.matches(':user-invalid'); } catch { /* navegador sem :user-invalid */ }
  campo.setAttribute('aria-invalid', String(invalido));
  campo.dataset.ajuda ??= campo.getAttribute('aria-describedby') ?? '';
  const descricao = [invalido ? campo.dataset.error : '', campo.dataset.ajuda].filter(Boolean).join(' ');
  if (descricao) campo.setAttribute('aria-describedby', descricao);
  else campo.removeAttribute('aria-describedby');
}
for (const tipo of ['blur', 'invalid', 'change']) document.addEventListener(tipo, e => sincronizar(e.target), true);
document.addEventListener('input', e => { if (e.target.hasAttribute?.('aria-invalid')) sincronizar(e.target); });

$('entrar').addEventListener('submit', async e => {
  e.preventDefault();
  const botao = e.submitter;
  if (botao) botao.disabled = true;
  estado('Entrando…');
  try {
    await api({ acao: 'entrar', senha: $('senha').value });
    e.target.reset();
    await carregar();
    $('titulo').focus();
  } catch (erro) {
    estado(erro.message);
    $('senha').select();
  } finally {
    if (botao) botao.disabled = false;
  }
});
$('pedir').addEventListener('submit', async e => {
  e.preventDefault();
  const botao = e.submitter;
  if (botao) botao.disabled = true;
  estado('Enviando pedido…');
  try {
    await api({ acao: 'pedir', texto: $('tema-texto').value });
    e.target.reset();
    await carregar('Pedido na fila.');
  } catch (erro) {
    falhou(erro);
  } finally {
    if (botao) botao.disabled = false;
  }
});
$('ver-senha').addEventListener('click', e => {
  const mostrar = $('senha').type === 'password';
  $('senha').type = mostrar ? 'text' : 'password';
  e.currentTarget.setAttribute('aria-pressed', String(mostrar));
});
$('atualizar').addEventListener('click', () => carregar());
$('sair').addEventListener('click', async () => {
  try { await api({ acao: 'sair' }); mostrarEntrada(); estado('Você saiu.'); } catch (e) { falhou(e); }
});

carregar();
