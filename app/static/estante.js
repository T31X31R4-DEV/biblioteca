'use strict';
// A estante em 3D. A lombada de cada livro é um link comum da página (dá para clicar, arrastar, usar o teclado e o leitor de tela).
// Tudo o que fica atrás dela (topo, lateral, fundo e tábuas) é desenhado aqui, em perspectiva de verdade, a partir de onde está o seu olho: rolar a tela ou mexer o mouse muda o ângulo.

// ---------- peças
const SOM = new Set('mp3 m4a aac wav ogg oga opus flac wma amr aif aiff mid midi mp2'.split(' ')), FILME = new Set('mp4 m4v mov webm mkv avi wmv mpg mpeg 3gp ogv flv mts m2ts'.split(' '));
const sorte = n => { let x = (n * 2654435761) >>> 0; x ^= x >>> 15; return x / 4294967296; };      // sempre o mesmo tamanho para o mesmo livro
function livro(d, cor, h) {
  const t = d.titulo || d.nome, som = SOM.has(d.ext), filme = FILME.has(d.ext) || d.ext === 'ts' && cat(d.categoria).slug === 'midia', longo = t.length > 22;
  const s = sorte(d.id), pg = d.paginas || Math.max(1, d.tamanho / 60000);
  const larg = som ? 32 : filme ? 42 : Math.max(longo ? 44 : 0, Math.round(30 + Math.min(30, Math.log2(1 + pg) * 5) + s * 6)), alt = som ? 64 : filme ? 88 : Math.round(82 + sorte(d.id + 7) * 18);
  const tipo = som ? 'estojo som' : filme ? 'estojo filme' : `t${d.id % 4}`;
  return `<a class="livro ${tipo}${longo && !som ? ' longo' : ''}" href="${h}" draggable="false" data-livro data-cor="${esc(cor)}" data-larg="${larg}" data-alt="${alt}" title="${esc(t)}"><span>${esc(t)}</span>${som || filme ? `<i aria-label="${som ? 'áudio' : 'vídeo'}">${som ? '♪' : '▶'}</i>` : ''}</a>`;
}
const fechados = n => Array.from({ length: Math.min(n, 60) }, (_, i) => `<i class="livro liso" data-larg="${Math.round(26 + sorte(i + 3) * 26)}" data-alt="${Math.round(74 + sorte(i + 11) * 26)}"></i>`).join('');
const placa = (h, t, n, cor, extra = '') => `<div class="placa"><a href="${h}" draggable="false">${cor ? `<i class="lomba" data-cor="${esc(cor)}"></i>` : ''}<b>${esc(t)}</b><small>${n}</small></a>${extra}</div>`;

// lixeira de metal; com algo dentro, a tampa fica entreaberta e aparecem os papéis
const lixeira3D = (cheia = false) => `<svg class="lata ${cheia ? 'cheia' : ''}" viewBox="0 0 120 146" aria-hidden="true" focusable="false">
  <defs><linearGradient id="lt-corpo"><stop offset="0" stop-color="#4d5a64"/><stop offset=".16" stop-color="#93a3af"/><stop offset=".3" stop-color="#dfe8ee"/><stop offset=".48" stop-color="#9aa9b4"/><stop offset=".8" stop-color="#56636d"/><stop offset="1" stop-color="#36414a"/></linearGradient>
    <linearGradient id="lt-dentro" x2="0" y2="1"><stop offset="0" stop-color="#0c1115"/><stop offset="1" stop-color="#3b4750"/></linearGradient>
    <radialGradient id="lt-tampa" cx=".34" cy=".25" r=".8"><stop offset="0" stop-color="#eef4f8"/><stop offset=".45" stop-color="#a3b2bd"/><stop offset="1" stop-color="#4a5761"/></radialGradient>
    <radialGradient id="lt-chao"><stop offset="0" stop-color="#000" stop-opacity=".65"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient></defs>
  <ellipse cx="64" cy="133" rx="52" ry="11" fill="url(#lt-chao)"/>
  <ellipse cx="60" cy="42" rx="40" ry="11" fill="url(#lt-dentro)"/>
  <g class="papeis"><path d="M34 47 30 27l13-8 12 6 3 22z" fill="#f3efe4"/><path d="m30 27 13 4 12-6-4 12 7 10" fill="none" stroke="#b9b3a2" stroke-width="1.4"/><path d="M58 49 61 21l17-4 11 12-5 20z" fill="#dcd6c6"/><path d="m61 21 11 9 17-1-13 9 2 11" fill="none" stroke="#a39c89" stroke-width="1.4"/><path d="m45 50 5-17 15 1 4 16z" fill="#fffdf6"/></g>
  <path d="M20 42 29 128c1 6 15 10 31 10s30-4 31-10l9-86c0 6-18 11-40 11S20 48 20 42z" fill="url(#lt-corpo)"/>
  <g fill="none" stroke="#26313a" stroke-opacity=".55" stroke-width="2.4"><path d="M36 60 41 129M52 63l2 70M68 63l-2 70M84 60l-5 69"/><path d="M23.500 74c4 5 18 9 36.500 9s32.500-4 36.500-9M27 108c4 4 16 7 33 7s29-3 33-7"/></g>
  <g fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="1"><path d="M38 60 43 129M54 63l2 70M70 63l-2 70M86 60l-5 69"/></g>
  <path d="M20 42c0 6 18 11 40 11s40-5 40-11" fill="none" stroke="#e6eef3" stroke-width="3" stroke-linecap="round"/>
  <g class="tampa"><ellipse cx="60" cy="39" rx="43" ry="12" fill="#3a464f"/><path d="M17 36c0-9 19-17 43-17s43 8 43 17c0 7-19 12-43 12S17 43 17 36z" fill="url(#lt-tampa)"/><path d="M47 21c0-10 26-10 26 0" fill="none" stroke="#2f3a43" stroke-width="6" stroke-linecap="round"/><path d="M47 20c0-10 26-10 26 0" fill="none" stroke="#c9d5dd" stroke-width="2.500" stroke-linecap="round"/></g></svg>`;
const cesto = () => `<a id="lixo3d" href="#/filtro/lixeira" draggable="false" data-solta="lixeira" title="Lixeira: clique para ver, ou solte um livro aqui" aria-label="Lixeira, ${E.lixeira} ${E.lixeira === 1 ? 'documento' : 'documentos'}">${lixeira3D(E.lixeira > 0)}<span>${E.lixeira}</span></a>`;

// ---------- telas
async function telaEstante(id, pag = 0) {
  if (id) {
    const c = E.categorias.find(c => c.id === id); if (!c) throw new Error('categoria não encontrada');
    const por = 120, r = await api('docs?' + new URLSearchParams({ cat: id, pag, por })), n = Math.ceil(r.total / por);
    const pg = n > 1 ? `<div class="pag"><button data-estante="${pag - 1}" ${pag ? '' : 'disabled'}>Anterior</button><small>página ${pag + 1} de ${n}</small><button data-estante="${pag + 1}" ${pag + 1 < n ? '' : 'disabled'}>Próxima</button></div>` : '';
    return `<div class="cabeca"><h1>${esc(c.nome)}</h1><small>${r.total} ${r.total === 1 ? 'livro' : 'livros'}</small><a class="botao" href="#/estante">Todas as prateleiras</a>${formas('estante', id)}</div>${pg}
      <div class="movel um"><section data-solta="${id}">${placa('#/estante/' + id, c.nome, r.total, c.cor)}<div class="prateleira cheia" data-cat="${id}">${r.docs.map(d => livro(d, c.cor, '#/doc/' + d.id)).join('')}</div></section></div>${r.docs.length ? '' : '<p class="fraco">Prateleira vazia. Arraste um livro para “' + esc(c.nome) + '” ou espere chegar um documento desta categoria.</p>'}${pg}${cesto()}`;
  }
  const { livros } = await api('estante'), z = E.azkaban, cs = E.categorias.filter(c => c.total || !['midia', 'indeterminado'].includes(c.slug));
  const pecas = [];                                                // categorias pequenas dividem a largura, duas a duas, sem mudar a ordem
  for (let i = 0; i < cs.length; i++) {
    const meia = cs[i].total <= 9 && cs[i + 1] && cs[i + 1].total <= 9, baixa = meia ? !cs[i].total && !cs[i + 1].total : !cs[i].total;
    pecas.push([cs[i], meia, baixa]); if (meia) pecas.push([cs[++i], true, baixa]);
  }
  return `${avisos()}<div class="cabeca"><h1>Estante</h1><small>Clique num livro para abrir, ou arraste para outra prateleira</small>${formas('estante')}</div>
    <div class="movel">${pecas.map(([c, meia, baixa]) => `<section class="${meia ? 'meia' : ''}" data-solta="${c.id}">${placa('#/estante/' + c.id, c.nome, c.total, c.cor, c.proposta ? '<span class="selo alerta">proposta da K-ia</span>' : '')}<div class="prateleira ${baixa ? 'baixa' : ''}" data-cat="${c.id}">${(livros[c.id] || []).map(d => livro(d, c.cor, '#/doc/' + d.id)).join('')}</div></section>`).join('')}
    <section class="presos" data-solta="azkaban">${placa('#/azkaban', 'Azkaban', z.livros, '', `<span class="selo">${!z.existe ? 'sem senha ainda' : z.aberto ? 'aberta' : 'trancada'}</span>`)}<a class="prateleira cela ${z.aberto ? 'aberta' : ''}" href="#/azkaban" draggable="false" aria-label="Azkaban, prateleira trancada">${fechados(z.livros)}</a></section></div>${cesto()}`;
}

// ---------- o desenho
const FOCO = 1000, FUNDO = 165, CENAS = new WeakMap(), OLHO = { x: 0, y: 0 };
let pedido3D = 0, PUXADO = null;
const MADEIRA = { parede: ['#160e08', '#2b1c11'], lado: ['#3f2917', '#150d07'], chao: ['#94673f', '#452c19'], teto: ['#26180e', '#120a05'], frente: ['#9a6b42', '#6d4727', '#4a2f19'], veio: true };
const FERRO = { parede: ['#0c0f12', '#1b2126'], lado: ['#2a3238', '#0d1114'], chao: ['#56626b', '#20272c'], teto: ['#171c20', '#0a0d0f'], frente: ['#6b7780', '#454f57', '#2c343a'] };
const tom = (c, k, m = [16, 22, 27]) => { const v = parseInt((/^#[\da-f]{6}$/i.test(c) ? c : '#46525c').slice(1), 16); return `rgb(${[v >> 16, v >> 8 & 255, v & 255].map((x, i) => Math.round(x * k + m[i] * (1 - k))).join()})`; };
let VEIO = null;
function veio(g) {                                                 // os veios da madeira, sorteados uma vez
  if (!VEIO) {
    VEIO = document.createElement('canvas'); VEIO.width = 640; VEIO.height = 64; const v = VEIO.getContext('2d');
    for (let i = 0; i < 46; i++) { const y = sorte(i + 1) * 64, a = 2 + sorte(i + 50) * 3; v.strokeStyle = sorte(i + 90) > .4 ? `rgba(30,14,4,${.08 + sorte(i + 9) * .2})` : 'rgba(255,214,160,.10)'; v.lineWidth = .6 + sorte(i + 200) * 1.3; v.beginPath(); for (let x = 0; x <= 640; x += 16) v.lineTo(x, y + Math.sin(x / 640 * Math.PI * 2 + i) * a); v.stroke(); }
  }
  return g.createPattern(VEIO, 'repeat');
}
// mede uma vez onde está cada livro; o desenho usa só as contas
function mede(el) {
  const cs = getComputedStyle(el), fila = parseFloat(cs.getPropertyValue('--fila')), tabua = parseFloat(cs.getPropertyValue('--tabua')), R = fila + tabua, max = el.classList.contains('cheia') ? 1e6 : +cs.getPropertyValue('--max') * R;
  const ls = $$('.livro', el); ls.forEach(l => { l.hidden = false; });
  const pos = ls.map(l => [l, l.offsetLeft, l.offsetTop, l.offsetWidth, l.offsetHeight]), cabem = pos.filter(p => p[2] < max - 2);
  pos.filter(p => p[2] >= max - 2).forEach(p => { p[0].hidden = true; });      // o que não coube está na prateleira inteira
  let c = $('canvas', el); if (!c) { c = document.createElement('canvas'); c.setAttribute('aria-hidden', 'true'); el.prepend(c); }
  const w = el.clientWidth, h = el.clientHeight, e = Math.min(2, devicePixelRatio || 1);
  c.width = Math.round(w * e); c.height = Math.round(h * e); c.style.width = w + 'px'; c.style.height = h + 'px';
  const cena = { c, g: c.getContext('2d'), w, h, e, fila, tabua, R, n: Math.max(1, Math.round(h / R)), ferro: el.classList.contains('cela'), larg: el.offsetWidth,
    livros: cabem.map(([l, x, y, lw, lh]) => ({ l, x, y, w: lw, h: lh, f: Math.floor((y + lh) / R), cor: l.dataset.cor || '#39434b', estojo: l.classList.contains('estojo'), d: FUNDO * (l.classList.contains('estojo') ? .7 : .72 + sorte(Math.round(lw * 7 + x)) * .18) })) };
  CENAS.set(el, cena); return cena;
}
function desenha3D(el, r) {
  const s = CENAS.get(el) || mede(el), { g, w, fila, tabua, R } = s, m = s.ferro ? FERRO : MADEIRA, B = 10;
  const ex = $('#tela').getBoundingClientRect().left + $('#tela').clientWidth / 2 + OLHO.x * 170 - r.left, ey = innerHeight * .3 + OLHO.y * 60 - r.top;
  const P = (x, y, z) => { const k = FOCO / (FOCO + z); return [ex + (x - ex) * k, ey + (y - ey) * k]; };
  const face = (cor, ...ps) => { g.fillStyle = cor; g.beginPath(); for (const p of ps) g.lineTo(...P(...p)); g.closePath(); g.fill(); };
  const de = (a, b, cs) => { const d = g.createLinearGradient(...a, ...b); cs.forEach((c, i) => d.addColorStop(i / (cs.length - 1), c)); return d; };
  g.setTransform(s.e, 0, 0, s.e, 0, 0); g.clearRect(0, 0, w, s.h);
  for (let f = 0; f < s.n; f++) {
    const a = f * R, b = a + fila, x0 = B, x1 = w - B;
    g.save(); g.beginPath(); g.rect(x0, a, x1 - x0, fila); g.clip();
    face(de(P(x0, a, FUNDO), P(x0, b, FUNDO), m.parede), [x0, a, FUNDO], [x1, a, FUNDO], [x1, b, FUNDO], [x0, b, FUNDO]);
    face(de(P(x0, b, 0), P(x0, b, FUNDO), m.chao), [x0, b, 0], [x1, b, 0], [x1, b, FUNDO], [x0, b, FUNDO]);
    face(de(P(x0, a, 0), P(x0, a, FUNDO), m.teto), [x0, a, 0], [x1, a, 0], [x1, a, FUNDO], [x0, a, FUNDO]);
    face(de(P(x0, a, 0), P(x0, a, FUNDO), m.lado), [x0, a, 0], [x0, a, FUNDO], [x0, b, FUNDO], [x0, b, 0]);
    face(de(P(x1, a, 0), P(x1, a, FUNDO), m.lado), [x1, a, 0], [x1, a, FUNDO], [x1, b, FUNDO], [x1, b, 0]);
    const ls = s.livros.filter(o => o.f === f && o.l !== PUXADO).sort((p, q) => Math.abs(q.x + q.w / 2 - ex) - Math.abs(p.x + p.w / 2 - ex));      // de fora para o centro: o da frente cobre
    for (const o of ls) face('rgba(0,0,0,.38)', [o.x - 3, b, 0], [o.x + o.w + 7, b, 0], [o.x + o.w + 9, b, o.d + 8], [o.x - 1, b, o.d + 8]);
    for (const o of ls) {
      const X = o.x, Y = o.y, D = o.d, F = X + o.w, base = Y + o.h, l = F < ex ? F : X > ex ? X : null;
      if (l !== null) face(o.estojo ? de(P(l, Y, 0), P(l, Y, D), ['#39434c', '#12171b']) : de(P(l, Y, 0), P(l, Y, D), [tom(o.cor, .62), tom(o.cor, .28)]), [l, Y, 0], [l, Y, D], [l, base, D], [l, base, 0]);
      if (Y <= ey) continue;                                       // acima do olho, o topo não se vê
      if (o.estojo) {
        face(de(P(X, Y, 0), P(X, Y, D), ['#6a7883', '#2b343b']), [X, Y, 0], [F, Y, 0], [F, Y, D], [X, Y, D]);
        const c = X + o.w * .5; face('#0d1114', [c - .8, Y, 3], [c + .8, Y, 3], [c + .8, Y, D], [c - .8, Y, D]);
      } else {
        face(tom(o.cor, .9), [X, Y, 0], [F, Y, 0], [F, Y, D], [X, Y, D]);
        face(de(P(X, Y, 0), P(X, Y, D), ['#e9dfc6', '#9d9073']), [X + 3, Y, 4], [F - 3, Y, 4], [F - 3, Y, D], [X + 3, Y, D]);
        g.strokeStyle = 'rgba(110,92,60,.45)'; g.lineWidth = .7;
        for (let k = 1; k < 4; k++) { const x = X + 3 + (o.w - 6) * k / 4; g.beginPath(); g.moveTo(...P(x, Y, 5)); g.lineTo(...P(x, Y, D)); g.stroke(); }
      }
    }
    g.fillStyle = de([0, a], [0, a + 46], ['rgba(0,0,0,.55)', 'rgba(0,0,0,0)']); g.fillRect(x0, a, x1 - x0, 46);
    g.restore();
    g.fillStyle = de([0, b], [0, b + tabua], m.frente); g.fillRect(0, b, w, tabua);
    if (m.veio) { g.save(); g.translate(0, b); g.fillStyle = veio(g); g.fillRect(0, 0, w, tabua); g.restore(); }
    g.fillStyle = s.ferro ? '#9fabb3' : '#c79868'; g.fillRect(0, b, w, 1.2); g.fillStyle = 'rgba(0,0,0,.45)'; g.fillRect(0, b + tabua - 1.5, w, 1.5);
  }
  for (const x of [0, w - B]) { g.fillStyle = de([x, 0], [x + B, 0], x ? [m.frente[2], m.frente[1], m.frente[0]] : [m.frente[0], m.frente[1], m.frente[2]]); g.fillRect(x, 0, B, s.h); }
}
function pede3D() {
  if (pedido3D) return;
  pedido3D = requestAnimationFrame(() => {
    pedido3D = 0;
    for (const el of $$('.prateleira')) { const r = el.getBoundingClientRect(); if (r.bottom > -120 && r.top < innerHeight + 120) desenha3D(el, r); }
  });
}
function monta3D() { const ps = $$('.prateleira'); if (!ps.length) return; PUXADO = null; ps.forEach(mede); pede3D(); }
addEventListener('scroll', pede3D, { passive: true });
addEventListener('resize', () => { if ($$('.prateleira').some(el => CENAS.get(el)?.larg !== el.offsetWidth)) monta3D(); else pede3D(); });
const PARADO = matchMedia('(prefers-reduced-motion: reduce)');
addEventListener('pointermove', e => {
  if (!$('.prateleira')) return;
  const l = AR?.vivo ? AR.a : e.target.closest?.('a.livro') || null;      // o livro puxado sai do desenho: fica o vão
  if (l !== PUXADO) { PUXADO = l; pede3D(); }
  if (e.pointerType === 'mouse' && !PARADO.matches) { OLHO.x = e.clientX / innerWidth - .5; OLHO.y = e.clientY / innerHeight - .5; pede3D(); }
}, { passive: true });
document.addEventListener('focusin', e => { const l = e.target.closest?.('a.livro'); if (l && l.matches(':focus-visible')) { PUXADO = l; pede3D(); } });

// ---------- arrastar e soltar entre prateleiras, na lista ou no menu
let AR = null, SEGURA = 0, ENGOLE = 0;
const doArrasto = t => { const a = t.closest?.('a[data-livro], .docs a'), m = a?.getAttribute('href').match(/^#\/doc\/(\d+)$/); return m && !/^#\/filtro\/lixeira/.test(location.hash) ? { a, id: +m[1] } : null; };
addEventListener('dragstart', e => { if (e.target.closest?.('.docs a, .livro, .placa a, #lixo3d, a.cela')) e.preventDefault(); });      // o arrasto do navegador atrapalharia o nosso
addEventListener('pointerdown', e => {
  if (e.button || !e.isPrimary || AR) return;
  const o = doArrasto(e.target); if (!o) return;
  AR = { ...o, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, toque: e.pointerType !== 'mouse', vivo: false };
  if (AR.toque) SEGURA = setTimeout(() => { if (AR && !AR.vivo) { comecaArrasto(); navigator.vibrate?.(25); } }, 420);      // no celular: segurar e arrastar
});
function comecaArrasto() {
  const varios = !AR.a.matches('.livro') && (SEL.todos || SEL.ids.has(AR.id));
  AR.quais = varios ? SEL.todos ? { lista: JSON.parse(sessionStorage.getItem('lista')).q } : { ids: [...SEL.ids] } : { ids: [AR.id] };
  AR.n = varios ? SEL.todos ? +$('#selecao').dataset.total : SEL.ids.size : 1; AR.vivo = true;
  const g = AR.g = document.createElement('div'); g.id = 'fantasma'; g.setAttribute('aria-hidden', 'true');
  if (AR.a.matches('.livro')) { const c = AR.a.cloneNode(true); c.removeAttribute('href'); c.classList.remove('sai'); c.style.cssText = AR.a.style.cssText; g.append(c); g.style.setProperty('--fila', '214px'); }
  else { const p = document.createElement('p'); p.textContent = AR.n > 1 ? `${AR.n} documentos` : $('b', AR.a).textContent; g.append(p); }
  const d = document.createElement('small'); d.hidden = true; g.append(d); document.body.append(g);
  AR.a.classList.add('levado'); document.body.classList.add('arrastando'); PUXADO = AR.a; pede3D();
  if (!$('#lixo3d')) { const t = document.createElement('template'); t.innerHTML = cesto(); AR.lixo = t.content.firstChild; $('#tela').append(AR.lixo); }
  anda(); segue3D();
}
function anda() {
  const g = AR.g, d = $('small', g); g.style.transform = `translate(${AR.x}px, ${AR.y}px)`;
  g.classList.toggle('esq', AR.x > innerWidth - 220);
  const t = document.elementFromPoint(AR.x, AR.y)?.closest('[data-solta]') || null;
  if (t !== AR.t) { AR.t?.classList.remove('alvo'); t?.classList.add('alvo'); AR.t = t; const v = t?.dataset.solta; d.hidden = !v; d.textContent = !v ? '' : v === 'lixeira' ? 'Lixeira' : v === 'azkaban' ? 'Azkaban' : cat(+v).nome; }
}
function segue3D() {                                               // perto da borda, a tela (ou o menu) rola sozinha
  if (!AR?.vivo) return;
  const m = $('#estantes'), r = m.getBoundingClientRect(), dentro = AR.x < r.right && r.width, cima = dentro ? r.top + 60 : 130, baixo = innerHeight - 90;
  const v = AR.t?.id === 'lixo3d' ? 0 : AR.y < cima ? (AR.y - cima) / 5 : AR.y > baixo ? (AR.y - baixo) / 5 : 0;
  if (v) { if (dentro) m.scrollTop += v; else scrollBy(0, v); anda(); }
  requestAnimationFrame(segue3D);
}
function fimArrasto() {
  clearTimeout(SEGURA); const a = AR; AR = null; if (!a?.vivo) return a;
  a.g.remove(); a.lixo?.remove(); a.a.classList.remove('levado'); a.t?.classList.remove('alvo'); document.body.classList.remove('arrastando'); PUXADO = null; pede3D();
  ENGOLE = Date.now(); return a;
}
addEventListener('pointermove', e => {
  if (!AR || !e.isPrimary) return;
  AR.x = e.clientX; AR.y = e.clientY;
  if (!AR.vivo) { const longe = Math.hypot(AR.x - AR.x0, AR.y - AR.y0); if (AR.toque ? longe > 10 : longe > 6) { if (AR.toque) fimArrasto(); else comecaArrasto(); } return; }
  anda();
});
addEventListener('touchmove', e => { if (AR?.vivo) e.preventDefault(); }, { passive: false });
addEventListener('contextmenu', e => { if (AR?.toque) e.preventDefault(); });
addEventListener('pointercancel', () => { if (AR) fimArrasto(); });
addEventListener('blur', () => { if (AR) fimArrasto(); });
addEventListener('keydown', e => { if (e.key === 'Escape' && AR?.vivo) { e.preventDefault(); fimArrasto(); avisa('Nada mudou de lugar'); } });
addEventListener('click', e => { if (ENGOLE && Date.now() - ENGOLE < 80) { e.preventDefault(); e.stopPropagation(); } ENGOLE = 0; }, true);      // soltar não é clicar
addEventListener('pointerup', e => {
  if (!AR || !e.isPrimary) return;
  const a = fimArrasto(), v = a?.vivo && a.t?.dataset.solta; if (!v) return;
  if (a.n === 1 && a.a.closest('[data-cat]')?.dataset.cat === v) return;      // soltou na mesma prateleira
  setTimeout(() => tenta(leva)(v, a.quais, a.n), 0);
});
// para: número da categoria, "lixeira" ou "azkaban". O botão Mover da lista usa o mesmo caminho.
async function leva(para, quais, n) {
  const y = scrollY, volta = async () => { SEL.ids.clear(); SEL.todos = false; PRONTAS.clear(); await mostra(); scrollTo(0, y); };
  if (para === 'azkaban') { const r = await prende(quais, n); if (!r) return; await volta(); return avisa(r.dito); }
  const lixo = para === 'lixeira', nome = lixo ? 'a lixeira' : `“${cat(+para).nome}”`;
  if ((lixo || n > 50) && !confirm(`Mover ${n} documento${n > 1 ? 's' : ''} para ${nome}?`)) return;
  const r = await (lixo ? api('excluir', quais) : api('mover', { categoria: +para, ...quais })); await volta();
  if (r.n && !lixo && quais.ids) for (const i of quais.ids) $(`.livro[href="#/doc/${i}"]`)?.classList.add('novo');
  avisa(r.n ? `${r.n} documento${r.n > 1 ? 's foram' : ' foi'} para ${nome}` : lixo ? 'Já estavam na lixeira' : 'Já estavam nesta categoria', r.n > 0 && (() => lixo ? api('desfazer-exclusao', { lote: r.lote }) : api('desfazer', {})));
}
