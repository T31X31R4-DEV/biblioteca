"""Biblioteca: servidor web (painel e API)."""
import hashlib, hmac, http.cookies, json, mimetypes, os, pathlib, re, secrets, shutil, threading, time, traceback, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import azkaban, backup, banco, classifica, escritorio, exames, externo, fila, kia, leitura, pastas

AQUI = pathlib.Path(__file__).parent / "static"
PORTA = int(os.environ.get("PORTA", "9180"))
NA_TELA = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self'; media-src 'self'; frame-src 'self'; frame-ancestors 'self'; form-action 'self'; base-uri 'none'"
codigo_inicial = secrets.token_hex(4).upper()
_erros, _trava = {}, threading.Lock()
TXT = lambda v: json.dumps(v, ensure_ascii=False)


class Erro(Exception):
    def __init__(self, c, m):
        super().__init__(m); self.c = c


def cifra(senha, sal=None):
    sal = sal or secrets.token_bytes(16)
    return sal.hex() + "$" + hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 15, r=8, p=1, maxmem=2 ** 26).hex()


def freia(ip, errou=None):
    """5 erros em 10 minutos: espera."""
    with _trava:
        l = [t for t in _erros.get(ip, []) if time.time() - t < 600]
        if errou:
            l.append(time.time())
        _erros[ip] = l if errou is not False else []
        if errou is None and len(l) >= 5:
            raise Erro(429, "muitas tentativas; espere 10 minutos")


def consulta(t):
    """O que a pessoa digitou → consulta do FTS5. Entre aspas = frase exata; -palavra = sem ela."""
    sim, nao = [], []
    for menos, frase, p in re.findall(r'(-?)(?:"([^"]+)"|(\S+))', t):
        partes = re.findall(r"\w+", frase or p)
        if partes:
            e = '"' + " ".join(partes) + '"' + ("" if frase else "*")
            (nao if menos else sim).append(e)
    return (" AND ".join(sim) + "".join(f" NOT {n}" for n in nao)) if sim else ""


CARTAO = "d.id, d.nome, d.ext, d.tamanho, d.criado, d.data_doc, d.titulo, d.resumo, d.categoria, d.metodo, d.pessoa, d.etiquetas, d.estado, d.erro, d.conferir, d.ia_pendente, d.sigiloso, d.lixo, d.origem, d.leitura, d.paginas, (SELECT COUNT(*) FROM docs v WHERE v.nome=d.nome AND (v.origem=d.origem OR v.origem='' OR d.origem='') AND v.lixo IS NULL AND v.id<=d.id) versao, (SELECT COUNT(*) FROM docs v WHERE v.nome=d.nome AND (v.origem=d.origem OR v.origem='' OR d.origem='') AND v.lixo IS NULL) versoes"
FILTROS = {"conferir": "d.conferir=1 AND d.estado='pronto'", "fila": "d.estado IN ('fila','lendo','lido','analisando')", "espera": "(d.estado='pronto' AND d.ia_pendente=1)", "erro": "d.estado='erro'"}

FORA = "COALESCE(d.categoria,0)<>(SELECT id FROM categorias WHERE slug='indeterminado')"          # suspeitos não se misturam com o resto


def _procura(q):
    """(de, onde, argumentos, ordem, tem busca) da lista que a pessoa está vendo; None se a busca não diz nada."""
    onde, a = ["d.lixo IS " + ("NOT NULL AND d.apagar IS NULL" if q.get("filtro") == "lixeira" else "NULL")], []
    if q.get("cat"):
        onde.append("d.categoria=?"); a.append(int(q["cat"]))
    if q.get("filtro") in FILTROS:
        onde.append(FILTROS[q["filtro"]])
    if not q.get("cat") and q.get("filtro") != "lixeira":
        onde.append(FORA)
    for k, op in (("de", ">="), ("ate", "<=")):
        if re.fullmatch(r"\d{4}-\d\d-\d\d", q.get(k, "")):
            onde.append(f"COALESCE(d.data_doc, date(d.criado,'unixepoch','localtime')) {op} ?"); a.append(q[k])
    if q.get("pessoa"):
        onde.append("d.pessoa=?"); a.append(q["pessoa"])
    f = consulta(q.get("q", ""))
    if q.get("q", "").strip() and not f:
        return None
    de = "docs d" + (" JOIN busca ON busca.rowid=d.id" if f else "")
    if f:
        onde.append("busca MATCH ?"); a.append(f)
    ordem = "bm25(busca, 10, 6, 6, 4, 4, 1), d.id DESC" if f else "COALESCE(d.data_doc, date(d.criado,'unixepoch','localtime')) DESC, d.id DESC" if q.get("cat") else "d.id DESC"
    return de, " AND ".join(onde), a, ordem, bool(f)


def lista(q):
    p = _procura(q)
    if not p:
        return {"docs": [], "total": 0}
    (de, w, a, ordem, f), n, pag = p, min(200, max(10, int(q.get("por") or 50))), max(0, int(q.get("pag") or 0))
    trecho = ", snippet(busca, 5, char(1), char(2), '…', 22) trecho" if f else ""
    docs = banco.q(f"SELECT {CARTAO}{trecho} FROM {de} WHERE {w} ORDER BY {ordem} LIMIT {n} OFFSET {n * pag}", a)
    for d in docs:
        d["etiquetas"] = json.loads(d["etiquetas"])
    return {"docs": docs, "total": banco.um(f"SELECT COUNT(*) n FROM {de} WHERE {w}", a)["n"], "por_pagina": n}


def vizinhos(i, q):
    """O documento antes e o depois deste, na mesma ordem da lista de onde a pessoa veio."""
    p = _procura(q)
    ids = [r["id"] for r in banco.q(f"SELECT d.id FROM {p[0]} WHERE {p[1]} ORDER BY {p[3]}", p[2])] if p else []
    if i not in ids:
        return {"pos": 0, "total": len(ids)}
    k = ids.index(i)
    nome = lambda x: banco.um("SELECT id, CASE WHEN titulo<>'' THEN titulo ELSE nome END titulo FROM docs WHERE id=?", (x,))
    return {"pos": k + 1, "total": len(ids), "anterior": nome(ids[k - 1]) if k else None, "proximo": nome(ids[k + 1]) if k + 1 < len(ids) else None}


def doc(i):
    d = banco.um("SELECT * FROM docs WHERE id=?", (i,))
    if not d:
        raise Erro(404, "documento não encontrado")
    return d


def ligacoes(i):
    return banco.q("""SELECT v.estado, v.exames, v.motivo, v.pedido, v.resultado, o.id outro, o.titulo, o.nome, o.data_doc, o.pessoa FROM vinculos v
                      JOIN docs o ON o.id = CASE WHEN v.pedido=?1 THEN v.resultado ELSE v.pedido END WHERE (v.pedido=?1 OR v.resultado=?1) AND v.estado<>'recusado' AND o.lixo IS NULL ORDER BY v.estado, o.data_doc""", (i,))


def detalhe(i):
    d = doc(i)
    for k in ("campos", "exames", "etiquetas", "travado"):
        d[k] = json.loads(d[k])
    t = (banco.um("SELECT texto FROM busca WHERE rowid=?", (i,)) or {}).get("texto") or ""
    papel = (banco.um("SELECT papel FROM categorias WHERE id=?", (d["categoria"],)) or {}).get("papel") or ""
    if d["ext"] == "pdf" and not d["paginas"] and (banco.ARQUIVOS / d["caminho"]).is_file():      # ainda na fila
        d["paginas"] = leitura.paginas_pdf(banco.ARQUIVOS / d["caminho"])
    return {**d, "texto": t[:60000], "texto_total": len(t), "papel": papel, "mesmo_nome": banco.q("SELECT id, tamanho, criado, origem, caminho FROM docs WHERE nome=? AND id<>? AND lixo IS NULL ORDER BY criado DESC LIMIT 50", (d["nome"], i)), **banco.um("SELECT COUNT(*) versoes, SUM(id<=?) versao FROM docs WHERE nome=? AND (origem=? OR origem='' OR ?='') AND lixo IS NULL", (i, d["nome"], d["origem"], d["origem"])), "ligacoes": [{**v, "exames": json.loads(v["exames"])} for v in ligacoes(i)] if papel else [],
            "situacao": exames.situacao(i) if papel == "pedido" else [], "midia": "audio" if d["ext"] in leitura.AUDIO else "video" if d["ext"] in leitura.VIDEO else "", "previa": escritorio.previa_de(d["ext"]), "na_tela": d["ext"] in NA_TELA or d["ext"] in leitura.IMAGENS}


def edita(i, j):
    d = doc(i)
    novo, trav = {}, set(json.loads(d["travado"]))
    if "categoria" in j:
        c = banco.um("SELECT id, papel FROM categorias WHERE id=?", (int(j["categoria"]),))
        if not c:
            raise Erro(400, "categoria não encontrada")
        novo.update(categoria=c["id"], metodo="voce", confianca=1, conferir=0)
        if c["papel"] and not json.loads(d["exames"]) and "exames" not in j:
            novo["exames"] = TXT(exames.acha((banco.um("SELECT texto FROM busca WHERE rowid=?", (i,)) or {}).get("texto") or ""))
    for k, n in (("titulo", 200), ("resumo", 3000), ("pessoa", 120)):
        if k in j:
            novo[k] = str(j[k] or "").strip()[:n]
    if "data_doc" in j:
        if j["data_doc"] and not re.fullmatch(r"\d{4}-\d\d-\d\d", str(j["data_doc"])):
            raise Erro(400, "data inválida")
        novo["data_doc"] = j["data_doc"] or None
    if "etiquetas" in j:
        novo["etiquetas"] = TXT([str(e).strip()[:80] for e in j["etiquetas"] if str(e).strip()][:30])
    if "exames" in j:
        novo["exames"] = TXT(exames.canoniza(j["exames"]))
    if "campos" in j:
        novo["campos"] = TXT({str(k)[:80]: str(v)[:3000] for k, v in j["campos"].items() if str(v).strip()})
    if j.get("conferido"):
        cs = json.loads(novo.get("campos", d["campos"]))
        if cs.pop(fila.DUVIDA, None):
            novo["campos"] = TXT(cs)
    # só o que você mudou de verdade fica travado; o resto pode melhorar numa nova análise
    mexeu = {k for k in novo if k not in ("metodo", "confianca", "conferir") and str(novo[k] or "") != str(d[k] or "")}
    for k in ("sigiloso", "liberado"):
        if k in j:
            novo[k] = int(bool(j[k]))
    if j.get("conferido"):
        novo["conferir"] = 0
        mexeu |= {"categoria"} if d["categoria"] else set()
    if novo:
        novo["travado"] = TXT(sorted(trav | mexeu))
        banco.x(f"UPDATE docs SET {', '.join(f'{k}=?' for k in novo)} WHERE id=?", (*novo.values(), i))
        fila.indexa(i); exames.vincula()
    return detalhe(i)


def _escolhidos(j):
    """Os documentos marcados na tela: pelos números, ou todos os de uma lista (as outras páginas também)."""
    if j.get("lista") is None:
        return sorted({int(i) for i in j.get("ids") or []})
    p = _procura({k: str(v) for k, v in dict(j["lista"]).items()})
    return [r["id"] for r in banco.q(f"SELECT d.id FROM {p[0]} WHERE {p[1]}", p[2])] if p else []


def move(j):
    """Vários documentos para outra categoria de uma vez: pelos números, ou todos os de uma lista."""
    c = banco.um("SELECT id, papel FROM categorias WHERE id=?", (int(j["categoria"]),))
    if not c:
        raise Erro(400, "categoria não encontrada")
    ids = _escolhidos(j)
    antes = []
    with banco.transacao():
        for i in ids:
            d = banco.um("SELECT id, categoria, metodo, confianca, conferir, travado, exames FROM docs WHERE id=? AND lixo IS NULL", (i,))
            if not d or d["categoria"] == c["id"]:
                continue
            ex = d["exames"]
            if c["papel"] and not json.loads(ex):
                ex = TXT(exames.acha((banco.um("SELECT texto FROM busca WHERE rowid=?", (i,)) or {}).get("texto") or ""))
            banco.x("UPDATE docs SET categoria=?, metodo='voce', confianca=1, conferir=0, travado=?, exames=? WHERE id=?", (c["id"], TXT(sorted({*json.loads(d["travado"]), "categoria"})), ex, i))
            antes.append(d)
        if antes:
            banco.grava("desfazer", {"para": c["id"], "docs": antes})
    if antes:
        exames.vincula()
    return {"n": len(antes), "ja_estavam": len(ids) - len(antes)}


def desfaz():
    """Volta a última mudança em grupo. O que você mexeu depois dela fica como está."""
    u, n = banco.le("desfazer") or {"docs": []}, 0
    with banco.transacao():
        for d in u["docs"]:
            n += banco.x("UPDATE docs SET categoria=?, metodo=?, confianca=?, conferir=?, travado=?, exames=? WHERE id=? AND categoria=?",
                         (d["categoria"], d["metodo"], d["confianca"], d["conferir"], d["travado"], d["exames"], d["id"], u["para"])).rowcount
        banco.grava("desfazer", None)
    exames.vincula()
    return {"n": n}


def categoria_salva(j):
    nome = str(j.get("nome") or "").strip()[:60]
    if not nome:
        raise Erro(400, "dê um nome à categoria")
    v = {"nome": nome, "descricao": str(j.get("descricao") or "").strip()[:600], "palavras": re.sub(r"\s*[,\n;]\s*", ", ", str(j.get("palavras") or "")).strip(", ")[:3000],
         "campos": str(j.get("campos") or "").strip()[:500], "proposta": 0, "sigiloso": int(bool(j.get("sigiloso"))), "cor": j["cor"] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(j.get("cor"))) else "#64748b"}
    if j.get("id"):
        if not banco.um("SELECT 1 FROM categorias WHERE id=?", (int(j["id"]),)):
            raise Erro(404, "categoria não encontrada")
        banco.x(f"UPDATE categorias SET {', '.join(f'{k}=?' for k in v)} WHERE id=?", (*v.values(), int(j["id"])))
        return int(j["id"])
    base = re.sub(r"[^a-z0-9]+", "-", exames.sem_acento(nome)).strip("-")[:40] or "categoria"
    slug, n = base, 2
    while banco.um("SELECT 1 FROM categorias WHERE slug=?", (slug,)):
        slug, n = f"{base}-{n}", n + 1
    o = banco.um("SELECT COALESCE(MAX(ordem),0)+1 o FROM categorias WHERE ordem<9998")["o"]
    return banco.x("INSERT INTO categorias (slug, ordem, nome, descricao, palavras, campos, proposta, sigiloso, cor) VALUES (?,?,?,?,?,?,?,?,?)", (slug, o, *v.values())).lastrowid


def categoria_apaga(i):
    c = banco.um("SELECT * FROM categorias WHERE id=?", (i,))
    if not c or c["slug"] in ("outros", *classifica.AUTOMATICAS) or c["papel"]:
        raise Erro(400, "esta categoria não pode ser apagada" + (": o vínculo entre pedidos e resultados depende dela" if c and c["papel"] else ""))
    outros = banco.um("SELECT id FROM categorias WHERE slug='outros'")["id"]
    with banco.transacao():
        for d in banco.q("SELECT id, travado FROM docs WHERE categoria=?", (i,)):
            banco.x("UPDATE docs SET categoria=?, conferir=1, travado=? WHERE id=?", (outros, TXT([t for t in json.loads(d["travado"]) if t != "categoria"]), d["id"]))
        banco.x("DELETE FROM categorias WHERE id=?", (i,))


def reanalisa(onde, a=(), reler=False):
    n = banco.x(f"UPDATE docs SET estado='fila', erro='', tentativas=0, proxima=0{', ia_pendente=0' if reler else ', ia_pendente=(length(leitura)>0)'} WHERE lixo IS NULL AND ({onde})", a).rowcount
    fila.acorda.set()
    return n


PARTE = "COALESCE(d.data_doc, date(d.criado,'unixepoch','localtime')) DESC, d.id DESC"


def estante():
    """Os primeiros livros de cada prateleira, na mesma ordem da lista da categoria."""
    r = {}
    for d in banco.q(f"SELECT * FROM (SELECT d.id, d.nome, d.titulo, d.ext, d.paginas, d.tamanho, d.categoria, ROW_NUMBER() OVER (PARTITION BY d.categoria ORDER BY {PARTE}) k FROM docs d WHERE d.lixo IS NULL AND d.categoria IS NOT NULL) WHERE k<=110 ORDER BY categoria, k"):
        r.setdefault(d["categoria"], []).append(d)
    return {"livros": r}


def aprova(j):
    if not banco.x("UPDATE categorias SET proposta=0 WHERE id=? AND proposta=1", (int(j["id"]),)).rowcount:
        raise Erro(404, "esta proposta não existe mais")
    return {"ok": True}


def recusa(j):
    """A proposta some, a K-ia não sugere de novo, e os documentos vão para onde você mandar (ou voltam para Outros)."""
    c = banco.um("SELECT * FROM categorias WHERE id=? AND proposta=1", (int(j["id"]),))
    if not c:
        raise Erro(404, "esta proposta não existe mais")
    para = banco.um("SELECT id FROM categorias WHERE id=? AND id<>?", (int(j["para"]), c["id"])) if j.get("para") else banco.um("SELECT id FROM categorias WHERE slug='outros'")
    if not para:
        raise Erro(400, "categoria não encontrada")
    with banco.transacao():
        n = banco.x("UPDATE docs SET categoria=? WHERE categoria=?", (para["id"], c["id"])).rowcount
        banco.x("DELETE FROM categorias WHERE id=?", (c["id"],))
        banco.grava("recusadas", [*(banco.le("recusadas") or []), c["nome"]][-200:])
    exames.vincula()
    return {"n": n}


def estado():
    cont = {r["categoria"]: r["n"] for r in banco.q("SELECT categoria, COUNT(*) n FROM docs WHERE lixo IS NULL GROUP BY categoria")}
    indet = banco.um("SELECT id FROM categorias WHERE slug='indeterminado'")["id"]
    n = lambda w: banco.um(f"SELECT COUNT(*) n FROM docs d WHERE {w}")["n"]
    bk = backup.config()
    ult = next((e for e in bk["historico"] if e["tipo"] == "backup"), None)
    return {"versao": banco.VERSAO, "categorias": [{**c, "total": cont.get(c["id"], 0)} for c in classifica.categorias()], "total": sum(v for k, v in cont.items() if k != indet),
            **{k: n("d.lixo IS NULL AND " + w) for k, w in FILTROS.items()}, "lixeira": n("d.lixo IS NOT NULL AND d.apagar IS NULL"), "andamento": fila.andamento(), "pasta": "" if banco.mudando else banco.arquivos_ok(), "mudando": dict(banco.mudando), "mudou": dict(pastas.ultimo),
            "kia": bool(kia.config()["url"] and kia.config()["token"]), "modo": kia.config()["modo"], "pessoas": [r["pessoa"] for r in banco.q("SELECT pessoa, COUNT(*) n FROM docs WHERE pessoa<>'' AND lixo IS NULL GROUP BY pessoa ORDER BY n DESC LIMIT 60")],
            "backup": {"ligado": bk["ligado"], "fazendo": backup.agora["fazendo"], "ultimo": ult, "falta": backup.pronto()}}


def ver_backup():
    c = backup.config()
    return {**{k: c[k] for k in ("ligado", "hora", "senha_guardada", "client_id", "conectado", "historico", "teste")}, "google": backup.agora["google"], "fazendo": backup.agora["fazendo"], "falta": backup.pronto(), "pasta_drive": backup.PASTA}


def ver_ajustes():
    try:
        d = shutil.disk_usage(banco.ARQUIVOS)
        livre, total = d.free, d.total
    except OSError:
        livre = total = 0
    return {**banco.ajustes(), "livre": livre, "disco": total, "usado": banco.um("SELECT COALESCE(SUM(tamanho),0) n FROM docs")["n"], "onde": pastas.estado(), "fusos": sorted(z for z in banco.zoneinfo.available_timezones() if z.startswith(("America/", "Europe/", "Atlantic/")) or z == "UTC")}


def ver_exames():
    ps = banco.q(f"SELECT {CARTAO} FROM docs d JOIN categorias c ON c.id=d.categoria WHERE c.papel='pedido' AND d.lixo IS NULL AND d.estado='pronto' ORDER BY COALESCE(d.data_doc,'') DESC, d.id DESC LIMIT 200")
    for p in ps:
        p["situacao"] = exames.situacao(p["id"]); p["sugestoes"] = [v for v in ligacoes(p["id"]) if v["estado"] == "sugerido"]
    soltos = banco.q(f"SELECT {CARTAO} FROM docs d JOIN categorias c ON c.id=d.categoria WHERE c.papel='resultado' AND d.lixo IS NULL AND d.estado='pronto' AND NOT EXISTS (SELECT 1 FROM vinculos v WHERE v.resultado=d.id AND v.estado IN ('auto','manual')) ORDER BY COALESCE(d.data_doc,'') DESC LIMIT 200")
    return {"pedidos": ps, "soltos": soltos}


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Biblioteca", ""
    timeout = 120

    def log_message(self, f, *a):
        if os.environ.get("LOG"):
            print(f % a, flush=True)

    def ip(self):
        c = self.client_address[0]
        return (self.headers.get("CF-Connecting-IP") or c) if banco.ajustes()["proxy"] else c

    def cab(self, c, tipo, tam, extra=None):
        self.send_response(c)
        base = {"Content-Type": tipo, "Content-Length": str(tam), "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "SAMEORIGIN",
                "Cache-Control": "no-store", **(extra or {})}
        if self.close_connection:
            base["Connection"] = "close"
        for k, v in base.items():
            self.send_header(k, v)
        self.end_headers()

    def json(self, c, j, extra=None):
        b = TXT(j).encode()
        self.cab(c, "application/json; charset=utf-8", len(b), extra)
        if self.command != "HEAD":
            self.wfile.write(b)

    def sessao(self):
        try:
            s = http.cookies.SimpleCookie(self.headers.get("Cookie") or "").get("biblioteca")
        except http.cookies.CookieError:
            return None
        if not s:
            return None
        h = hashlib.sha256(s.value.encode()).hexdigest()
        r = banco.um("SELECT * FROM sessoes WHERE id=? AND visto>?", (h, time.time() - 30 * 86400))
        if r and time.time() - r["visto"] > 3600:
            banco.x("UPDATE sessoes SET visto=? WHERE id=?", (time.time(), h))
        return r and h

    def abre_sessao(self):
        t = secrets.token_urlsafe(32)
        banco.x("INSERT INTO sessoes VALUES (?,?,?)", (hashlib.sha256(t.encode()).hexdigest(), time.time(), time.time()))
        banco.x("DELETE FROM sessoes WHERE visto<?", (time.time() - 30 * 86400,))
        seguro = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return {"Set-Cookie": f"biblioteca={t}; Path=/; HttpOnly; SameSite=Strict; Max-Age={30 * 86400}{seguro}"}

    def corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            self.close_connection = True
            raise Erro(413, "pedido grande demais")
        try:
            j = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            raise Erro(400, "pedido inválido")
        if not isinstance(j, dict):
            raise Erro(400, "pedido inválido")
        return j

    def do_GET(self): self.vai("GET")
    def do_HEAD(self): self.vai("GET")
    def do_POST(self): self.vai("POST")
    def do_PUT(self): self.vai("PUT")
    def do_DELETE(self): self.vai("DELETE")

    def vai(self, m):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            self.rota(m, urllib.parse.unquote(u.path), q)
        except Erro as e:
            if m == "PUT":
                self.close_connection = True
            self.json(e.c, {"erro": str(e)})
        except azkaban.Trancado as e:
            self.json(423, {"erro": str(e)})
        except (LookupError,) as e:
            if isinstance(e, KeyError):
                self.json(400, {"erro": str(e) or "pedido inválido"})
            else:
                self.json(404, {"erro": str(e)})
        except (fila.SemPasta, kia.Fora, backup.Falha) as e:
            if m == "PUT":
                self.close_connection = True
            self.json(503, {"erro": str(e)})
        except (ValueError, KeyError, TypeError) as e:
            self.json(400, {"erro": str(e) or "pedido inválido"})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            traceback.print_exc(); self.close_connection = True
            self.json(500, {"erro": f"erro interno ({type(e).__name__}); veja docker logs biblioteca"})

    def rota(self, m, c, q):
        if not c.startswith("/api/"):
            return self.estatico(c)
        if c == "/api/saude":
            return self.json(200, {"ok": True})
        if c == "/api/v1" or c.startswith("/api/v1/"):                    # outros sistemas: só token, nunca a sessão do navegador
            return self.externo(m, c[len("/api/v1"):], q)
        if m != "GET" and self.headers.get("X-Biblioteca") != "1":       # outro site não consegue mandar este cabeçalho
            self.close_connection = True
            raise Erro(403, "pedido sem o cabeçalho X-Biblioteca")
        senha = banco.le("senha")
        if m == "POST" and c == "/api/primeiro":
            j = self.corpo(); freia(self.ip())
            if senha:
                raise Erro(403, "a senha já foi criada")
            if not hmac.compare_digest(str(j.get("codigo") or "").strip().upper().encode(), codigo_inicial.encode()):
                freia(self.ip(), True); raise Erro(403, "código errado: veja em docker logs biblioteca")
            if len(str(j.get("senha") or "")) < 10:
                raise Erro(400, "use uma senha de 10 caracteres ou mais")
            banco.grava("senha", cifra(j["senha"]))
            return self.json(200, {"ok": True}, self.abre_sessao())
        if m == "POST" and c == "/api/entrar":
            j = self.corpo(); freia(self.ip())
            if not senha or not hmac.compare_digest(cifra(str(j.get("senha") or ""), bytes.fromhex(senha.split("$")[0])), senha):
                freia(self.ip(), True); raise Erro(403, "senha errada")
            freia(self.ip(), False)
            return self.json(200, {"ok": True}, self.abre_sessao())
        s = self.sessao()
        if not s:
            self.close_connection = True
            return self.json(401, {"erro": "entre com a senha", "primeiro": not senha})
        if m == "PUT" and c == "/api/enviar":
            return self.envia(q)
        r = re.fullmatch(r"/api/azkaban(?:/(\d+))?(?:/(\w+))?", c)
        if r:
            return self.azkaban(m, s, int(r[1]) if r[1] else None, r[2], q, senha)
        r = re.fullmatch(r"/api/docs/(\d+)(?:/(\w+))?", c)
        if r:
            return self.documento(m, int(r[1]), r[2], q)
        j = self.corpo() if m == "POST" else {}
        if m == "GET":
            f = {"/api/estado": lambda: {**estado(), "azkaban": azkaban.resumo(s)}, "/api/estante": estante, "/api/docs": lambda: lista(q), "/api/exames": ver_exames, "/api/backup": ver_backup}.get(c)
            if f:
                return self.json(200, f())
            if c == "/api/kia":
                k = kia.config()
                return self.json(200, {"url": k["url"], "tem_token": bool(k["token"]), "modo": k["modo"]})
            if c == "/api/sistemas":
                return self.json(200, {"sistemas": externo.apps()})
            if c == "/api/pastas":
                return self.json(200, pastas.lista(q.get("em", "")))
            if c == "/api/ajustes":
                return self.json(200, ver_ajustes())
            if c == "/api/backup/kit":
                b = backup.kit().encode()
                self.cab(200, "text/plain; charset=utf-8", len(b), {"Content-Disposition": 'attachment; filename="kit-recuperacao-biblioteca.txt"'})
                return self.wfile.write(b)
        if m == "POST":
            if c == "/api/sair":
                banco.x("DELETE FROM sessoes WHERE id=?", (s,)); azkaban.fecha(s)
                return self.json(200, {"ok": True}, {"Set-Cookie": "biblioteca=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"})
            if c == "/api/senha":
                freia(self.ip())
                if not hmac.compare_digest(cifra(str(j.get("atual") or ""), bytes.fromhex(senha.split("$")[0])), senha):
                    freia(self.ip(), True); raise Erro(403, "a senha atual está errada")
                if len(str(j.get("nova") or "")) < 10:
                    raise Erro(400, "use uma senha de 10 caracteres ou mais")
                banco.grava("senha", cifra(j["nova"])); banco.x("DELETE FROM sessoes WHERE id<>?", (s,))
                return self.json(200, {"ok": True})
            if c == "/api/pastas":
                return self.json(200, pastas.cria(j.get("em"), j.get("nome")))
            if c == "/api/mudar":
                pastas.muda(j.get("pasta"), bool(j.get("apaga")), bool(j.get("padrao")))
                return self.json(200, pastas.estado())
            if c == "/api/ajustes":
                banco.salva_ajustes(j)
                return self.json(200, ver_ajustes())
            if c == "/api/categorias":
                return self.json(200, {"id": categoria_salva(j)})
            if c == "/api/reanalisar":
                livres = "estado='pronto' AND travado NOT LIKE '%\"categoria\"%' AND categoria NOT IN (SELECT id FROM categorias WHERE slug IN ('midia','indeterminado'))"
                if j.get("filtro"):
                    n = reanalisa(FILTROS[j["filtro"]].replace("d.", ""), reler=j["filtro"] == "erro")
                elif j.get("todos"):
                    n = reanalisa(livres)
                else:
                    n = reanalisa(f"categoria=? AND {livres}", (int(j["categoria"]),))
                return self.json(200, {"n": n})
            if c in ("/api/excluir", "/api/excluir-indeterminados"):
                de_vez = c != "/api/excluir" or bool(j.get("de_vez") or j.get("lixeira") or j.get("indeterminados"))
                if de_vez and banco.arquivos_ok():
                    raise fila.SemPasta(banco.arquivos_ok())
                if c != "/api/excluir" or j.get("indeterminados"):
                    return self.json(200, fila.exclui("lixo IS NULL AND estado='pronto' AND categoria=(SELECT id FROM categorias WHERE slug='indeterminado')", (), True))
                if j.get("lixeira"):
                    return self.json(200, fila.exclui("lixo IS NOT NULL", (), True))
                if j.get("lista") is not None and de_vez:
                    raise Erro(400, "uma lista inteira só vai para a lixeira, não se apaga de vez")
                return self.json(200, fila.exclui("id IN (SELECT value FROM json_each(?))" + ("" if de_vez else " AND lixo IS NULL"), (TXT(_escolhidos(j)),), de_vez))
            if c == "/api/desfazer-exclusao":
                return self.json(200, fila.desfaz_exclusao(int(j["lote"])))
            if c == "/api/sistemas":
                return self.json(200, externo.novo_token(int(j["id"])) if j.get("novo_token") else externo.salva(j))
            if c == "/api/categorias/aprovar":
                return self.json(200, aprova(j))
            if c == "/api/categorias/recusar":
                return self.json(200, recusa(j))
            if c == "/api/mover":
                return self.json(200, move(j))
            if c == "/api/desfazer":
                return self.json(200, desfaz())
            if c == "/api/vinculos":
                return self.vinculo(j)
            if c == "/api/kia/tentar":
                fila.kia_fora.update(ate=0, motivo=""); n = banco.x("UPDATE docs SET proxima=0, tentativas=0 WHERE ia_pendente=1").rowcount; fila.acorda.set()
                return self.json(200, {"n": n})
            if c == "/api/kia":
                k = kia.config()
                url = str(j.get("url") or "").strip().rstrip("/")
                if url and not re.match(r"https?://[^/\s]+$", url):
                    raise Erro(400, "o endereço da K-ia é como http://10.14.10.240:9080, sem nada depois da porta")
                if url and url != k["url"] and not j.get("token"):
                    raise Erro(400, "mudou o endereço: cole o token de novo")
                k = {"url": url, "token": str(j.get("token") or "").strip() or k["token"], "modo": j.get("modo") if j.get("modo") in ("local", "misto", "desligada") else "misto"}
                banco.grava("kia", k)
                fila.kia_fora.update(ate=0, motivo=""); banco.x("UPDATE docs SET proxima=0 WHERE ia_pendente=1"); fila.acorda.set()
                return self.json(200, kia.estado(k) if k["url"] and k["modo"] != "desligada" else {"ok": True})
            if c.startswith("/api/backup/"):
                return self.backup(c.rsplit("/", 1)[1], j)
        r = re.fullmatch(r"/api/sistemas/(\d+)", c)
        if r and m == "DELETE":
            externo.apaga(int(r[1])); return self.json(200, {"ok": True})
        r = re.fullmatch(r"/api/categorias/(\d+)", c)
        if r and m == "DELETE":
            categoria_apaga(int(r[1])); return self.json(200, {"ok": True})
        raise Erro(404, "não encontrado")

    def externo(self, m, c, q):
        try:
            if m != "GET":
                self.close_connection = True
                raise externo.Nao(405, "esta API é só de leitura")
            a = externo.quem(self.headers.get("Authorization"))
            if not a:
                raise externo.Nao(401, "token ausente ou inválido: mande Authorization: Bearer bib_...")
            r = externo.responde(a, c.rstrip("/"), q)
        except externo.Nao as e:
            return self.json(e.c, {"erro": str(e)})
        return self.arquivo(r[1], False) if isinstance(r, tuple) else self.json(200, r)

    def backup(self, a, j):
        if a == "config":
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(j.get("hora"))):
                raise Erro(400, "hora inválida")
            if j.get("ligado") and backup.pronto():
                raise Erro(400, backup.pronto())
            backup.muda(ligado=bool(j.get("ligado")), hora=j["hora"])
        elif a == "guardei":
            backup.senha(); backup.muda(senha_guardada=True)
        elif a == "google":
            k = backup.config()
            cid, seg = str(j.get("client_id") or "").strip(), str(j.get("client_secret") or "").strip()
            if re.search(r"\s", cid + seg) or not cid:
                raise Erro(400, "cole o ID e a chave do cliente")
            backup.google_inicia(cid, seg or (k["client_secret"] if cid == k["client_id"] else ""))
        elif a in ("agora", "testar"):
            if backup.agora["fazendo"]:
                raise Erro(409, "já tem um em andamento")
            if backup.pronto():
                raise Erro(400, backup.pronto())
            backup.agora["fazendo"] = "começando"
            backup.em_segundo_plano(backup.faz if a == "agora" else backup.testa)
        else:
            raise Erro(404, "não encontrado")
        self.json(200, ver_backup())

    def vinculo(self, j):
        a, b = doc(int(j["a"])), doc(int(j["b"]))
        papel = lambda d: (banco.um("SELECT papel FROM categorias WHERE id=?", (d["categoria"],)) or {}).get("papel")
        if papel(a) == "resultado":
            a, b = b, a
        if (papel(a), papel(b)) != ("pedido", "resultado"):
            raise Erro(400, "o vínculo é entre um pedido e um resultado de exames")
        comuns = [e for e in json.loads(a["exames"]) if e in json.loads(b["exames"])]
        banco.x("INSERT OR REPLACE INTO vinculos VALUES (?,?,?,?,?,?)", (a["id"], b["id"], "recusado" if j.get("desfaz") else "manual", TXT(comuns), "ligado por você", time.time()))
        exames.vincula()
        self.json(200, {"ok": True})

    def documento(self, m, i, a, q):
        if m == "GET" and not a:
            return self.json(200, detalhe(i))
        if m == "GET" and a == "vizinhos":
            return self.json(200, vizinhos(i, q))
        if m == "GET" and a == "arquivo":
            return self.arquivo(doc(i), q.get("ver") == "1")
        if m == "GET" and a == "puro":
            d = doc(i); f = banco.ARQUIVOS / d["caminho"]
            if escritorio.previa_de(d["ext"]) != "texto":
                raise Erro(404, "este formato não é texto puro")
            if not f.is_file():
                raise Erro(404, banco.arquivos_ok() or "o arquivo não está mais na pasta dos documentos")
            if leitura.tipo(f, d["nome"])[0] != "documento":
                raise Erro(415, "este arquivo não é de texto")
            return self.json(200, escritorio.texto_puro(f))
        if m == "GET" and a in ("pagina", "folhas", "planilha"):
            d = doc(i)
            f, n, qual = banco.ARQUIVOS / d["caminho"], int(q.get("n") or 1), "pdf" if d["ext"] == "pdf" else escritorio.previa_de(d["ext"])
            if (qual not in ("pdf", "paginas") if a != "planilha" else qual != "planilha") or not 1 <= n <= 100000:
                raise Erro(404, "página não encontrada")
            if not f.is_file():
                raise Erro(404, banco.arquivos_ok() or "o arquivo não está mais na pasta dos documentos")
            if leitura.tipo(f, d["nome"])[0] != "documento":
                raise Erro(415, "este arquivo não é o que o nome diz")
            if a == "planilha":
                return self.json(200, escritorio.planilha(f, d["ext"], d["sha"]))
            if qual == "paginas":
                f = escritorio.pdf(f, d["ext"], d["sha"])
            if a == "folhas":
                return self.json(200, {"paginas": leitura.paginas_pdf(f)})
            b = leitura.pagina_pdf(f, d["sha"], n)
            self.cab(200, "image/jpeg", len(b), {"Cache-Control": "private, max-age=86400"})
            return self.wfile.write(b)
        if m == "DELETE" and not a:
            d = doc(i)
            if d["lixo"] or q.get("de_vez") == "1":
                if banco.arquivos_ok():
                    raise fila.SemPasta(banco.arquivos_ok())
                fila.apaga(d)
            else:
                banco.x("UPDATE docs SET lixo=? WHERE id=?", (time.time(), i))
            exames.vincula()
            return self.json(200, {"ok": True})
        if m == "POST":
            j = self.corpo()
            if not a:
                return self.json(200, edita(i, j))
            doc(i)
            if a == "reanalisar":
                n = reanalisa("id=?", (i,), reler=True)
                banco.x("UPDATE docs SET proxima=1 WHERE id=? AND estado='fila'", (i,))          # pediu só este: passa na frente
                return self.json(200, {"n": n})
            if a == "restaurar":
                banco.x("UPDATE docs SET lixo=NULL, apagar=NULL, lote=NULL WHERE id=?", (i,)); exames.vincula()
                return self.json(200, {"ok": True})
        raise Erro(404, "não encontrado")

    def azkaban(self, m, s, i, a, q, senha):
        entrada = lambda x: hmac.compare_digest(cifra(x, bytes.fromhex(senha.split("$")[0])), senha)
        if m == "GET":
            if i is None:
                return self.json(200, azkaban.lista(s))
            if a is None:
                return self.json(200, azkaban.um(s, i))
            if a == "arquivo":
                return self.azk_arquivo(s, i, q.get("ver") == "1")
            n = int(q.get("n") or 1)
            if a in ("puro", "planilha", "folhas", "pagina", "imagem") and 1 <= n <= 100000:
                r = azkaban.ver(s, i, a, n)
                if isinstance(r, bytes):
                    self.cab(200, "image/jpeg", len(r)); return self.wfile.write(r)
                return self.json(200, {"paginas": r} if a == "folhas" else r)
        if m == "POST":
            j, ip = self.corpo(), "azkaban " + self.ip()
            if a in ("abrir", "senha"):
                freia(ip)
                certo = azkaban.abre(s, str(j.get("senha") or "")) if a == "abrir" else azkaban.troca(str(j.get("atual") or ""), str(j.get("nova") or ""), entrada)
                freia(ip, not certo)
                if not certo:
                    raise Erro(403, "senha de Azkaban errada")
                return self.json(200, {"ok": True})
            if a == "criar":
                azkaban.cria(str(j.get("senha") or ""), entrada); azkaban.abre(s, j["senha"])
                return self.json(200, {"ok": True})
            if a == "trancar":
                azkaban.fecha(s); return self.json(200, {"ok": True})
            if a == "segue":
                azkaban.segue(s); return self.json(200, {"ok": True})
            if a == "guardar":
                return self.json(200, azkaban.tranca(_escolhidos(j)))
            if i and a in ("retirar", "apagar", "desfazer"):
                return self.json(200, {"retirar": azkaban.retira, "apagar": azkaban.exclui, "desfazer": azkaban.desfaz}[a](s, i))
        raise Erro(404, "não encontrado")

    def azk_arquivo(self, s, i, ver):
        d, l = azkaban.leitor(s, i)
        with l:
            tipo = {**leitura.AUDIO, **leitura.VIDEO}.get(d["ext"]) if ver else "application/octet-stream"
            if not tipo:
                raise Erro(415, "este formato não abre na tela; baixe o arquivo")
            faixa = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "") if ver else None
            de, ate, cab = 0, l.tam, {"Accept-Ranges": "bytes" if ver else "none"}
            if faixa and (faixa[1] or faixa[2]):
                de = int(faixa[1]) if faixa[1] else max(0, l.tam - int(faixa[2]))
                ate = min(int(faixa[2]) + 1, l.tam) if faixa[1] and faixa[2] else l.tam
                if de >= ate:
                    return self.cab(416, tipo, 0, {"Content-Range": f"bytes */{l.tam}"})
                cab["Content-Range"] = f"bytes {de}-{ate - 1}/{l.tam}"
            primeiro = l.pedacos(de, ate); b = next(primeiro, b"")      # se estiver danificado, avisa antes de começar
            self.cab(206 if "Content-Range" in cab else 200, tipo, ate - de, {**cab, "Content-Disposition": f"{'inline' if ver else 'attachment'}; filename*=UTF-8''{urllib.parse.quote(d['nome'])}", "Content-Security-Policy": "default-src 'none'"})
            if self.command == "HEAD":
                return
            try:
                self.wfile.write(b)
                for b in primeiro:
                    self.wfile.write(b)
            except ValueError:                                     # danificado no meio: corta, para o navegador não achar que veio inteiro
                self.close_connection = True

    def arquivo(self, d, ver):
        f = banco.ARQUIVOS / d["caminho"]
        if not f.is_file():
            raise Erro(404, banco.arquivos_ok() or "o arquivo não está mais na pasta dos documentos")
        tocar = {**leitura.AUDIO, **leitura.VIDEO}.get(d["ext"]) if ver else None
        if tocar and leitura.tipo(f, d["nome"])[0] != "midia":
            raise Erro(415, "este arquivo não é mesmo um áudio ou vídeo")
        if ver and not tocar and d["ext"] not in NA_TELA:
            if d["ext"] not in leitura.IMAGENS:
                raise Erro(415, "este formato não abre na tela; baixe o arquivo")
            try:
                b = leitura.previa(f)
            except Exception:
                raise Erro(415, "não consegui abrir esta imagem; baixe o arquivo")
            self.cab(200, "image/jpeg", len(b)); return self.wfile.write(b)
        nome = urllib.parse.quote(d["nome"])
        tipo = tocar or NA_TELA[d["ext"]] if ver else "application/octet-stream"
        tam = f.stat().st_size
        faixa = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "") if tocar else None
        if faixa and (faixa[1] or faixa[2]):                       # o tocador pede pedaços, para poder avançar o vídeo
            de = int(faixa[1]) if faixa[1] else max(0, tam - int(faixa[2]))
            ate = min(int(faixa[2]), tam - 1) if faixa[1] and faixa[2] else tam - 1
            if de > ate:
                return self.cab(416, tipo, 0, {"Content-Range": f"bytes */{tam}"})
            with open(f, "rb") as a:
                a.seek(de); falta = ate - de + 1
                self.cab(206, tipo, falta, {"Content-Range": f"bytes {de}-{ate}/{tam}", "Accept-Ranges": "bytes"})
                while falta and self.command != "HEAD":
                    b = a.read(min(1 << 20, falta))
                    if not b:
                        self.close_connection = True; break
                    self.wfile.write(b); falta -= len(b)
            return
        with open(f, "rb") as a:
            self.cab(200, tipo, tam, {"Content-Disposition": f"{'inline' if ver else 'attachment'}; filename*=UTF-8''{nome}", **({} if ver else {"Content-Type": mimetypes.guess_type(d["nome"])[0] or tipo}),
                                      "Accept-Ranges": "bytes" if tocar else "none", "Content-Security-Policy": "frame-ancestors 'self'" if tipo == "application/pdf" else "default-src 'none'; frame-ancestors 'self'"})
            if self.command != "HEAD":
                shutil.copyfileobj(a, self.wfile, 1 << 20)

    def envia(self, q):
        """O arquivo vem cru no corpo e vai direto para o disco: tamanho não pesa na memória."""
        try:
            n = int(self.headers.get("Content-Length") or -1)
        except ValueError:
            n = -1
        if n < 0:
            raise Erro(411, "envio sem tamanho")
        if n == 0:
            raise Erro(400, "arquivo vazio")
        mb = banco.ajustes()["max_mb"]
        if n > mb << 20:
            raise Erro(413, f"arquivo maior que {mb} MB (o limite se muda em Configurações)")
        if q.get("azkaban") == "1":                                # tranca enquanto chega: em claro, não toca no disco
            def chega(falta=n):
                while falta:
                    b = self.rfile.read(min(1 << 20, falta))
                    if not b:
                        self.close_connection = True
                        raise Erro(400, "o envio foi interrompido")
                    falta -= len(b); yield b
            return self.json(200, azkaban.recebe(q.get("nome"), chega(), q.get("origem")))
        tmp, h, falta = fila.temporario(), hashlib.sha256(), n
        try:
            with open(tmp, "wb") as f:
                while falta:
                    b = self.rfile.read(min(1 << 20, falta))
                    if not b:
                        self.close_connection = True
                        raise Erro(400, "o envio foi interrompido")
                    h.update(b); f.write(b); falta -= len(b)
                f.flush(); os.fsync(f.fileno())
            feito = fila.guarda(tmp, h.hexdigest(), n, q.get("nome"), q.get("cat"), q.get("sigiloso") == "1", float(q["mod"]) / 1000 if re.fullmatch(r"\d{1,15}", q.get("mod", "")) else None, q.get("origem"))
        finally:
            pathlib.Path(tmp).unlink(missing_ok=True)
        self.json(200, feito)

    def estatico(self, c):
        n = "index.html" if c == "/" else c.removeprefix("/static/")
        f = AQUI / n
        if "/" in n or "\\" in n or n.startswith(".") or not f.is_file():
            raise Erro(404, "não encontrado")
        b = f.read_bytes()
        self.cab(200, (mimetypes.guess_type(f.name)[0] or "text/plain") + "; charset=utf-8", len(b), {"Cache-Control": "no-cache"})
        if self.command != "HEAD":
            self.wfile.write(b)


if __name__ == "__main__":
    os.umask(0o077)
    banco.inicia()
    f = leitura.faltando()
    if f:
        print("Aviso: faltam programas:", ", ".join(f), flush=True)
    if not banco.le("senha"):
        print(f"\n  PRIMEIRO ACESSO: abra a Biblioteca e use o código  {codigo_inicial}\n", flush=True)
    fila.inicia()
    threading.Thread(target=azkaban.ronda, daemon=True).start()
    threading.Thread(target=backup.agenda, daemon=True).start()
    print(f"Biblioteca {banco.VERSAO} na porta {PORTA}", flush=True)
    Servidor(("0.0.0.0", PORTA), H).serve_forever()
