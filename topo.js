// Cabeçalho que se recolhe e botão "voltar ao topo".
// Base: guias "shrinking-header-on-scroll" e "scroll-position-aware-elements" (Modern Web Guidance).

// Sentinela invisível: quando sai da tela, a página passou daquela altura. Dispensa ouvir cada rolagem.
function aoPassarDe(altura, avisar) {
  const marco = document.createElement('div');
  marco.className = 'marco';
  marco.style.blockSize = altura;
  marco.setAttribute('aria-hidden', 'true');
  document.body.prepend(marco);
  new IntersectionObserver(([e]) => avisar(!e.isIntersecting)).observe(marco);
}

// Onde há animação ligada à rolagem (e o movimento não está reduzido), o CSS recolhe o cabeçalho sozinho.
const peloCss = CSS.supports('(animation-timeline: scroll()) and (animation-range: 0% 100%)')
  && matchMedia('(prefers-reduced-motion: no-preference)').matches;
const topo = document.querySelector('.topo');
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
