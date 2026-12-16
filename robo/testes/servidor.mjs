// Servidor local da tela de admin com GitHub de mentira. Uso: node robo/testes/servidor.mjs [porta]
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import admin from '../../api/admin.mjs';
import { criarGitHub } from './github_falso.mjs';

// valores só de teste local
process.env.ADMIN_SENHA = 'senha-de-teste-local-abe';
process.env.GITHUB_TOKEN_ABE = 'token-falso';
globalThis.fetch = criarGitHub().responder;

const raiz = fileURLToPath(new URL('../../', import.meta.url));
const config = JSON.parse(await readFile(join(raiz, 'vercel.json'), 'utf8'));
const tipos = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };
const porta = Number(process.argv[2] ?? 8791);

createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  const extras = /^\/(admin|admin\.html|admin\.js|api\/admin)$/.test(url.pathname)
    ? Object.fromEntries(config.headers[0].headers.map(h => [h.key, h.value])) : {};
  if (url.pathname === '/api/admin') {
    const partes = [];
    for await (const p of req) partes.push(p);
    const r = await admin.fetch(new Request(url, { method: req.method, headers: req.headers, body: partes.length ? Buffer.concat(partes) : undefined }));
    res.writeHead(r.status, { ...extras, ...Object.fromEntries(r.headers) });
    return res.end(Buffer.from(await r.arrayBuffer()));
  }
  // como o cleanUrls da Vercel: /pagina serve pagina.html e /pagina.html redireciona para /pagina
  if (url.pathname.endsWith('.html')) {
    res.writeHead(308, { Location: url.pathname.slice(0, -5).replace(/\/index$/, '/') + url.search });
    return res.end();
  }
  const caminho = url.pathname === '/' ? '/index.html' : extname(url.pathname) ? url.pathname : url.pathname + '.html';
  try {
    const corpo = await readFile(join(raiz, normalize(caminho)));
    res.writeHead(200, { ...extras, 'Content-Type': tipos[extname(caminho)] ?? 'application/octet-stream' });
    res.end(corpo);
  } catch {
    res.writeHead(404).end('não encontrado');
  }
}).listen(porta, 'localhost', () => console.log(`http://localhost:${porta}/admin`));
