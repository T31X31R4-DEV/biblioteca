'use strict';
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const dia = d => d ? d.split('-').reverse().join('/') : '';
const hora = s => new Date(s * 1000).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
const tam = n => n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(0) + ' KB' : n < 1073741824 ? (n / 1048576).toFixed(1).replace('.', ',') + ' MB' : (n / 1073741824).toFixed(2).replace('.', ',') + ' GB';
let E = null, relogio, avisoT, ultima = '';

async function api(rota, corpo, metodo) {
  const r = await fetch('/api/' + rota, { method: metodo || (corpo ? 'POST' : 'GET'), credentials: 'same-origin', headers: { 'X-Biblioteca': '1', ...(corpo ? { 'Content-Type': 'application/json' } : {}) }, body: corpo ? JSON.stringify(corpo) : undefined });
  const j = await r.json().catch(() => ({}));
  if (r.status === 401) { porta(j.primeiro); throw new Error('entre com a senha'); }
  if (!r.ok) throw new Error(j.erro || 'não deu certo (HTTP ' + r.status + ')');
  return j;
}
let DESFAZ = null;                                                                // o que o botão Desfazer faz agora
function avisa(t, desfazer) {
  const a = $('#aviso'); a.textContent = t; a.classList.add('mostra');
  DESFAZ = desfazer || null;
  if (desfazer) { const b = document.createElement('button'); b.dataset.acao = 'desfaz'; b.textContent = 'Desfazer'; a.append(' ', b); }
  clearTimeout(avisoT); avisoT = setTimeout(() => { a.classList.remove('mostra'); a.textContent = ''; DESFAZ = null; }, desfazer ? 15000 : 4500);
}
const tenta = f => async (...a) => { try { return await f(...a); } catch (e) { avisa(e.message[0].toUpperCase() + e.message.slice(1)); } };
const cat = id => E.categorias.find(c => c.id === id) || { nome: 'Sem categoria', cor: '#64748b' };
function pinta(r = document) { $$('[data-cor]', r).forEach(e => e.style.setProperty('--cor', e.dataset.cor)); $$('[data-larg]', r).forEach(e => { e.style.setProperty('--larg', e.dataset.larg + 'px'); e.style.setProperty('--h', e.dataset.alt / 100); }); }

// ---------- entrada
function porta(primeiro) {
  clearInterval(relogio); $('#app').hidden = true;
  const p = $('#porta'); p.hidden = false;
  p.innerHTML = `<form><h1>Biblioteca</h1>${primeiro ? '<p>Primeiro acesso: crie a senha. O código aparece em <code>docker logs biblioteca</code>.</p><label>Código<input name="codigo" required autocomplete="off"></label>' : ''}
    <label>${primeiro ? 'Nova senha <small>10 caracteres ou mais</small>' : 'Senha'}<input type="password" name="senha" required ${primeiro ? 'minlength="10" autocomplete="new-password"' : 'autocomplete="current-password"'}></label>
    <p class="perigo" role="alert" hidden></p><button class="primario">${primeiro ? 'Criar senha e entrar' : 'Entrar'}</button></form>`;
  $('input', p).focus();
  $('form', p).onsubmit = async e => {
    e.preventDefault();
    try { await api(primeiro ? 'primeiro' : 'entrar', Object.fromEntries(new FormData(e.target))); p.hidden = true; comeca(); }
    catch (x) { const m = $('[role=alert]', p); m.hidden = false; m.textContent = x.message; }
  };
}

// ---------- estantes
function estantes() {
  const aqui = (location.hash || '#/').split('?')[0], l = (h, t, n, cor, solta) => `<a href="${h}" ${solta ? `data-solta="${solta}"` : ''} ${aqui === h ? 'aria-current="page"' : ''}>${cor ? `<i class="lomba" data-cor="${esc(cor)}"></i>` : ''}<span>${esc(t)}</span>${n !== undefined ? `<span>${n}</span>` : ''}</a>`;
  $('#estantes').innerHTML = l('#/', 'Todos os documentos', E.total) + l('#/estante', 'Estante') + l('#/azkaban', 'Azkaban', E.azkaban.livros, '', 'azkaban') + '<hr>' + E.categorias.filter(c => !c.proposta).map(c => l(ondeCat(c), c.nome, c.total, c.cor, c.id)).join('') + (E.categorias.some(c => c.proposta) ? '<p class="grupo">A K-ia propõe</p>' + E.categorias.filter(c => c.proposta).map(c => l('#/cat/' + c.id, c.nome, c.total, c.cor, c.id)).join('') : '') + '<hr>'
    + l('#/exames', 'Pedidos e resultados') + l('#/filtro/conferir', 'Para conferir', E.conferir) + (E.fila || aqui === '#/filtro/fila' ? l('#/filtro/fila', 'Na fila', E.fila) + (E.andamento.falta ? '<div class="trilho fino"><i></i></div>' : '') : '') + (E.espera || aqui === '#/filtro/espera' ? l('#/filtro/espera', 'Esperando a K-ia', E.espera) : '') + (E.erro ? l('#/filtro/erro', 'Com erro', E.erro) : '') + l('#/filtro/lixeira', 'Lixeira', E.lixeira, '', 'lixeira')
    + '<hr>' + l('#/categorias', 'Categorias') + l('#/backup', 'Backup') + l('#/api', 'API') + l('#/config', 'Configurações');
  pinta($('#estantes'));
  const i = $('#estantes .trilho i'), a = E.andamento; if (i) i.style.width = Math.max(1, a.feitos / (a.feitos + a.falta) * 100) + '%';
}
function avisos() {
  const a = [];
  if (E.mudando.para) a.push(`<b>Mudando os documentos para ${esc(E.mudando.para)}:</b> ${E.mudando.feito} de ${E.mudando.total}. Envios e backup voltam quando terminar.`);
  if (E.pasta) a.push(`<b>Pasta dos documentos fora do ar:</b> ${esc(E.pasta)}. Envios e backup estão parados.`);
  if (!E.kia && E.modo !== 'desligada') a.push('A K-ia ainda não está ligada: por enquanto a classificação é só por palavras-chave. <a href="#/config">Ligar a K-ia</a>');
  const b = E.backup;
  if (b.ultimo && !b.ultimo.ok) a.push(`<b>O último backup falhou:</b> ${esc(b.ultimo.texto)}. <a href="#/backup">Ver</a>`);
  else if (!b.ligado && E.total) a.push('O backup automático está desligado. <a href="#/backup">Configurar</a>');
  return a.map(t => `<div class="nota">${t}</div>`).join('');
}

// ---------- listas
const versao = d => d.versoes > 1 ? ` <span class="selo">versão ${d.versao} de ${d.versoes}</span>` : '';
function linha(d, extra = '') {
  const c = cat(d.categoria), est = { fila: 'na fila', lendo: 'lendo…', lido: 'lido, falta a K-ia', analisando: 'analisando…' }[d.estado];
  const selo = d.estado === 'erro' ? '<span class="selo erro">erro</span>' : est ? `<span class="selo">${est}</span>` : d.conferir ? '<span class="selo alerta">conferir</span>' : '';
  const trecho = c.slug === 'indeterminado' ? esc(d.leitura) : d.trecho ? esc(d.trecho).replace(/\x01/g, '<mark>').replace(/\x02/g, '</mark>') : esc((d.resumo || '').slice(0, 170));
  const html = `<a href="#/doc/${d.id}"><i class="lomba" data-cor="${esc(c.cor)}"></i><span class="meio"><b>${esc(d.titulo || d.nome)}${versao(d)}</b>
    <small>${[c.nome, d.pessoa, d.ext.toUpperCase(), tam(d.tamanho)].filter(Boolean).map(esc).join(', ')}</small>${trecho ? `<span class="trecho"><br>${trecho}</span>` : ''}</span>
    <span class="fim">${dia(d.data_doc) || `<small>enviado ${new Date(d.criado * 1000).toLocaleDateString('pt-BR')}</small>`}<br>${selo}</span></a>`;
  return extra !== '' ? `<div class="lin"><label class="cx"><input type="checkbox" data-sel="${d.id}" aria-label="Selecionar ${esc(d.titulo || d.nome)}"></label>${html}${extra || ''}</div>` : html;
}
async function telaLista(q, titulo, extra = '') {
  sessionStorage.setItem('lista', JSON.stringify({ q: Object.fromEntries(Object.entries(q).filter(([k, v]) => v && !['apagar', 'pag'].includes(k))), titulo, hash: location.hash || '#/' }));
  const r = await api('docs?' + new URLSearchParams(Object.fromEntries(Object.entries(q).filter(([k, v]) => v && k !== 'apagar'))));
  const pag = +(q.pag || 0), n = Math.ceil(r.total / (r.por_pagina || 50)), ligados = !!(q.de || q.ate || q.pessoa || q.cat && (q.filtro || q.q)), filtra = q.filtro !== 'lixeira' && (r.total > 5 || ligados || q.q);      // filtro ligado nunca some da tela
  const pagina = n > 1 ? `<div class="pag"><button data-pag="${pag - 1}" ${pag ? '' : 'disabled'}>Anterior</button><small>página ${pag + 1} de ${n}</small><button data-pag="${pag + 1}" ${pag + 1 < n ? '' : 'disabled'}>Próxima</button></div>` : '';
  return `${avisos()}<div class="cabeca"><h1>${esc(titulo)}</h1><small>${r.total} documento${r.total === 1 ? '' : 's'}</small>${extra}</div>
    ${q.filtro === 'fila' ? '<div id="andamento" class="folha"></div>' : q.filtro === 'espera' ? `<div class="nota">${E.andamento.kia_fora ? `A K-ia não está respondendo: ${esc(E.andamento.kia_fora)}. Tento de novo a cada minuto.` : 'Estes já foram lidos e aparecem na busca, com a categoria tirada das palavras-chave. A K-ia não conseguiu analisar; abra um para ver o motivo. Tento de novo sozinho.'}</div>` : ''}
    ${filtra ? `<form class="filtros" data-form="filtros">${q.q || q.filtro ? `<label>Categoria<br><select name="cat"><option value="">todas</option>${E.categorias.map(c => `<option value="${c.id}" ${+q.cat === c.id ? 'selected' : ''}>${esc(c.nome)}</option>`).join('')}</select></label>` : ''}
      ${E.pessoas.length ? `<label>Pessoa<br><select name="pessoa"><option value="">todas</option>${E.pessoas.map(p => `<option ${q.pessoa === p ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select></label>` : ''}
      <label>De<br><input type="date" name="de" value="${esc(q.de || '')}"></label><label>Até<br><input type="date" name="ate" value="${esc(q.ate || '')}"></label>${ligados ? '<button type="button" class="leve" data-acao="sem-filtro">Limpar filtros</button>' : ''}</form>` : ''}
    ${pagina}
    ${r.docs.length && q.filtro !== 'lixeira' ? `<div id="selecao" data-total="${r.total}"></div>` : ''}
    ${r.docs.length ? `<div class="docs">${r.docs.map(d => linha(d, q.apagar ? `<button class="perigo" data-exclui="${d.id}" data-certeza="Excluir “${esc(d.nome)}” de vez? Não vai para a lixeira.">Excluir</button>` : q.filtro === 'lixeira' ? '' : null)).join('')}</div>` : ligados ? `<div class="vazio"><b>Nenhum documento com estes filtros</b><p>${q.filtro === 'fila' && q.cat ? 'Documento novo só ganha categoria depois de analisado, então quase toda a fila ainda está sem categoria.' : 'Mude os filtros acima ou limpe todos.'}</p></div>` : q.q ? `<div class="vazio"><b>Nada encontrado para “${esc(q.q)}”</b><p>Tente menos palavras. Entre aspas procura a frase exata, e -palavra tira o que não interessa.</p></div>`
      : `<div class="vazio"><b>Nenhum documento aqui</b><p>${E.total ? 'Quando algo desta categoria chegar, aparece aqui.' : 'Arraste arquivos ou pastas para esta janela, ou use “Enviar documentos”.'}</p></div>`}
    ${pagina}`;
}

// ---------- lista ou estante: as duas mostram a mesma coisa, e o menu abre na que você usou por último
let FORMA = 'lista'; try { FORMA = localStorage.getItem('forma') || FORMA; } catch { }
const formas = (agora, id = '') => `<span class="formas" role="group" aria-label="Forma de ver"><a data-forma="lista" href="#/${id ? 'cat/' + id : ''}" ${agora === 'lista' ? 'aria-current="true"' : ''}>Lista</a><a data-forma="estante" href="#/estante${id ? '/' + id : ''}" ${agora === 'estante' ? 'aria-current="true"' : ''}>Estante</a></span>`;
const ondeCat = c => (FORMA === 'estante' && !c.proposta && c.slug !== 'indeterminado' ? '#/estante/' : '#/cat/') + c.id;
document.addEventListener('click', e => { const f = e.target.closest?.('[data-forma]'); if (f) { FORMA = f.dataset.forma; try { localStorage.setItem('forma', FORMA); } catch { } } }, true);

// ---------- Azkaban: a prateleira que só abre com a senha dela
let AZK = [];
async function telaAzkaban(id) {
  const z = E.azkaban = { ...E.azkaban };
  if (id && z.aberto) return telaPreso(id);
  const r = await api('azkaban'); Object.assign(z, { existe: r.existe, aberto: r.aberto, livros: r.livros }); AZK = r.itens;
  const cab = b => `<div class="cabeca"><h1>Azkaban</h1><small>${r.livros} ${r.livros === 1 ? 'livro' : 'livros'}</small>${b}</div>`;
  if (!r.existe) return `${cab('')}<form class="folha pilha estreita" data-form="azk-cria"><h2>Crie a senha de Azkaban</h2>
      <p>Tudo o que entrar aqui fica criptografado. Qualquer pessoa que já esteja na Biblioteca pode mandar um livro para cá, mas ver, baixar ou tirar, só com esta senha.</p>
      <label>Senha <small>10 caracteres ou mais, diferente da senha de entrada</small><input type="password" name="senha" required minlength="10" autocomplete="new-password"></label>
      <label>Repita a senha<input type="password" name="outra" required autocomplete="new-password"></label>
      <label class="marcar"><input type="checkbox" required><span>Entendi: se eu esquecer esta senha, ninguém recupera os livros, nem pelo backup</span></label>
      <div><button class="primario">Criar senha</button></div></form>`;
  const manda = '<button data-acao="azk-envia">Enviar para Azkaban</button>';
  if (!r.aberto) return `${cab(manda)}<div class="prateleira cela">${fechados(r.livros)}</div>
      <form class="folha pilha estreita" data-form="azk-abre"><label>Senha de Azkaban<input type="password" name="senha" required autocomplete="off"></label><div class="acoes"><button class="primario">Abrir</button></div></form>`;
  return `${cab(`${manda}<button class="primario" data-acao="azk-tranca">Trancar agora</button>`)}
    ${AZK.length ? `<div class="prateleira cheia cela aberta">${AZK.map(d => livro(d, '#56636e', '#/azkaban/' + d.id)).join('')}</div>` : '<div class="vazio"><b>Nenhum livro em Azkaban</b><p>Arraste arquivos para esta tela, ou use “Mandar para Azkaban” num documento da Biblioteca.</p></div>'}
    <p><small>Tranca sozinha depois de ${r.minutos} minutos sem uso, ou quando você sair.</small></p>
    <details class="folha"><summary>Trocar a senha de Azkaban</summary><form class="pilha" data-form="azk-senha"><div class="par"><label>Senha atual<input type="password" name="atual" required autocomplete="off"></label><label>Nova senha<input type="password" name="nova" required minlength="10" autocomplete="new-password"></label></div><div><button>Trocar</button></div></form></details>`;
}
async function telaPreso(id) {
  const d = await api('azkaban/' + id), base = `/api/azkaban/${id}`, t = d.titulo || d.nome, cx = `<div id="previa" data-id="azk${id}"><div class="vazio"><b>Abrindo…</b>${d.previa === 'texto' ? '' : '<p>Pode levar alguns segundos: nada fica guardado em disco.</p>'}</div></div>`;
  if (d.previa) PREVIA = { id: 'azk' + id, base: `azkaban/${id}`, tipo: d.previa === 'pdf' ? 'paginas' : d.previa, texto: '', ext: d.ext, nome: d.nome, preso: true };
  const ver = d.midia ? `<${d.midia} controls preload="metadata" src="${base}/arquivo?ver=1"></${d.midia}>` : d.imagem ? `<img src="${base}/imagem" alt="${esc(t)}">` : d.previa ? cx : '<div class="vazio"><b>Sem pré-visualização</b><p>Use Baixar.</p></div>';
  return `<nav class="vizinhos"><a href="#/azkaban">← Voltar para Azkaban</a><button data-acao="azk-tranca">Trancar agora</button></nav>
    <div class="barra"><a class="botao primario" href="${base}/arquivo" download>Baixar</a><button data-acao="azk-retira" data-id="${id}" data-certeza="Tirar “${esc(t)}” de Azkaban? Ele volta para a Biblioteca, sem criptografia, e quem entra nela consegue ver.">Tirar de Azkaban</button><button class="perigo fim" data-acao="azk-apaga" data-id="${id}" data-certeza="Apagar “${esc(t)}” de vez?">Apagar de vez</button></div>
    <div class="cabeca"><h1>${esc(t)}</h1></div>
    <div class="ficha"><div class="folha"><dl>${d.resumo ? `<dt>Resumo</dt><dd>${esc(d.resumo)}</dd>` : ''}${d.data_doc ? `<dt>Data</dt><dd>${dia(d.data_doc)}</dd>` : ''}<dt>Arquivo</dt><dd>${esc(d.nome)}</dd><dt>Tamanho</dt><dd>${tam(d.tamanho)}</dd><dt>Trancado em</dt><dd>${hora(d.criado)}</dd></dl></div><div class="ver">${ver}</div></div>`;
}
// manda documentos da Biblioteca para Azkaban, em levas
async function prende(quais, n) {
  if (!E.azkaban.existe) { location.hash = '#/azkaban'; throw new Error('crie primeiro a senha de Azkaban'); }
  if (!confirm(`Mandar ${n === 1 ? 'este documento' : `estes ${n} documentos`} para Azkaban?\n\nO arquivo é criptografado e some da Biblioteca, da busca e da API. Só sai de lá com a senha de Azkaban.`)) return null;
  let total = 0; const erros = [];
  for (;;) {
    const r = await api('azkaban/guardar', quais); total += r.n; erros.push(...r.erros);
    if (!r.faltam || !r.n) break;
    avisa(`Trancando… ${total} de ${n}`);
  }
  return { n: total, dito: `${total} ${total === 1 ? 'documento trancado' : 'documentos trancados'} em Azkaban${erros.length ? `. ${erros.length} não: ${erros[0].nome}, ${erros[0].erro}` : ''}` };
}
document.addEventListener('click', e => {                                       // o livro sai da prateleira antes de abrir
  const l = e.target.closest?.('[data-livro]'); if (!l || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
  const c = +l.closest('[data-cat]')?.dataset.cat;
  if (c) sessionStorage.setItem('lista', JSON.stringify({ q: { cat: String(c) }, titulo: cat(c).nome, hash: location.hash }));
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  e.preventDefault(); l.classList.add('sai'); setTimeout(() => { location.hash = l.getAttribute('href'); }, 230);
});

// ---------- excluir, com desfazer
async function exclui(o, dito) {
  const r = await api('excluir', o); await mostra();
  avisa(dito || (r.n ? `${r.n} documento${r.n > 1 ? 's apagados' : ' apagado'}` : 'Nada para apagar'), r.n > 0 && (() => api('desfazer-exclusao', { lote: r.lote })));
}

// ---------- barra da fila
const dura = s => s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.round(s / 60)} min` : s < 172800 ? `${Math.floor(s / 3600)} h${Math.round(s % 3600 / 60) ? ` ${Math.round(s % 3600 / 60)} min` : ''}` : `${Math.round(s / 86400)} dias`;
let CHEGOU = 0;                                                                   // quando o último estado chegou: o relógio anda sozinho entre um e outro
function andamento() {
  const x = $('#andamento'); if (!x) return;
  const a = E.andamento, ag = a.agora, passou = (Date.now() - CHEGOU) / 1000, total = a.feitos + a.falta, pct = total ? a.feitos / total * 100 : 100, vivo = !!(ag.lendo || ag.analisando);
  const um = (v, o) => v ? `<p><span class="pulso"></span>${o}: <a href="#/doc/${v.id}">${esc(v.nome)}</a>${v.pagina ? `, página ${v.pagina[0]} de ${v.pagina[1]}` : ''}, há <span class="conta">${dura(v.ha + passou)}</span></p>` : '';
  const comKia = E.kia && E.modo !== 'desligada' && !a.kia_fora, preso = ag.analisando && ag.analisando.ha + passou > 180;
  const html = !a.falta && !vivo ? `<p><b>Tudo analisado</b></p>` : `<div class="cabeca"><h2>${a.feitos} de ${total} analisados</h2><span>${pct.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%</span></div>
    <div class="trilho ${vivo ? 'viva' : ''}" role="progressbar" aria-label="Documentos analisados" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(pct)}"><i></i></div>
    ${a.parado ? `<p class="falta">Parado: ${esc(a.parado)}.</p>` : um(ag.lendo, 'Lendo') + um(ag.analisando, comKia ? 'A K-ia analisa' : 'Classificando') || '<p>Começando…</p>'}
    <p><small>${a.por_ler ? `${a.por_ler} por ler e ${a.falta - a.por_ler} já lidos, na vez da K-ia.` : `Todos lidos; faltam ${a.falta} na vez da K-ia.`}${a.media ? ` No ritmo de agora (um a cada ${dura(Math.max(1, a.media))}), termina em cerca de ${dura(a.media * a.falta)}.` : ''}</small></p>
    ${preso ? '<p class="falta">A K-ia está demorando neste documento. Se passar de 10 minutos, sigo para o próximo e volto nele depois.</p>' : ''}`;
  const espera = E.espera ? `<p>${a.kia_fora ? `<span class="falta">A K-ia não está respondendo: ${esc(a.kia_fora)}.</span> ` : ''}<a href="#/filtro/espera">${E.espera} documento${E.espera > 1 ? 's' : ''} esperando a K-ia</a></p>` : '';
  if (x.dataset.html !== html + espera) { x.dataset.html = html + espera; x.innerHTML = html + espera; }
  const i = $('.trilho i', x); if (i) i.style.width = Math.max(pct, 1) + '%';
}
setInterval(() => { if (E && !document.hidden && !$('#app').hidden) andamento(); }, 1000);

// ---------- selecionar vários e mover de categoria
const SEL = { ids: new Set(), todos: false, onde: '', ultimo: null };
function selecao() {
  const cx = $('#selecao'); if (!cx) return;
  const onde = location.hash + (sessionStorage.getItem('filtros') || '').replace(/"pag":"\d+"/, '');
  if (SEL.onde !== onde) Object.assign(SEL, { ids: new Set(), todos: false, onde, ultimo: null });      // outra lista: começa sem nada marcado
  const l = $$('[data-sel]'), total = +cx.dataset.total, n = SEL.todos ? total : SEL.ids.size, antes = $('select', cx)?.value;
  l.forEach(i => { i.checked = SEL.todos || SEL.ids.has(+i.dataset.sel); i.closest('.lin').classList.toggle('marcada', i.checked); });
  const pagina = l.length && l.every(i => i.checked);
  cx.className = n ? 'ativa' : '';
  cx.innerHTML = `<label class="marcar"><input type="checkbox" data-sel-pagina ${pagina ? 'checked' : ''}><span>${n ? `<b>${n} selecionado${n > 1 ? 's' : ''}</b>` : 'Selecionar todos'}</span></label>`
    + (n ? `${pagina && !SEL.todos && total > l.length ? `<button class="leve" data-acao="sel-tudo">Selecionar os ${total} da lista</button>` : ''}<select aria-label="Mover para"><option value="">Mover para…</option>${E.categorias.map(c => `<option value="${c.id}">${esc(c.nome)}</option>`).join('')}<option value="azkaban">Azkaban</option><option value="lixeira">Lixeira</option></select><button class="primario" data-acao="mover">Mover</button><button class="leve" data-acao="sel-limpa">Limpar</button>` : '');
  $('[data-sel-pagina]', cx).indeterminate = !!n && !pagina;
  if (antes && $('select', cx)) $('select', cx).value = antes;
}
document.addEventListener('click', e => {                                       // Shift marca o intervalo
  const i = e.target.closest?.('[data-sel]'); if (!i) return;
  const l = $$('[data-sel]'), k = l.indexOf(i), de = SEL.ultimo !== null && e.shiftKey ? l.findIndex(x => +x.dataset.sel === SEL.ultimo) : k;
  if (SEL.todos) { SEL.todos = false; SEL.ids = new Set(l.map(x => +x.dataset.sel)); }
  l.slice(Math.min(k, de < 0 ? k : de), Math.max(k, de) + 1).forEach(x => SEL.ids[i.checked ? 'add' : 'delete'](+x.dataset.sel));
  SEL.ultimo = +i.dataset.sel; selecao();
});

// ---------- Word, Excel e parecidos: convertidos no servidor, na primeira vez que alguém abre
const folhas = (base, n) => `<div class="folhas" tabindex="0" role="group" aria-label="Páginas do documento">${Array.from({ length: Math.min(n, 500) }, (_, i) => `<img loading="lazy" src="/api/${base}/pagina?n=${i + 1}" alt="Página ${i + 1} de ${n}">`).join('')}</div>`;
const coluna = k => (k > 25 ? String.fromCharCode(64 + Math.floor(k / 26)) : '') + String.fromCharCode(65 + k % 26);
let PREVIA = null; const PRONTAS = new Map();
function planilha(p, k) {
  const a = p.abas[k] || { linhas: [] }, larg = Math.max(0, ...a.linhas.map(l => l.length)), num = v => /^[-(]?\s?(R\$|US\$|\$|€)?\s?-?[\d.,]+\)?\s?%?$/.test(v);
  return `${p.abas.length > 1 ? `<div class="abas" role="tablist">${p.abas.map((x, i) => `<button role="tab" aria-selected="${i === k}" data-aba="${i}">${esc(x.nome)}</button>`).join('')}</div>` : ''}
    ${larg ? `<div class="grade" tabindex="0" role="group" aria-label="Planilha ${esc(a.nome)}"><table><thead><tr><th></th>${Array.from({ length: larg }, (_, i) => `<th>${coluna(i)}</th>`).join('')}</tr></thead><tbody>${a.linhas.map((l, i) => `<tr><th>${i + 1}</th>${Array.from({ length: larg }, (_, c) => { const v = l[c] || ''; return `<td${v && num(v) ? ' class="num"' : ''}>${esc(v)}</td>`; }).join('')}</tr>`).join('')}</tbody></table></div>` : '<div class="vazio"><b>Aba vazia</b></div>'}
    <p class="pe"><small>${a.cortou ? `Mostrando só o começo (até ${p.max} linhas). ` : ''}Valores como o Excel mostra, sem cores nem gráficos. Para o original, use Baixar.</small></p>`;
}
function pintaPrevia(caixa, r) {
  caixa.innerHTML = r.abas ? planilha(r, r.aba || 0) : r.paginas ? folhas(PREVIA.base, r.paginas) + (PREVIA.ext === 'pdf' ? '' : '<p class="pe"><small>A aparência pode mudar um pouco em relação ao Word. Para o original, use Baixar.</small></p>') : r.html;
}
// código e texto puro: números de linha e um pouco de cor, sem depender de biblioteca de fora
const JEITO = [['#', 'py sh bash zsh rb pl r yaml yml toml conf cfg ini env mk cmake dockerfile makefile ps1 properties service'], ['//', 'c h cc cpp hpp ino js mjs ts jsx tsx java go rs cs php swift kt css scss json dart vue proto'], ['--', 'sql lua'], [';', 'asm s']];
const COMENTA = { '#': /#[^\n]*/, '//': /\/\/[^\n]*|\/\*[\s\S]*?\*\//, '--': /--[^\n]*/, ';': /;[^\n]*/ };
const TEXTOS = /"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`/;
const CHAVES = new Set('if else elif for while do done then fi case esac switch break continue return function def class import from as in is not and or with try except finally catch throw raise new delete public private protected static const let var void int char long short float double unsigned signed struct enum union typedef sizeof bool boolean string true false null None True False nil async await yield lambda pass global self this super extends implements interface package namespace using template typename virtual override final fn pub mut impl use mod match loop where select insert update set values into create table drop alter join left right inner outer on group by order having limit echo local export end begin'.split(' '));
function codigo(r, p) {
  const tipo = p.ext || p.nome.toLowerCase(), c = (JEITO.find(([, l]) => l.split(' ').includes(tipo)) || [])[0], n = r.texto.replace(/\n$/, '').split('\n').length;
  const fim = `<p class="pe"><small>${r.cortou ? 'Mostrando só o começo do arquivo. ' : ''}${r.texto ? `${n} linha${n > 1 ? 's' : ''}.` : 'Arquivo sem texto.'}</small> <button class="leve" data-acao="copia-texto">Copiar tudo</button></p>`;
  if (!c && !/^(html?|xml|svg|diff|patch|tex|tsv|csv|bat|cmd)$/.test(tipo)) return `<pre id="puro">${esc(r.texto)}</pre>${fim}`;      // texto corrido: quebra a linha
  let h = '', k = 0;
  if (c && r.texto.length < 250000) {
    const re = new RegExp(`(${/^(c|h|cc|cpp|hpp|ino)$/.test(tipo) ? /^[ \t]*#\w+/.source : '(?!)'})|(${COMENTA[c].source})|(${TEXTOS.source})|${/\b(\d[\w.]*)\b|([A-Za-z_]\w*)/.source}`, 'gm');
    for (const m of r.texto.matchAll(re)) {
      const t = m[1] ? 'ch' : m[2] ? 'co' : m[3] ? 'st' : m[4] ? 'nu' : CHAVES.has(m[5]) || tipo === 'sql' && CHAVES.has(m[5].toLowerCase()) ? 'ch' : '';
      if (!t) continue;
      h += esc(r.texto.slice(k, m.index)) + `<span class="${t}">${esc(m[0])}</span>`; k = m.index + m[0].length;
    }
  }
  h += esc(r.texto.slice(k));
  return `<div class="codigo" tabindex="0" role="group" aria-label="Conteúdo do arquivo"><pre class="nums" aria-hidden="true">${Array.from({ length: n }, (_, i) => i + 1).join('\n')}</pre><pre id="puro">${h}</pre></div>${fim}`;
}
async function previa() {
  const caixa = $('#previa'), p = PREVIA; if (!caixa || !p || caixa.dataset.id !== String(p.id)) return;
  let r = PRONTAS.get(p.id);
  if (!r) {
    try { r = await api(`${p.base}/${{ planilha: 'planilha', texto: 'puro' }[p.tipo] || 'folhas'}`); if (p.tipo === 'texto') r.html = codigo(r, p); else if (!r.abas && !r.paginas) throw new Error('veio sem páginas'); if (!p.preso) PRONTAS.set(p.id, r); if (PRONTAS.size > 8) PRONTAS.delete(PRONTAS.keys().next().value); }
    catch (e) { r = { html: `<p class="falhou">Sem pré-visualização: ${esc(e.message)}. ${p.preso ? 'Use Baixar.' : 'Abaixo, o texto que li do arquivo.'}</p>${p.texto}` }; }
  }
  if (caixa.isConnected && PREVIA === p) { p.r = r; pintaPrevia(caixa, r); }
}

// ---------- anterior e próximo, na ordem da lista de onde a pessoa veio
let NAV = null;
async function navega(d) {
  const busca = l => api(`docs/${d.id}/vizinhos?` + new URLSearchParams(l.q)).then(v => ({ ...v, id: d.id, lista: l }));
  let l = null; try { l = JSON.parse(sessionStorage.getItem('lista')); } catch { }
  let v = l && await busca(l);
  if (!v?.pos && NAV?.id === d.id && NAV.lista.hash === l?.hash) v = NAV;      // saiu da lista agora (ex.: você acabou de conferir): os vizinhos continuam
  if (!v?.pos) { const c = cat(d.categoria); v = await busca(d.lixo ? { q: { filtro: 'lixeira' }, titulo: 'Lixeira', hash: '#/filtro/lixeira' } : c.id ? { q: { cat: c.id }, titulo: c.nome, hash: '#/cat/' + c.id } : { q: {}, titulo: 'Todos os documentos', hash: '#/' }); }
  NAV = v;
  const b = (x, k, t) => `<button data-vai="${k}" ${x ? `title="${esc(x.titulo)}"` : 'disabled'}>${t}</button>`;
  return `<nav class="vizinhos" aria-label="Navegar entre os documentos">${b(v.anterior, 'anterior', '← Anterior')}<a href="${esc(v.lista.hash)}">${v.pos ? `${v.pos} de ${v.total} em ` : ''}${esc(v.lista.titulo)}</a>${b(v.proximo, 'proximo', 'Próximo →')}</nav>`;
}
// troca o documento sem encher o histórico: o Voltar do navegador continua indo para a lista
function vai(x) { if (x) location.replace('#/doc/' + x.id); }
document.addEventListener('keydown', e => {
  if (!['ArrowLeft', 'ArrowRight'].includes(e.key) || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || !$('.vizinhos') || $('dialog[open]') || /^(INPUT|TEXTAREA|SELECT|VIDEO|AUDIO)$/.test(document.activeElement?.tagName)) return;
  e.preventDefault(); vai(NAV?.[e.key === 'ArrowLeft' ? 'anterior' : 'proximo']);
});

// ---------- um documento
const METODO = { tipo: 'pelo tipo do arquivo', ia: 'pela K-ia', regras: 'por palavras-chave', voce: 'por você' };
async function telaDoc(id) {
  const d = await api('docs/' + id), c = cat(d.categoria), ed = location.hash.endsWith('/editar');
  const ligado = d.ligacoes.filter(v => v.estado !== 'sugerido'), sug = d.ligacoes.filter(v => v.estado === 'sugerido');
  const outro = v => `<a href="#/doc/${v.outro}">${esc(v.titulo || v.nome)}</a> <small>${dia(v.data_doc)}</small>`;
  const texto = d.texto ? `<pre>${esc(d.texto)}${d.texto_total > d.texto.length ? '\n\n[continua no arquivo]' : ''}</pre>` : `<div class="vazio"><b>Sem pré-visualização</b><p>${esc(d.leitura || 'ainda na fila')}</p></div>`;
  if (d.previa && c.slug !== 'indeterminado') PREVIA = { id, base: `docs/${id}`, tipo: d.previa, texto, ext: d.ext, nome: d.nome };
  const ver = d.midia && c.slug !== 'indeterminado' ? `<${d.midia} controls preload="metadata" src="/api/docs/${id}/arquivo?ver=1"></${d.midia}><p class="pe"><small>Se não tocar, o navegador não conhece este formato: use Baixar.</small></p>` : d.na_tela && c.slug !== 'indeterminado' ? (d.ext === 'pdf' ? (d.paginas ? folhas(`docs/${id}`, d.paginas) + `<p class="pe"><a href="/api/docs/${id}/arquivo?ver=1" target="_blank" rel="noopener">Abrir o PDF em outra aba</a>${d.paginas > 500 ? ' <small>Aqui aparecem só as 500 primeiras páginas.</small>' : ''}</p>` : '<div class="vazio"><b>Não consegui abrir este PDF</b><p>Ele pode ter senha. Use Baixar.</p></div>') : `<img src="/api/docs/${id}/arquivo?ver=1" alt="${esc(d.titulo || d.nome)}">`)
    : d.previa && c.slug !== 'indeterminado' ? `<div id="previa" data-id="${id}"><div class="vazio"><b>Preparando a pré-visualização…</b>${d.previa === 'texto' ? '' : '<p>Na primeira vez leva alguns segundos.</p>'}</div></div>` : texto;
  const ficha = ed ? formDoc(d) : `<div class="folha"><dl>
      <dt>Categoria</dt><dd><span class="acoes"><i class="lomba" data-cor="${esc(c.cor)}"></i>${esc(c.nome)}</span></dd>
      ${d.data_doc ? `<dt>Data</dt><dd>${dia(d.data_doc)}</dd>` : ''}${d.pessoa ? `<dt>Pessoa</dt><dd>${esc(d.pessoa)}</dd>` : ''}
      ${d.resumo ? `<dt>Resumo</dt><dd>${esc(d.resumo)}</dd>` : ''}${Object.entries(d.campos).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}
      ${d.etiquetas.length ? `<dt>Etiquetas</dt><dd>${d.etiquetas.map(e => `<a href="#/busca/${encodeURIComponent('"' + e + '"')}">${esc(e)}</a>`).join(', ')}</dd>` : ''}</dl></div>
    ${d.papel ? `<div class="folha"><h2>${d.papel === 'pedido' ? 'Exames pedidos' : 'Exames deste resultado'}</h2>${d.papel === 'pedido' && d.situacao.length ? `<ul class="checa">${d.situacao.map(s => `<li><span>${esc(s.exame)}</span>${s.resultado ? `<span class="chegou">✓ <a href="#/doc/${s.resultado.id}">resultado de ${dia(s.resultado.data_doc) || 'sem data'}</a></span>` : '<span class="falta">sem resultado ainda</span>'}</li>`).join('')}</ul>`
        : `<p>${d.exames.map(esc).join(', ') || 'Nenhum exame reconhecido. Use Editar para escrever os nomes.'}</p>`}
      ${ligado.length ? `<h2>${d.papel === 'pedido' ? 'Resultados ligados' : 'Pedido ligado'}</h2><ul class="checa">${ligado.map(v => `<li><span>${outro(v)}</span><button class="leve" data-vinculo="${v.outro}" data-desfaz="1">Desligar</button></li>`).join('')}</ul>` : ''}
      ${sug.length ? `<h2>Talvez seja</h2><ul class="checa">${sug.map(v => `<li><span>${outro(v)}<br><small>${esc(v.exames.join(', '))}: ${esc(v.motivo)}</small></span><span><button data-vinculo="${v.outro}">Ligar</button> <button class="leve" data-vinculo="${v.outro}" data-desfaz="1">Não é</button></span></li>`).join('')}</ul>` : ''}
      <form data-form="liga" class="acoes"><select name="b" aria-label="Escolher documento para ligar"><option value="">${d.papel === 'pedido' ? 'Ligar a um resultado…' : 'Ligar a um pedido…'}</option></select></form></div>` : ''}
    <div class="folha"><dl><dt>Arquivo</dt><dd>${esc(d.nome)}</dd>${d.origem ? `<dt>Veio de</dt><dd>${esc(d.origem)}</dd>` : ''}<dt>Tamanho</dt><dd>${tam(d.tamanho)}${d.paginas ? `, ${d.paginas} página${d.paginas > 1 ? 's' : ''}` : ''}</dd><dt>Enviado</dt><dd>${hora(d.criado)}</dd>
      <dt>Leitura</dt><dd>${esc(d.leitura || '—')}</dd><dt>Classificado</dt><dd>${METODO[d.metodo] || '—'}${d.modelo ? ` (${esc(d.modelo)})` : ''}</dd></dl></div>
    ${d.mesmo_nome.length ? `<div class="folha"><h2>Outros com este nome</h2><ul class="checa">${d.mesmo_nome.map(v => `<li><a href="#/doc/${v.id}">${esc(v.caminho.split('/').pop())}</a><small>${esc(v.origem)}</small><span>${tam(v.tamanho)}, enviado ${hora(v.criado)}</span></li>`).join('')}</ul></div>` : ''}`;
  return `${ed ? '' : await navega(d)}<div class="barra">${d.lixo ? `<button data-acao="restaurar">Tirar da lixeira</button><button class="perigo fim" data-acao="apagar" data-devez data-certeza="Apagar “${esc(d.titulo || d.nome)}” de vez? O arquivo sai da pasta dos documentos.">Apagar de vez</button>`
    : `<a class="botao primario" href="/api/docs/${id}/arquivo" download>Baixar</a>${ed ? '<button disabled>Editar</button>' : `<a class="botao" href="#/doc/${id}/editar">Editar</a>`}<button data-acao="reanalisar">Analisar de novo</button><button data-acao="conferido" ${d.conferir && d.estado === 'pronto' ? '' : 'disabled'}>Está certo</button><button class="fim" data-acao="azk-prende">Mandar para Azkaban</button><button class="icone3d" data-acao="apagar" data-certeza="Mandar “${esc(d.titulo || d.nome)}” para a lixeira?" aria-label="Mandar para a lixeira" title="Mandar para a lixeira">${lixeira3D()}</button>`}</div>
    <div class="cabeca"><h1>${esc(d.titulo || d.nome)}${versao(d)}</h1></div>
    ${d.estado === 'erro' ? `<div class="nota"><b>Não consegui processar:</b> ${esc(d.erro)}. O arquivo está guardado.</div>` : ['fila', 'lendo', 'lido', 'analisando'].includes(d.estado) ? '<div class="nota">Este documento ainda está sendo processado.</div>'
      : d.conferir ? `<div class="nota">Confira a categoria e os dados: não tenho certeza deles. Se estiver tudo bem, clique em “Está certo”.</div>` : ''}
    ${d.ia_pendente && d.estado === 'pronto' ? `<div class="nota">Falta a análise da K-ia: ${esc(d.erro)}. Tento de novo sozinho.</div>` : ''}
    <div class="ficha"><div>${ficha}</div><div class="ver">${ver}</div></div>`;
}
function formDoc(d) {
  return `<form class="folha pilha" data-form="doc"><label>Título<input name="titulo" value="${esc(d.titulo)}"></label>
    <div class="par"><label>Categoria<select name="categoria">${E.categorias.map(c => `<option value="${c.id}" ${c.id === d.categoria ? 'selected' : ''}>${esc(c.nome)}</option>`).join('')}</select></label><label>Data<input type="date" name="data_doc" value="${esc(d.data_doc || '')}"></label></div>
    <label>Pessoa<input name="pessoa" value="${esc(d.pessoa)}" list="pessoas"></label><datalist id="pessoas">${E.pessoas.map(p => `<option value="${esc(p)}">`).join('')}</datalist>
    <label>Resumo<textarea name="resumo" rows="4">${esc(d.resumo)}</textarea></label>
    ${d.papel ? `<label>Exames <small>um por linha</small><textarea name="exames" rows="5">${esc(d.exames.join('\n'))}</textarea></label>` : ''}
    <label>Outros dados <small>um por linha, assim: médico: Fulano</small><textarea name="campos" rows="6">${esc(Object.entries(d.campos).map(([k, v]) => `${k}: ${v.replace(/\n/g, ' ')}`).join('\n'))}</textarea></label>
    <label>Etiquetas <small>separadas por vírgula</small><input name="etiquetas" value="${esc(d.etiquetas.join(', '))}"></label>
    <label class="marcar"><input type="checkbox" name="sigiloso" ${d.sigiloso ? 'checked' : ''}><span>Sigiloso: analisar só com IA local e não mostrar na API</span></label>
    ${d.pessoal !== 0 || d.pessoa ? `<label class="marcar"><input type="checkbox" name="liberado" ${d.liberado ? 'checked' : ''}><span>Pode aparecer na API<br><small>Achei no texto um sinal de dado pessoal (nome, CPF, senha, agência…). Marque se for alarme falso.</small></span></label>` : ''}
    <div class="acoes"><button class="primario">Salvar</button><a class="botao" href="#/doc/${d.id}">Cancelar</a></div></form>`;
}

// ---------- pedidos e resultados
async function telaExames() {
  const r = await api('exames');
  const ped = r.pedidos.map(p => { const f = p.situacao.filter(s => !s.resultado).length; return `<div class="folha"><div class="cabeca"><h2><a href="#/doc/${p.id}">${esc(p.titulo || p.nome)}</a></h2><small>${[p.pessoa, dia(p.data_doc)].filter(Boolean).map(esc).join(', ')}</small>
      ${p.situacao.length ? f ? `<span class="selo alerta">${f === 1 ? 'falta 1 exame' : `faltam ${f} exames`}</span>` : '<span class="selo chegou">completo</span>' : ''}</div>
      <ul class="checa">${p.situacao.map(s => `<li><span>${esc(s.exame)}</span>${s.resultado ? `<span class="chegou">✓ <a href="#/doc/${s.resultado.id}">${esc(s.resultado.titulo)}</a> ${dia(s.resultado.data_doc)}</span>` : '<span class="falta">sem resultado ainda</span>'}</li>`).join('') || '<li>Nenhum exame reconhecido neste pedido.</li>'}</ul>
      ${p.sugestoes.length ? `<p><small>Há ${p.sugestoes.length} resultado${p.sugestoes.length > 1 ? 's' : ''} que talvez seja${p.sugestoes.length > 1 ? 'm' : ''} deste pedido. <a href="#/doc/${p.id}">Conferir</a></small></p>` : ''}</div>`; }).join('');
  return `${avisos()}<div class="cabeca"><h1>Pedidos e resultados</h1></div>${ped || '<div class="vazio"><b>Nenhum pedido de exames ainda</b><p>Envie o pedido e os resultados: eu ligo um ao outro pelo nome, pela data e pelos exames.</p></div>'}
    ${r.soltos.length ? `<div class="cabeca"><h2>Resultados sem pedido</h2></div><div class="docs">${r.soltos.map(d => linha(d)).join('')}</div>` : ''}`;
}

// ---------- categorias
const proposta = c => `<div class="folha proposta"><p><b>${esc(c.nome)}</b> <small>${c.total} documento${c.total === 1 ? '' : 's'}</small><br>${esc(c.descricao) || 'Sem descrição.'}</p>
  <div class="acoes"><button class="primario" data-acao="prop-sim" data-id="${c.id}">Aprovar</button><a class="botao" href="#/categorias/${c.id}">Mudar e aprovar</a><select data-prop="${c.id}" aria-label="Juntar com outra categoria"><option value="">Juntar com…</option>${E.categorias.filter(x => x.id !== c.id && !x.proposta && !['midia', 'indeterminado'].includes(x.slug)).map(x => `<option value="${x.id}">${esc(x.nome)}</option>`).join('')}</select><button class="perigo" data-acao="prop-nao" data-id="${c.id}" data-certeza="Recusar “${esc(c.nome)}”? ${c.total ? 'Os documentos dela vão para “Outros”, e a' : 'A'} K-ia não propõe este nome de novo.">Recusar</button></div></div>`;
async function telaCategorias(id) {
  if (id !== undefined) {
    const c = id === 'nova' ? { cor: '#1f7a8c' } : E.categorias.find(c => c.id === +id);
    if (!c) throw new Error('categoria não encontrada');
    return `<div class="cabeca"><h1>${c.id ? esc(c.nome) : 'Nova categoria'}</h1></div>${c.proposta ? '<div class="nota">Proposta da K-ia. Salvar aprova a categoria.</div>' : ''}<form class="folha pilha" data-form="categoria" data-id="${c.id || ''}">
      <div class="par"><label>Nome<input name="nome" required maxlength="60" value="${esc(c.nome)}"></label><label>Cor<br><input type="color" name="cor" value="${esc(c.cor)}"></label></div>
      <label>O que entra aqui <small>A K-ia lê esta frase para decidir. Quanto mais clara, melhor ela acerta.</small><textarea name="descricao" rows="3" placeholder="Ex.: notas fiscais e recibos de compra, com loja, valor e garantia">${esc(c.descricao)}</textarea></label>
      <label>Palavras-chave <small>Separadas por vírgula. Com * na frente pesa mais (*nota fiscal). Extensão de arquivo também vale (.dwg).</small><textarea name="palavras" rows="4">${esc(c.palavras)}</textarea></label>
      <label>Dados para tirar do documento <small>Separados por vírgula. Ex.: loja, valor, data da compra, garantia</small><input name="campos" value="${esc(c.campos)}"></label>
      <label class="marcar"><input type="checkbox" name="sigiloso" ${c.sigiloso ? 'checked' : ''}><span>Sigilosa: estes documentos só vão para IA local, nunca para a nuvem</span></label>
      <div class="acoes"><button class="primario">Salvar</button><a class="botao" href="#/categorias">Cancelar</a>${c.id && !['outros', 'midia', 'indeterminado'].includes(c.slug) && !c.papel ? '<button type="button" class="perigo" data-acao="cat-apaga">Apagar categoria</button>' : ''}</div></form>`;
  }
  const outros = E.categorias.find(c => c.slug === 'outros');
  return `<div class="cabeca"><h1>Categorias</h1>${outros?.total ? `<button data-acao="cat-outros" data-id="${outros.id}">Classificar “Outros” de novo</button><button data-acao="de-novo">Classificar todos de novo</button>` : E.total ? '<button data-acao="de-novo">Classificar todos de novo</button>' : ''}<a class="botao primario" href="#/categorias/nova">Nova categoria</a></div>
    ${E.categorias.some(c => c.proposta) ? `<h2>A K-ia propõe</h2><p class="fraco">Criei estas porque alguns documentos não cabiam em nenhuma. Já estão funcionando; decida se ficam.</p>${E.categorias.filter(c => c.proposta).map(proposta).join('')}<h2>As suas</h2>` : ''}
    <div class="docs">${E.categorias.filter(c => !c.proposta).map(c => `<a href="#/categorias/${c.id}"><i class="lomba" data-cor="${esc(c.cor)}"></i><span class="meio"><b>${esc(c.nome)}</b><small>${esc(c.descricao)}</small></span><span class="fim">${c.total}<br>${c.sigiloso ? '<span class="selo">sigilosa</span>' : ''}</span></a>`).join('')}</div>`;
}

// ---------- backup
async function telaBackup() {
  const b = await api('backup'), g = b.google;
  const passo1 = `<div class="folha"><h2>1. Senha do backup ${b.senha_guardada ? '<span class="selo chegou">guardada</span>' : ''}</h2><p>O backup sai daqui já criptografado. Sem esta senha ninguém o abre, nem você: guarde o kit fora desta máquina, num gerenciador de senhas ou impresso.</p>
    <div class="acoes"><a class="botao ${b.senha_guardada ? '' : 'primario'}" href="/api/backup/kit" download>Baixar o kit de recuperação</a>${b.senha_guardada ? '' : '<button data-bk="guardei" data-certeza="O kit já está guardado fora desta máquina?">Já guardei</button>'}</div></div>`;
  const passo2 = `<div class="folha"><h2>2. Google Drive ${b.conectado ? '<span class="selo chegou">conectado</span>' : ''}</h2>${g && !g.erro ? `<p>Abra <a href="${esc(g.endereco)}" target="_blank" rel="noopener">${esc(g.endereco)}</a> em qualquer aparelho e digite:</p><p class="codigo">${esc(g.codigo)}</p><p><small>Esperando você autorizar. Se o Google avisar que o app não foi verificado, clique em Avançado e continue: é o seu próprio projeto. Se disser “Acesso bloqueado”, falta publicar o app no Google (Público-alvo → Publicar app).</small></p>`
    : `${g?.erro ? `<div class="nota">${esc(g.erro)}</div>` : ''}${b.conectado ? `<p>As cópias ficam na pasta <b>${esc(b.pasta_drive)}</b>. A Biblioteca só enxerga o que ela mesma criou no seu Drive.</p>` : ''}
    <details ${b.conectado ? '' : 'open'}><summary>${b.conectado ? 'Conectar de novo' : 'Como conectar (uma vez, uns 5 minutos)'}</summary><ol>
      <li>Em <a href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noopener">console.cloud.google.com</a>, crie um projeto (ex.: Biblioteca).</li>
      <li>Ative a <a href="https://console.cloud.google.com/apis/library/drive.googleapis.com" target="_blank" rel="noopener">API do Google Drive</a>.</li>
      <li>Em Google Auth Platform, preencha nome e e-mail, público <b>Externo</b>. Em Público-alvo, clique em <b>Publicar app</b>, até aparecer “Em produção”. Sem isso o Google bloqueia (erro 403 access_denied) ou o acesso vence em 7 dias.</li>
      <li>Em Clientes, crie um do tipo <b>TVs e dispositivos de entrada limitada</b> e copie o ID e a chave.</li></ol>
      <form class="pilha" data-form="google"><label>ID do cliente<input name="client_id" required value="${esc(b.client_id)}" autocomplete="off"></label><label>Chave do cliente${b.client_id ? ' <small>em branco = a que já está salva</small>' : ''}<input name="client_secret" type="password" autocomplete="off" ${b.client_id ? '' : 'required'}></label><div><button class="primario">Conectar</button></div></form></details>`}</div>`;
  const passo3 = `<div class="folha"><h2>3. Backup automático</h2><form class="pilha" data-form="bk-config"><div class="acoes"><label class="marcar"><input type="checkbox" name="ligado" ${b.ligado ? 'checked' : ''}><span>Fazer todo dia às</span></label><input type="time" name="hora" value="${esc(b.hora)}" aria-label="Hora do backup"><button class="primario">Salvar</button></div></form>
    <p><small>Só sobe o que mudou. Ficam 7 cópias diárias, 5 semanais, 12 mensais e 5 anuais. Uma vez por semana, baixo o catálogo e alguns documentos sorteados para provar que voltam iguais.</small></p>
    ${b.fazendo ? `<p><b>Agora:</b> ${esc(b.fazendo)}…</p>` : b.falta ? `<p class="falta">${esc(b.falta[0].toUpperCase() + b.falta.slice(1))}.</p>` : ''}<div class="acoes"><button data-bk="agora" ${b.falta || b.fazendo ? 'disabled' : ''}>Fazer backup agora</button><button data-bk="testar" ${b.falta || b.fazendo || !b.historico.some(h => h.ok && h.tipo === 'backup') ? 'disabled' : ''}>Testar a restauração</button></div></div>`;
  const hist = b.historico.length ? `<div class="folha"><h2>Histórico</h2><ul class="checa">${b.historico.slice(0, 15).map(h => `<li><span>${hora(h.q)}</span><span>${h.tipo === 'teste' ? 'Teste de restauração' : 'Backup'}: ${esc(h.texto)}${h.total ? `, ${tam(h.enviados)} enviados de ${tam(h.total)}` : ''}</span><span class="${h.ok ? 'chegou' : 'perigo'}">${h.ok ? 'certo' : 'falhou'}</span></li>`).join('')}</ul></div>` : '';
  return `<div class="cabeca"><h1>Backup</h1></div>${passo1}${passo2}${passo3}${hist}`;
}

// ---------- ajustes
async function telaAjustes() {
  const [k, a] = await Promise.all([api('kia'), api('ajustes')]);
  const m = (v, t, x) => `<label class="marcar"><input type="radio" name="modo" value="${v}" ${k.modo === v ? 'checked' : ''}><span>${t}<br><small>${x}</small></span></label>`;
  return `<div class="cabeca"><h1>Configurações</h1></div>
    ${E.mudou.texto ? `<div class="nota">${esc(E.mudou.texto)}.</div>` : ''}
    <div class="folha pilha" id="local"><h2>Local dos documentos</h2>
      <p><b class="caminho">${esc(a.onde.atual)}</b><br><small>No formato e com o nome originais. Ocupam ${tam(a.usado)}; o disco tem ${tam(a.livre)} livres de ${tam(a.disco)}.</small></p>
      ${a.onde.mudando.para ? `<p>Mudando para <b>${esc(a.onde.mudando.para)}</b>: ${a.onde.mudando.feito} de ${a.onde.mudando.total}</p><progress max="${a.onde.mudando.total || 1}" value="${a.onde.mudando.feito}"></progress>`
        : `<div class="acoes"><button data-janela="abre">Escolher outra pasta</button>${a.onde.padrao ? '' : '<button data-acao="pasta-padrao" data-certeza="Trazer os documentos de volta para a pasta padrão, ao lado do programa?">Voltar para a pasta padrão</button>'}</div>`}</div>
    <form class="folha pilha" data-form="ajustes"><h2>Entrada e lixeira</h2>
      <label class="marcar"><input type="checkbox" name="entrada" ${a.entrada ? 'checked' : ''}><span>Guardar sozinho o que cair na pasta <b>entrada</b><br><small>O arquivo sai de lá depois de guardado.</small></span></label>
      <div class="par"><label>Tamanho máximo de cada arquivo (MB)<input type="number" name="max_mb" min="1" max="20480" required value="${a.max_mb}"></label><label>Dias na lixeira antes de apagar de vez<input type="number" name="lixeira_dias" min="1" max="3650" required value="${a.lixeira_dias}"></label></div>
      <h2>Leitura de fotos e digitalizados</h2>
      <div class="par"><label>Idioma do texto<select name="ocr_idiomas">${[['por+eng', 'Português e inglês'], ['por', 'Só português'], ['eng', 'Só inglês']].map(([v, t]) => `<option value="${v}" ${a.ocr_idiomas === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label><label>Máximo de páginas digitalizadas lidas por documento<input type="number" name="ocr_paginas" min="1" max="2000" required value="${a.ocr_paginas}"></label></div>
      <h2>Sistema</h2>
      <label>Fuso horário<select name="fuso">${a.fusos.map(z => `<option ${z === a.fuso ? 'selected' : ''}>${esc(z)}</option>`).join('')}</select></label>
      <label class="marcar"><input type="checkbox" name="proxy" ${a.proxy ? 'checked' : ''}><span>Todo acesso vem pela Cloudflare Tunnel<br><small>Usa o IP informado por ela para frear tentativas de senha. Não ligue se também abre pela rede de casa.</small></span></label>
      <div><button class="primario">Salvar</button></div></form><form class="folha pilha" data-form="kia"><h2>K-ia</h2><p>No painel da K-ia (6.7.74 ou mais nova), aba Aplicações, crie a aplicação “biblioteca” com <b>pode perguntar</b> ligado e cole o token aqui.</p>
      <label>Endereço <small>Use o da rede de casa. Pela Cloudflare, um pedido demorado cai em 100 segundos.</small><input name="url" type="url" value="${esc(k.url)}" placeholder="http://10.14.10.240:9080"></label>
      <label>Token${k.tem_token ? ' <small>em branco = o que já está salvo</small>' : ''}<input name="token" type="password" autocomplete="off" placeholder="kia_…"></label>
      ${m('misto', 'Local e nuvem', 'Médicos, pessoais e sigilosos: só IA local. Na nuvem, só o que for claramente técnico, como normas, protocolos e código.')}${m('local', 'Só IA local', 'Nada sai de casa. Precisa de um modelo do Ollama na aba IAs da K-ia.')}${m('desligada', 'Sem IA', 'Classifica só por palavras-chave.')}
      <label class="marcar"><input type="checkbox" name="propostas" ${a.propostas ? 'checked' : ''}><span>A K-ia pode criar categorias, para eu aprovar<br><small>Só quando nada serve e o documento iria para “Outros”. No máximo 12 esperando aprovação.</small></span></label>
      <div><button class="primario">Salvar e testar</button></div><div id="kia-r"></div></form>
    <form class="folha pilha" data-form="senha"><h2>Senha de entrada</h2><div class="par"><label>Senha atual<input type="password" name="atual" required autocomplete="current-password"></label><label>Nova senha<input type="password" name="nova" required minlength="10" autocomplete="new-password"></label></div><div class="acoes"><button>Trocar senha</button></div></form>
    <div class="acoes"><button data-acao="sair">Sair</button><small>Biblioteca ${esc(E.versao)}</small></div>`;
}

// ---------- API para outros sistemas
let TOKEN = null;
async function telaApi(id) {
  const { sistemas } = await api('sistemas'), eu = location.origin, tecnicas = ['protocolo', 'norma', 'desenvolvimento', 'codigo'];
  if (id !== undefined) {
    const s = id === 'nova' ? { nome: '', categorias: E.categorias.filter(c => tecnicas.includes(c.slug)).map(c => c.id), ativo: 1 } : sistemas.find(x => x.id === +id);
    if (!s) throw new Error('este sistema não existe mais');
    return `<div class="cabeca"><h1>${s.id ? esc(s.nome) : 'Novo sistema'}</h1></div><form class="folha pilha" data-form="sistema" data-id="${s.id || ''}">
      <label>Nome<input name="nome" required maxlength="60" value="${esc(s.nome)}" placeholder="K-ia"></label>
      <fieldset><legend>Categorias que ele pode pesquisar</legend><div class="opcoes">${E.categorias.filter(c => c.slug !== 'indeterminado').map(c => `<label class="marcar"><input type="checkbox" name="cat" value="${c.id}" ${s.categorias.includes(c.id) ? 'checked' : ''}><span>${esc(c.nome)}${c.sigiloso ? ' <small>sigilosa</small>' : ''}</span></label>`).join('')}</div></fieldset>
      <label class="marcar"><input type="checkbox" name="restritos" ${s.restritos ? 'checked' : ''}><span>Incluir sigilosos e com sinal de dado pessoal<br><small>Desligado, nenhum documento médico, com CPF, senha, conta e parecidos aparece, mesmo nas categorias marcadas.</small></span></label>
      <label class="marcar"><input type="checkbox" name="baixar" ${s.baixar ? 'checked' : ''}><span>Pode baixar os arquivos originais<br><small>Desligado, recebe só o texto e os dados.</small></span></label>
      <label class="marcar"><input type="checkbox" name="ativo" ${s.ativo ? 'checked' : ''}><span>Ligado</span></label>
      <div class="acoes"><button class="primario">Salvar</button><a class="botao" href="#/api">Cancelar</a>${s.id ? `<button type="button" data-acao="sis-token" data-id="${s.id}" data-certeza="Trocar o token? O atual para de funcionar na hora.">Trocar o token</button><button type="button" class="perigo" data-acao="sis-apaga" data-id="${s.id}" data-certeza="Apagar este sistema? O token dele para de funcionar.">Apagar</button>` : ''}</div></form>`;
  }
  const t = TOKEN; TOKEN = null;
  return `<div class="cabeca"><h1>API</h1><a class="botao primario" href="#/api/nova">Novo sistema</a></div>
    ${t ? `<div class="folha pilha destaque"><h2>Token de ${esc(t.nome)}</h2><p>Copie agora: ele não aparece de novo.</p><p class="token"><code>${esc(t.token)}</code></p><div><button class="primario" data-copia="${esc(t.token)}">Copiar</button></div></div>` : ''}
    <p class="fraco">Outros sistemas, como a K-ia, pesquisam na Biblioteca por aqui. É só leitura, e cada um vê apenas o que você liberar.</p>
    ${sistemas.length ? `<div class="docs">${sistemas.map(s => `<a href="#/api/${s.id}"><i class="lomba" data-cor="${s.ativo ? '#3b9c6d' : '#64748b'}"></i><span class="meio"><b>${esc(s.nome)}</b><small>${s.visiveis} documento${s.visiveis === 1 ? '' : 's'} em ${s.categorias.map(c => esc(cat(c).nome)).join(', ')}${s.de_fora ? `. ${s.de_fora} de fora por sigilo ou dado pessoal` : ''}</small></span><span class="fim">${s.ativo ? '' : '<span class="selo">desligado</span><br>'}<small>${s.visto ? `${s.usos} pedidos, último ${hora(s.visto)}` : 'ainda não usou'}</small></span></a>`).join('')}</div>` : '<div class="vazio"><b>Nenhum sistema ligado</b><p>Crie um para receber o token.</p></div>'}
    <div class="folha comousar"><h2>Como usar</h2><p>Mande o token no cabeçalho <code>Authorization: Bearer bib_…</code></p>
      <pre>curl -H "Authorization: Bearer bib_SEU_TOKEN" \\
  "${esc(eu)}/api/v1/buscar?q=timeout+do+campo+39&limite=5"</pre>
      <dl><dt>GET /api/v1</dt><dd>O que este token pode ver</dd><dt>/categorias</dt><dd>Categorias liberadas e quantos documentos há em cada uma</dd>
      <dt>/buscar</dt><dd><code>q</code> (palavras ou pergunta), <code>categoria</code>, <code>de</code>, <code>ate</code>, <code>limite</code> até 50, <code>pagina</code>, <code>trechos</code> até 5 por documento</dd>
      <dt>/documentos/ID</dt><dd>Todos os dados de um documento</dd><dt>/documentos/ID/texto</dt><dd>O texto lido, em partes: <code>inicio</code>, <code>tamanho</code></dd><dt>/documentos/ID/arquivo</dt><dd>O original, se o token puder baixar</dd>
      <dt>/mudancas</dt><dd>O que entrou, mudou ou saiu: <code>desde</code> = o <code>cursor</code> da resposta anterior</dd></dl><p><small>Limite: 120 pedidos por minuto.</small></p></div>`;
}

// ---------- janela para escolher a pasta dos documentos
let PASTA = null;
async function janela(em) {
  let r, erro = '';
  try { r = await api('pastas?' + new URLSearchParams({ em })); } catch (e) { if (!PASTA && em !== '/') { erro = e.message; r = await api('pastas?em=/'); } else throw e; }
  mostraJanela(r, erro);
}
function mostraJanela(r, erro = '') {
  PASTA = r;
  const j = $('#janela'), raiz = r.aqui === '/', junto = n => (raiz ? '/' : r.aqui + '/') + n;
  const pode = r.grava && r.vazia && !r.atual;
  j.innerHTML = `<div class="cabeca"><h2>Onde guardar os documentos</h2><button class="leve" data-janela="fecha" aria-label="Fechar">Fechar</button></div>
    <form class="ir" data-form="ir"><input name="em" value="${esc(r.aqui)}" aria-label="Caminho da pasta" spellcheck="false" autocapitalize="off" autocomplete="off"><button>Ir</button></form>
    <p class="perigo" role="alert">${esc(erro)}</p>
    <div class="pastas" role="group" aria-label="Pastas">${raiz ? '' : `<button data-pasta="${esc(r.pai)}">⬑ Voltar um nível</button>`}${r.pastas.map(n => `<button data-pasta="${esc(junto(n))}">📁 ${esc(n)}</button>`).join('') || '<p class="fraco">Nenhuma pasta aqui dentro.</p>'}</div>
    ${r.grava ? `<form class="ir" data-form="pasta-nova"><input name="nome" required maxlength="100" placeholder="nome da pasta nova" aria-label="Nome da pasta nova"><button>Criar pasta</button></form>` : ''}
    <form class="pilha" data-form="mudar"><p class="fraco">${raiz ? 'Abra uma pasta ou digite o caminho, por exemplo /dados/NAS/biblioteca.' : r.atual ? 'Os documentos já ficam nesta pasta.' : !r.grava ? `A Biblioteca não pode gravar aqui. Na máquina, rode <code>sudo chown ${esc(r.dono)} '${esc(r.aqui)}'</code>. Se for NAS por SMB, monte com <code>uid=${esc(r.dono.replace(':', ',gid='))}</code>.` : !r.vazia ? 'Esta pasta já tem coisas dentro. Crie nela uma pasta nova para os documentos.' : `Pasta vazia, com ${tam(r.livre)} livres.`}</p>
      ${pode && E.total ? '<label class="marcar"><input type="checkbox" name="apaga"><span>Apagar da pasta antiga depois de copiar e conferir</span></label>' : ''}
      <div class="acoes"><button class="primario" ${pode ? '' : 'disabled'}>Usar esta pasta</button><button type="button" data-janela="fecha">Cancelar</button></div></form>`;
  if (!j.open) j.showModal();
}

// ---------- classificar de novo (ex.: depois de criar uma categoria)
async function denovo(id, abre = '') {
  const n = id ? cat(+id).total : E.total;
  if (!confirm(`${abre}Classificar de novo ${id ? `os ${n} documentos de “${cat(+id).nome}”` : `todos os ${n} documentos`}?\n\nO que você classificou ou corrigiu à mão não muda. A K-ia analisa um por vez, então pode demorar; dá para acompanhar em “Na fila”.`)) return;
  const r = await api('reanalisar', id ? { categoria: +id } : { todos: true });
  avisa(r.n ? `${r.n} documento(s) na fila para classificar` : 'Nada para classificar: todos foram classificados por você'); mostra();
}

// ---------- rotas
let vez = 0;
async function mostra(silencio) {
  const eu = ++vez;                                            // resposta atrasada não pinta por cima da tela nova
  const h = decodeURIComponent((location.hash || '#/').slice(2)), [a, b] = h.split('/');
  try { if (!silencio || !E) { E = await api('estado'); CHEGOU = Date.now(); } } catch (e) { return; }
  $('#versao').textContent = 'v' + E.versao;
  estantes();
  const estado0 = JSON.parse(sessionStorage.getItem('filtros') || '{}'), fl = estado0.hash === location.hash ? estado0.q : {};
  let html;
  try {
    if (a === 'estante') html = await telaEstante(+b || 0, +(new URLSearchParams(h.split('?')[1]).get('pag') || 0));
    else if (a === 'azkaban') html = await telaAzkaban(+b || 0);
    else if (a === 'cat') {
      const c = cat(+b), ind = c.slug === 'indeterminado';
      html = await telaLista({ cat: b, ...fl, apagar: ind }, c.nome, !c.total ? '' : ind ? `<button class="perigo" data-acao="indet-todos" data-certeza="Excluir de vez os ${c.total} arquivos indeterminados? Não vão para a lixeira.">Excluir todos</button>` : c.slug === 'midia' ? formas('lista', c.id) : `<button data-acao="de-novo" data-id="${c.id}">Classificar de novo</button>` + formas('lista', c.id));
      if (c.proposta) html = proposta(c) + html;
      if (ind && c.total) html = `<div class="nota">Arquivos binários que não reconheço. Não passam pela K-ia e ficam fora da busca e da lista geral. Se confiar em um deles, abra, clique em Editar e escolha outra categoria.</div>` + html;
    }
    else if (a === 'busca') { const q = h.slice(6); if (!silencio) $('#busca input').value = q; html = await telaLista({ q, ...fl }, `Busca: ${q}`); }
    else if (a === 'filtro') html = await telaLista({ filtro: b, ...fl }, { conferir: 'Para conferir', fila: 'Na fila', espera: 'Esperando a K-ia', erro: 'Com erro', lixeira: 'Lixeira' }[b] || b, b === 'espera' && E.espera ? '<button data-acao="kia-tenta">Tentar agora</button>' : b === 'erro' && E.erro ? '<button data-acao="erro-denovo">Tentar todos de novo</button>' : b === 'lixeira' && E.lixeira ? `<button class="perigo" data-acao="esvazia" data-certeza="Apagar de vez ${E.lixeira === 1 ? 'o documento que está' : `os ${E.lixeira} documentos que estão`} na lixeira? Os arquivos saem da pasta dos documentos.">Limpar a lixeira</button>` : '');
    else if (a === 'doc') html = await telaDoc(+b);
    else if (a === 'exames') html = await telaExames();
    else if (a === 'categorias') html = await telaCategorias(b);
    else if (a === 'backup') html = await telaBackup();
    else if (a === 'config') html = await telaAjustes();
    else if (a === 'api') html = await telaApi(b);
    else html = await telaLista(fl, 'Todos os documentos', E.total ? '<button data-acao="de-novo">Classificar de novo</button>' + formas('lista') : '');
  } catch (e) { html = `<div class="vazio"><b>Não deu para abrir</b><p>${esc(e.message)}</p></div>`; }
  if (eu !== vez) return;
  if (a !== 'busca' && !silencio) $('#busca input').value = '';      // a atualização automática não apaga o que você está digitando
  if (silencio && (html === ultima || AR?.vivo)) return;
  ultima = html;
  const y = scrollY;
  $('#tela').innerHTML = html; pinta($('#tela')); selecao(); previa(); andamento(); monta3D();
  if (silencio) scrollTo(0, y);
}
let MEXEU = 0, SEGUE = 0;                                                       // enquanto você lê e rola a tela, Azkaban continua aberta
for (const ev of ['pointerdown', 'keydown', 'wheel', 'touchmove']) addEventListener(ev, () => { if (Date.now() - SEGUE > 30000) MEXEU = Date.now(); }, { passive: true, capture: true });
async function atualiza() {
  if (document.hidden || $('#app').hidden || AR?.vivo) return;
  const f = document.activeElement, tela = (location.hash || '#/').slice(2);
  const mudava = E.mudando.para;
  if (E.azkaban.aberto && tela.startsWith('azkaban') && MEXEU > SEGUE) { SEGUE = Date.now(); api('azkaban/segue', {}).catch(() => { }); }
  try { const n = await api('estado'), sem = e => JSON.stringify({ ...e, andamento: 0 }), mudou = sem(n) !== sem(E); E = n; CHEGOU = Date.now(); andamento(); if (!mudou && !tela.startsWith('backup') && !$('#local progress')) return; } catch { return; }
  estantes();
  if (tela.startsWith('azkaban')) { const ab = !!$('[data-acao=azk-tranca]'); if (ab === E.azkaban.aberto && (tela !== 'azkaban' || $$('#tela input').some(i => i.value))) return; if (ab && !E.azkaban.aberto) { PREVIA = null; AZK = []; avisa('Azkaban trancou sozinha'); return mostra(); } }
  const mexendo = $('#tela').contains(f) && ['INPUT', 'TEXTAREA', 'SELECT'].includes(f.tagName) && !f.matches('[data-sel], [data-sel-pagina]') || document.activeElement?.closest?.('#selecao select');
  if (tela === 'config' && (E.mudando.para || mudava || $('#local progress')) && !mexendo) return mostra(true);
  if (mexendo || /editar$|^categorias\/|^config|^api/.test(tela) || (tela.startsWith('backup') && $$('[data-form=google] input').some(i => i.value !== i.defaultValue))) return;
  if (tela.startsWith('doc/') && !$('.nota')) return;            // não recarrega o PDF que você está lendo
  mostra(true);
}
function comeca() { $('#app').hidden = false; clearInterval(relogio); relogio = setInterval(atualiza, 4000); mostra(); }

// ---------- envio
const fila = []; let enviando = false;
const LIXO = /(^|\/)(\.DS_Store|Thumbs\.db|desktop\.ini|~\$[^/]*|\._[^/]*)$|(^|\/)(\.git|\.Trashes|@eaDir|\$RECYCLE\.BIN|System Volume Information|__MACOSX)\//i;
// lista: [{ f: File, caminho: 'Pasta/sub/arquivo.pdf' }]
function envia(lista, naoLidos = 0) {
  lista = lista.filter(x => !LIXO.test(x.caminho));
  if (naoLidos) avisa(`${naoLidos} item(ns) da pasta não puderam ser lidos pelo navegador`);
  if (!lista.length) { if (!naoLidos) avisa('Nenhum arquivo para enviar'); return; }
  const azk = /^#\/azkaban/.test(location.hash);
  if (azk && !E.azkaban.existe) { avisa('Crie primeiro a senha de Azkaban'); return; }
  if (azk && !confirm(`Trancar ${lista.length === 1 ? 'este arquivo' : `estes ${lista.length} arquivos`} em Azkaban?\n\nCancelar = não envia nada.`)) return;
  const c = location.hash.match(/^#\/(?:cat|estante)\/(\d+)/), escolhida = c && cat(+c[1]);
  const usa = escolhida && escolhida.slug !== 'outros' && confirm(`Guardar ${lista.length === 1 ? 'este documento' : `estes ${lista.length} documentos`} direto em “${escolhida.nome}”?\n\nCancelar = deixar a K-ia descobrir a categoria.`) ? escolhida.slug : '';
  if (!fila.some(x => !x.st)) fila.length = 0;
  for (const { f, caminho } of lista) fila.push({ f, azk, cat: usa, pct: 0, st: f.size ? '' : 'vazio, não enviado', tipo: f.size ? '' : 'vazio', origem: caminho.split('/').slice(0, -1).join('/'), caminho });
  $('#envios').hidden = false; desenha(); if (!enviando) proximo();
}
function desenha() {
  const n = t => fila.filter(x => x.tipo === t).length, falta = fila.filter(x => !x.st).length, atual = fila.find(x => !x.st), erros = fila.filter(x => x.tipo === 'erro');
  const conta = [[n('novo'), 'guardado(s)'], [n('versao'), 'guardado(s) como outra versão'], [n('igual'), 'já existia(m), sobreposto(s)'], [n('suspeito'), 'em Indeterminados'], [n('vazio'), 'vazio(s), não enviado(s)'], [erros.length, 'com erro']].filter(x => x[0]).map(x => x.join(' ')).join(', ');
  const linha = x => `<div>${esc(x.caminho)} ${x.st ? `<small class="${x.tipo === 'erro' ? 'perigo' : ''}">${esc(x.st)}</small>` : `<progress max="1" value="${x.pct}"></progress>`}</div>`;
  $('#envios').innerHTML = `<div class="cabeca"><b>${falta ? `Enviando ${fila.length - falta + 1} de ${fila.length}` : 'Envio terminado'}</b>${falta ? '' : `${erros.length ? '<button data-repete>Tentar os que falharam</button>' : ''}<button class="leve" data-fecha>Fechar</button>`}</div>`
    + (atual ? linha(atual) : '') + (conta ? `<div><small>${conta}</small></div>` : '') + [...erros, ...fila.filter(x => x.tipo === 'suspeito')].slice(0, 30).map(linha).join('') + fila.filter(x => x.st && !['erro', 'suspeito'].includes(x.tipo)).slice(-8).reverse().map(linha).join('');
}
function proximo(vez = 0) {
  const x = fila.find(x => !x.st);
  enviando = !!x;
  if (!x) { mostra(true); atualiza(); return; }
  const r = new XMLHttpRequest();
  r.open('PUT', '/api/enviar?' + new URLSearchParams({ nome: x.f.name, cat: x.cat, mod: x.f.lastModified || 0, origem: x.origem, ...(x.azk ? { azkaban: 1 } : {}) }));
  r.setRequestHeader('X-Biblioteca', '1');
  r.upload.onprogress = e => { x.pct = e.loaded / (e.total || 1); const p = $('#envios progress'); if (p) p.value = x.pct; };
  r.onloadend = () => {
    let j = {}; try { j = JSON.parse(r.responseText); } catch { }
    if (!r.status && vez < 2) return setTimeout(proximo, 2000 * (vez + 1), vez + 1);           // a rede piscou: tenta de novo sozinho
    if (r.status === 200 && j.azkaban) { x.tipo = 'novo'; x.st = 'trancado em Azkaban' + (j.fora ? '. Atenção: já existe uma cópia igual fora de Azkaban, na Biblioteca' : ''); }
    else if (r.status === 200) { x.tipo = j.suspeito ? 'suspeito' : j.repetido ? 'igual' : j.versao ? 'versao' : 'novo'; x.st = j.suspeito ? 'binário desconhecido: foi para Indeterminados' : j.repetido ? `já existia${j.nome !== x.f.name ? ` como ${j.nome}` : ''}, sobreposto` : j.versao ? 'mesmo nome, conteúdo diferente: ficaram as duas versões' : 'guardado'; }
    else { x.tipo = 'erro'; x.st = r.status === 413 && !j.erro ? 'grande demais para a Cloudflare: envie pela rede de casa' : j.erro || 'a conexão caiu, ou o arquivo mudou durante o envio'; }
    desenha(); proximo();
  };
  r.send(x.f);
}
addEventListener('beforeunload', e => { if (enviando) e.preventDefault(); });

// ---------- cliques e formulários
document.addEventListener('error', e => {                                       // página que não deu para desenhar
  if (e.target.matches?.('.ver img')) { const p = document.createElement('p'); p.className = 'falhou'; p.textContent = `Não consegui mostrar: ${e.target.alt}. Use Baixar.`; e.target.replaceWith(p); }
}, true);
document.addEventListener('load', e => { if (e.target.matches?.('.folhas img')) e.target.classList.add('pronta'); }, true);
document.addEventListener('click', tenta(async e => {
  const b = e.target.closest('button'); const est = e.target.closest('#estantes a');
  if (est) { $('#estantes').classList.remove('aberta'); sessionStorage.removeItem('filtros'); if (est.getAttribute('href') === (location.hash || '#/')) mostra(); }      // pelo menu, a lista abre inteira
  if (!b) { if (!e.target.closest('#estantes')) $('#estantes').classList.remove('aberta'); return; }
  const id = +(location.hash.match(/^#\/doc\/(\d+)/) || [])[1], a = b.dataset.acao;
  if (b.id === 'menu') { e.stopPropagation(); return $('#estantes').classList.toggle('aberta'); }
  if (b.id === 'enviar') return $('#arquivos').click();
  if (b.id === 'enviar-pasta') return $('#pasta').click();
  if ('repete' in b.dataset) { fila.forEach(x => { if (x.tipo === 'erro') Object.assign(x, { st: '', tipo: '', pct: 0 }); }); desenha(); if (!enviando) proximo(); return; }
  if ('fecha' in b.dataset) { fila.length = 0; $('#envios').hidden = true; return; }
  if (b.dataset.certeza && !confirm(b.dataset.certeza)) return;
  if (b.dataset.pag !== undefined) { filtra({ pag: b.dataset.pag }, true); return scrollTo(0, 0); }
  if (b.dataset.pasta !== undefined) return janela(b.dataset.pasta);
  if (b.dataset.janela === 'fecha') return $('#janela').close();
  if (b.dataset.janela === 'abre') { PASTA = null; const a = (await api('ajustes')).onde; return janela(a.padrao ? '/' : a.atual); }
  if (a === 'pasta-padrao') { await api('mudar', { padrao: true }); return mostra(); }
  if (b.dataset.estante !== undefined) { location.hash = location.hash.split('?')[0] + '?pag=' + b.dataset.estante; return; }
  if (a === 'azk-envia') return $('#arquivos').click();
  if (a === 'azk-tranca') { await api('azkaban/trancar', {}); PREVIA = null; AZK = []; if (location.hash !== '#/azkaban') location.hash = '#/azkaban'; else await mostra(); return avisa('Azkaban trancada'); }
  if (a === 'azk-retira') { const r = await api(`azkaban/${b.dataset.id}/retirar`, {}); location.hash = '#/doc/' + r.id; return avisa('Voltou para a Biblioteca, marcado como sigiloso'); }
  if (a === 'azk-apaga') { const i = b.dataset.id; await api(`azkaban/${i}/apagar`, {}); location.hash = '#/azkaban'; return avisa('Apagado', () => api(`azkaban/${i}/desfazer`, {})); }
  if (a === 'azk-prende') { const x = NAV?.id === id && (NAV.proximo || NAV.anterior), r = await prende({ ids: [id] }, 1); if (!r) return; avisa(r.dito); if (!r.n) return; PRONTAS.delete(id); if (x) return vai(x); location.hash = NAV?.lista.hash || '#/'; return; }
  if (a === 'prop-sim') { await api('categorias/aprovar', { id: +b.dataset.id }); avisa('Categoria aprovada'); return mostra(); }
  if (a === 'prop-nao') { await api('categorias/recusar', { id: +b.dataset.id }); avisa('Proposta recusada'); if (location.hash.startsWith('#/cat/')) location.hash = '#/categorias'; else mostra(); return; }
  if (b.dataset.vinculo) { await api('vinculos', { a: id, b: +b.dataset.vinculo, desfaz: !!b.dataset.desfaz }); return mostra(); }
  if (b.dataset.bk) { await api('backup/' + b.dataset.bk, {}); return mostra(); }
  if (a === 'sair') { await api('sair', {}); return porta(false); }
  if (a === 'conferido') { await api('docs/' + id, { conferido: true }); return mostra(); }
  if (a === 'reanalisar') { await api(`docs/${id}/reanalisar`, {}); avisa('Voltou para a fila'); return mostra(); }
  if (a === 'restaurar') { await api(`docs/${id}/restaurar`, {}); return mostra(); }
  if (a === 'apagar') {
    const devez = 'devez' in b.dataset, x = NAV?.id === id && (NAV.proximo || NAV.anterior), volta = '#/doc/' + id;
    const r = await api('excluir', { ids: [id], de_vez: devez });
    avisa(devez ? 'Apagado' : 'Foi para a lixeira', async () => { const d = await api('desfazer-exclusao', { lote: r.lote }); location.hash = volta; return d; });
    if (x) return vai(x);
    location.hash = NAV?.lista.hash || '#/'; return;
  }
  if (b.dataset.aba) { const c = $('#previa'), r = PREVIA.r; r.aba = +b.dataset.aba; return pintaPrevia(c, r); }
  if (a === 'copia-texto') b.dataset.copia = $('#puro').textContent;
  if (b.dataset.copia) { try { await navigator.clipboard.writeText(b.dataset.copia); } catch { const x = document.createElement('textarea'); x.value = b.dataset.copia; document.body.append(x); x.select(); document.execCommand('copy'); x.remove(); } return avisa('Copiado'); }
  if (a === 'sis-token') { const r = await api('sistemas', { id: +b.dataset.id, novo_token: true }); TOKEN = { ...r, nome: $('[name=nome]').value }; location.hash = '#/api'; return; }
  if (a === 'sis-apaga') { await api('sistemas/' + b.dataset.id, null, 'DELETE'); location.hash = '#/api'; return; }
  if (a === 'sem-filtro') { sessionStorage.removeItem('filtros'); return mostra(); }
  if (a === 'sel-limpa') { SEL.ids.clear(); SEL.todos = false; return selecao(); }
  if (a === 'sel-tudo') { SEL.todos = true; return selecao(); }
  if (a === 'mover') {
    const c = $('#selecao select').value; if (!c) { $('#selecao select').focus(); return avisa('Escolha para onde mover'); }
    const n = SEL.todos ? +$('#selecao').dataset.total : SEL.ids.size;
    b.disabled = true;
    try { return await leva(c, SEL.todos ? { lista: JSON.parse(sessionStorage.getItem('lista')).q } : { ids: [...SEL.ids] }, n); } finally { b.disabled = false; }
  }
  if (a === 'desfaz') { const f = DESFAZ; if (!f) return; DESFAZ = null; const r = await f(); await mostra(); return avisa(`Desfeito: ${r.n} documento${r.n === 1 ? ' voltou' : 's voltaram'}`); }
  if (b.dataset.vai) return vai(NAV?.[b.dataset.vai]);
  if (b.dataset.exclui) return exclui({ ids: [+b.dataset.exclui], de_vez: true }, 'Excluído');
  if (a === 'esvazia') return exclui({ lixeira: true });
  if (a === 'indet-todos') return exclui({ indeterminados: true });
  if (a === 'de-novo') return denovo(b.dataset.id);
  if (a === 'kia-tenta') { const r = await api('kia/tentar', {}); avisa(`Tentando de novo ${r.n} documento(s)`); return mostra(); }
  if (a === 'erro-denovo') { await api('reanalisar', { filtro: 'erro' }); return mostra(); }
  if (a === 'cat-outros') { const r = await api('reanalisar', { categoria: +b.dataset.id }); return avisa(`${r.n} documento(s) voltaram para a fila`); }
  if (a === 'cat-apaga' && confirm('Apagar esta categoria? Os documentos dela vão para “Outros”.')) { await api('categorias/' + location.hash.split('/')[2], null, 'DELETE'); location.hash = '#/categorias'; }
}));
function filtra(q, soma) { const e = JSON.parse(sessionStorage.getItem('filtros') || '{}'); sessionStorage.setItem('filtros', JSON.stringify({ hash: location.hash, q: soma && e.hash === location.hash ? { ...e.q, ...q } : q })); mostra(true); }
document.addEventListener('change', tenta(async e => {
  if (['arquivos', 'pasta'].includes(e.target.id)) { const l = [...e.target.files].map(f => ({ f, caminho: f.webkitRelativePath || f.name })); e.target.value = ''; return envia(l); }
  if ('selPagina' in e.target.dataset) { SEL.todos = false; $$('[data-sel]').forEach(i => SEL.ids[e.target.checked ? 'add' : 'delete'](+i.dataset.sel)); if (!e.target.checked) SEL.ids.clear(); return selecao(); }
  if (e.target.dataset.prop && e.target.value) { const p = +e.target.dataset.prop, n = +e.target.value; if (!confirm(`Juntar “${cat(p).nome}” com “${cat(n).nome}”? Os documentos vão para lá e a proposta some.`)) { e.target.value = ''; return; } await api('categorias/recusar', { id: p, para: n }); location.hash = '#/cat/' + n; return; }
  const f = e.target.closest('form'); if (!f) return;
  if (f.dataset.form === 'filtros') filtra(Object.fromEntries(new FormData(f)));
  if (f.dataset.form === 'liga' && e.target.value) { await api('vinculos', { a: +location.hash.split('/')[2], b: +e.target.value }); mostra(); }
}));
document.addEventListener('focusin', tenta(async e => {                        // só busca a lista quando a pessoa abre o seletor
  const s = e.target.closest?.('[data-form=liga] select'); if (!s || s.dataset.cheio) return;
  s.dataset.cheio = 1;
  const d = await api('docs/' + location.hash.split('/')[2]), c = E.categorias.find(c => c.papel === (d.papel === 'pedido' ? 'resultado' : 'pedido')), r = await api('docs?cat=' + c.id);
  r.docs.forEach(x => s.add(new Option(`${dia(x.data_doc) || 'sem data'} ${x.titulo || x.nome}${x.pessoa ? ` (${x.pessoa})` : ''}`, x.id)));
}));
document.addEventListener('submit', tenta(async e => {
  const f = e.target; if (f.closest('#porta')) return;
  e.preventDefault();
  const d = Object.fromEntries(new FormData(f)), t = f.dataset.form;
  if (f.id === 'busca') { const q = d.q.trim(); location.hash = q ? '#/busca/' + encodeURIComponent(q) : '#/'; return; }
  if (t === 'doc') {
    const id = location.hash.split('/')[2];
    const c = {}; (d.campos || '').split('\n').forEach(l => { const i = l.indexOf(':'); if (i > 0) c[l.slice(0, i).trim()] = l.slice(i + 1).trim(); });
    await api('docs/' + id, { ...d, campos: c, etiquetas: d.etiquetas.split(','), sigiloso: !!d.sigiloso, ...($('[name=liberado]', f) ? { liberado: !!d.liberado } : {}), conferido: true, ...(d.exames !== undefined ? { exames: d.exames.split('\n') } : {}) });
    avisa('Salvo'); location.hash = '#/doc/' + id;
  }
  if (t === 'sistema') {
    const r = await api('sistemas', { id: +f.dataset.id || undefined, nome: d.nome, categorias: $$('[name=cat]:checked', f).map(i => +i.value), restritos: !!d.restritos, baixar: !!d.baixar, ativo: !!d.ativo });
    if (r.token) TOKEN = { ...r, nome: d.nome }; avisa('Salvo'); location.hash = '#/api';
  }
  if (t === 'categoria') { const nova = !f.dataset.id; await api('categorias', { ...d, sigiloso: !!d.sigiloso, id: f.dataset.id || undefined }); avisa(nova ? 'Categoria criada' : 'Salvo'); location.hash = '#/categorias'; if (nova && E.total) await denovo('', `Categoria “${d.nome}” criada.\n\n`); }
  if (t === 'kia') {
    const { propostas, ...dk } = d; await api('ajustes', { propostas: !!propostas }); const r = await api('kia', dk);
    $('#kia-r').innerHTML = r.locais ? `<p class="chegou">A K-ia respondeu. IA local: <b>${esc(r.locais.join(', ') || 'nenhuma')}</b>.</p>${r.locais.length ? '' : '<p class="falta">Sem IA local, os documentos médicos e pessoais ficam só na classificação por palavras-chave. Cadastre um modelo do Ollama na aba IAs da K-ia.</p>'}` : '<p>Salvo.</p>';
  }
  if (['ir', 'pasta-nova', 'mudar'].includes(t)) {                 // o erro aparece dentro da janela, que fica por cima do resto
    try {
      if (t === 'ir') return await janela(d.em.trim() || '/');
      if (t === 'pasta-nova') return mostraJanela(await api('pastas', { em: PASTA.aqui, nome: d.nome }));
      await api('mudar', { pasta: PASTA.aqui, apaga: !!d.apaga }); $('#janela').close(); return mostra();
    } catch (x) { $('#janela [role=alert]').textContent = x.message; return; }
  }
  if (t === 'ajustes') { await api('ajustes', { ...d, entrada: !!d.entrada, proxy: !!d.proxy }); avisa('Salvo'); mostra(); }
  if (t === 'azk-cria') { if (d.senha !== d.outra) throw new Error('as duas senhas estão diferentes'); await api('azkaban/criar', { senha: d.senha }); avisa('Azkaban pronta'); return mostra(); }
  if (t === 'azk-abre') { const i = $('[name=senha]', f); try { await api('azkaban/abrir', d); } catch (x) { i.value = ''; i.focus(); throw x; } return mostra(); }
  if (t === 'azk-senha') { await api('azkaban/senha', d); f.reset(); avisa('Senha de Azkaban trocada. Abra com a nova.'); return mostra(); }
  if (t === 'senha') { await api('senha', d); f.reset(); avisa('Senha trocada. Os outros aparelhos vão pedir a nova.'); }
  if (t === 'google') { await api('backup/google', d); f.reset(); ultima = ''; mostra(); }
  if (t === 'bk-config') { await api('backup/config', { ligado: !!d.ligado, hora: d.hora }); avisa('Salvo'); mostra(); }
}));
let arrasto = 0;
const temArq = e => [...(e.dataTransfer?.types || [])].includes('Files') && !$('#app').hidden;
addEventListener('dragenter', e => { if (temArq(e)) { arrasto++; $('#soltar').hidden = false; } });
addEventListener('dragleave', e => { if (temArq(e) && --arrasto <= 0) { arrasto = 0; $('#soltar').hidden = true; } });
addEventListener('dragover', e => { if (temArq(e)) e.preventDefault(); });
addEventListener('drop', async e => {
  if (!temArq(e)) return; e.preventDefault(); arrasto = 0; $('#soltar').hidden = true;
  const l = []; let ruins = 0;
  const entra = async x => {                                                   // arquivo ou pasta, com todas as subpastas
    try {
      if (x.isFile) l.push({ f: await new Promise((s, n) => x.file(s, n)), caminho: x.fullPath.replace(/^\//, '') });
      else if (x.isDirectory) { const r = x.createReader(); for (let p; (p = await new Promise((s, n) => r.readEntries(s, n))).length;) for (const y of p) await entra(y); }   // vem de 100 em 100
    } catch { ruins++; }
  };
  const itens = [...e.dataTransfer.items].filter(i => i.kind === 'file').map(i => i.webkitGetAsEntry?.() || i.getAsFile());
  avisa('Lendo as pastas…');
  for (const x of itens) if (x instanceof File) l.push({ f: x, caminho: x.name }); else if (x) await entra(x);
  envia(l, ruins);
});
addEventListener('hashchange', () => { mostra(); $('#tela').focus({ preventScroll: true }); scrollTo(0, 0); });
api('estado').then(e => { E = e; comeca(); }).catch(e => { if ($('#porta').hidden) avisa(e.message); });
