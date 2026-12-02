export const NOMES = {
  consolidado: 'Consolidado',
  promissor: 'Promissor',
  debate: 'Em debate',
  consenso: 'Consenso de especialistas',
  insuficiente: 'Sem evidência suficiente',
  contra: 'Evidência contra',
};

export const el = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};

export function medalha(selo) {
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('class', 'medalha');
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(NS, 'use');
  use.setAttribute('href', 'selos.svg#selo-' + selo);
  svg.append(use);
  return svg;
}
