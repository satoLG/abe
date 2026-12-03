// Cabeçalho (menu que vira hambúrguer quando os links não cabem, nome que se recolhe) e botão "voltar ao topo".
// Base: guias "navbar", "shrinking-header-on-scroll" e "scroll-position-aware-elements" (Modern Web Guidance).

const topo = document.querySelector('.topo');
const linha = topo?.querySelector('.topo-linha');
const menu = topo?.querySelector('#menu');

// Links em linha só quando a linha inteira cabe; senão, popover. Sem script, fica sempre o popover.
if (linha && menu) {
  let medida = 0;
  const medir = () => {
    const largura = linha.clientWidth;
    if (!topo.classList.contains('largo') && largura <= medida) return; // recolhido: só remede se cresceu
    const aberto = menu.matches(':popover-open');
    topo.classList.add('medindo', 'largo');
    menu.removeAttribute('popover');
    const cabe = linha.scrollWidth <= linha.clientWidth;
    topo.classList.toggle('largo', cabe);
    if (!cabe) {
      menu.setAttribute('popover', 'auto');
      if (aberto) menu.showPopover();
    }
    medida = largura;
    requestAnimationFrame(() => topo.classList.remove('medindo'));
  };
  const observador = new ResizeObserver(medir);
  observador.observe(linha);
  document.fonts?.ready.then(medir);
}

// Sentinela invisível: quando sai da tela, a página passou daquela altura.
function aoPassarDe(altura, avisar) {
  const marco = document.createElement('div');
  marco.className = 'marco';
  marco.style.blockSize = altura;
  marco.setAttribute('aria-hidden', 'true');
  document.body.prepend(marco);
  new IntersectionObserver(([e]) => avisar(!e.isIntersecting)).observe(marco);
}

// Onde há animação ligada à rolagem (e o movimento não está reduzido), o CSS recolhe o nome sozinho.
const peloCss = CSS.supports('(animation-timeline: scroll()) and (animation-range: 0% 100%)')
  && matchMedia('(prefers-reduced-motion: no-preference)').matches;
if (topo && !peloCss) aoPassarDe('3rem', passou => topo.classList.toggle('rolou', passou));

const subir = document.createElement('button');
subir.type = 'button';
subir.className = 'subir';
subir.innerHTML = '<span class="escondido">Voltar ao topo</span><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/></svg>';
document.body.append(subir);

const titulo = document.getElementById('titulo');
const focarTitulo = () => titulo?.focus({ preventScroll: true });
subir.addEventListener('click', () => {
  scrollTo({ top: 0 }); // suave ou imediato conforme o CSS (respeita movimento reduzido)
  focarTitulo();
});
// se o botão some enquanto está com o foco, o foco não pode se perder
subir.addEventListener('focusout', e => { if (!e.relatedTarget && !subir.classList.contains('visivel')) focarTitulo(); });
aoPassarDe('60vh', passou => {
  const tinhaFoco = document.activeElement === subir;
  subir.classList.toggle('visivel', passou);
  if (!passou && tinhaFoco) focarTitulo();
});
