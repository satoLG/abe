// Alternância claro/escuro, segundo o guia "dark-mode-toggle" (Modern Web Guidance).
// Sem escolha salva, o site segue o sistema.
const CHAVE = 'color-scheme';
const meta = document.querySelector('meta[name="color-scheme"]');
const sistema = matchMedia('(prefers-color-scheme: dark)');

const ler = () => { try { return localStorage.getItem(CHAVE); } catch { return null; } };
const aplicar = valor => { meta.content = valor ?? 'light dark'; };

document.querySelector('.tema').addEventListener('click', () => {
  const atual = meta.content === 'light dark' ? (sistema.matches ? 'dark' : 'light') : meta.content;
  const alvo = atual === 'dark' ? 'light' : 'dark';
  const guardar = alvo === (sistema.matches ? 'dark' : 'light') ? null : alvo;
  try { guardar ? localStorage.setItem(CHAVE, guardar) : localStorage.removeItem(CHAVE); } catch { /* sem armazenamento */ }
  aplicar(guardar);
});

addEventListener('storage', e => { if (e.key === CHAVE) aplicar(ler()); });
