import { el, medalha, NOMES } from './selos.js';

const $ = id => document.getElementById(id);
const porExtenso = iso => new Intl.DateTimeFormat('pt-BR', { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(iso));
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

try {
  const r = await fetch('catalogo/publicacoes.json');
  if (!r.ok) throw new Error(r.status);
  const { publicacoes } = await r.json();
  $('conta').textContent = plural(publicacoes.length, 'publicação.', 'publicações.');
  $('lista').append(...publicacoes.toReversed().map(publicacao));
} catch {
  $('conta').textContent = 'Não foi possível carregar o histórico.';
}

function publicacao(p) {
  const li = el('li', '', 'publicacao');
  const quando = el('time', porExtenso(p.data));
  quando.dateTime = p.data;
  li.append(quando, el('h2', p.titulo));
  // mudança de selo é o que mais importa: fica sempre à vista
  const comSelo = p.perguntas.filter(x => x.selo_antes);
  if (comSelo.length) li.append(lista(comSelo.map(mudancaDeSelo), 'entra'));
  const demais = p.perguntas.filter(x => !x.selo_antes);
  if (demais.length) li.append(grupo(plural(demais.length, 'pergunta criada ou atualizada', 'perguntas criadas ou atualizadas'), demais.map(pergunta)));
  if (p.estudos.length) li.append(grupo(plural(p.estudos.length, 'estudo no catálogo', 'estudos no catálogo'), p.estudos.map(estudo)));
  return li;
}

function lista(itens, cls) {
  const ul = el('ul', '', cls);
  ul.append(...itens);
  return ul;
}

function grupo(titulo, itens) {
  const d = el('details');
  d.open = itens.length <= 3;
  d.append(el('summary', titulo), lista(itens));
  return d;
}

function ligacao(texto, href) {
  const a = el('a', texto);
  a.href = href;
  return a;
}

function mudancaDeSelo(x) {
  const li = el('li', '', 'selo-' + x.selo);
  const quadro = el('span');
  quadro.append(ligacao(x.pergunta, 'evidencias#' + x.id), el('br'), `Selo: era ${NOMES[x.selo_antes]}, passou a `, el('span', NOMES[x.selo], 'selo-nome'), `. ${x.motivo ?? ''}`);
  li.append(medalha(x.selo), quadro);
  return li;
}

function pergunta(x) {
  const li = el('li');
  li.append(ligacao(x.pergunta, 'evidencias#' + x.id), ` (${x.nova ? 'pergunta nova' : x.partes.join(', ')}; selo: ${NOMES[x.selo]})`);
  return li;
}

function estudo(f) {
  const li = el('li');
  // a situação gravada diz o quanto foi lido; na página fica só se é novo ou atualizado
  const situacao = f.situacao.startsWith('novo') ? 'novo no catálogo' : 'ficha atualizada';
  li.append(ligacao(f.titulo, 'catalogo#' + f.id), ` (${f.ano ?? 's/d'}; ${situacao})`);
  return li;
}
