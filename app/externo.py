"""API para outros sistemas pesquisarem na Biblioteca (/api/v1). Só leitura.
Cada sistema tem o seu token e só enxerga as categorias que você liberou. O que tem sinal de dado pessoal ou é sigiloso fica de fora, a não ser que o token permita."""
import hashlib, json, re, secrets, threading, time
import banco, classifica, kia, leitura
from exames import sem_acento

POR_MINUTO = 120
VAZIAS = set("a o as os um uma uns umas de da do das dos em no na nos nas por para pelo pela com sem que qual quais quando onde como quem e ou se ser sao foi era the of and is are to in what how which "
             "me meu minha mostre diga explique sobre quero saber existe tem ha isso este esta esse essa".split())
_uso, _trava = {}, threading.Lock()
TXT = lambda v: json.dumps(v, ensure_ascii=False)
# nunca aparece: lixeira, fila, indeterminados. Restrito: marcado por você, categoria sigilosa ou sinal de dado pessoal no texto
RESTRITO = "(d.sigiloso=1 OR c.sigiloso=1 OR ((COALESCE(d.pessoal,1)=1 OR d.pessoa<>'') AND d.liberado=0))"


class Nao(Exception):
    def __init__(self, c, m):
        super().__init__(m); self.c = c


# ------------------------------------------------ os sistemas cadastrados
def _hash(t):
    return hashlib.sha256(t.encode()).hexdigest()


def apps():
    l = banco.q("SELECT id, nome, categorias, restritos, baixar, ativo, criado, visto, usos FROM apps ORDER BY nome")
    for a in l:
        a["categorias"] = json.loads(a["categorias"])
        a["visiveis"] = conta(a); a["de_fora"] = conta({**a, "restritos": 1}) - a["visiveis"]
    return l


def salva(j):
    nome = str(j.get("nome") or "").strip()[:60]
    if not nome:
        raise ValueError("dê um nome ao sistema")
    existem = {c["id"] for c in classifica.da_ia()} | {c["id"] for c in classifica.categorias() if c["slug"] == "midia"}
    cats = sorted({int(c) for c in j.get("categorias") or []} & existem)
    if not cats:
        raise ValueError("escolha pelo menos uma categoria")
    v = (nome, TXT(cats), int(bool(j.get("restritos"))), int(bool(j.get("baixar"))), int(j.get("ativo", True) is not False))
    if j.get("id"):
        if not banco.x("UPDATE apps SET nome=?, categorias=?, restritos=?, baixar=?, ativo=?, mudou=? WHERE id=?", (*v, time.time(), int(j["id"]))).rowcount:
            raise ValueError("este sistema não existe mais")
        return {"id": int(j["id"])}
    t = "bib_" + secrets.token_urlsafe(30)
    i = banco.x("INSERT INTO apps (nome, categorias, restritos, baixar, ativo, token, criado, mudou) VALUES (?,?,?,?,?,?,?,?)", (*v, _hash(t), time.time(), time.time())).lastrowid
    return {"id": i, "token": t}                                  # aparece uma vez só; aqui fica apenas o hash


def novo_token(i):
    t = "bib_" + secrets.token_urlsafe(30)
    if not banco.x("UPDATE apps SET token=? WHERE id=?", (_hash(t), i)).rowcount:
        raise ValueError("este sistema não existe mais")
    return {"id": i, "token": t}


def apaga(i):
    banco.x("DELETE FROM apps WHERE id=?", (i,))


def quem(cab):
    """O sistema dono do token, ou None."""
    m = re.fullmatch(r"Bearer\s+(bib_[\w\-]{20,80})", (cab or "").strip())
    a = m and banco.um("SELECT * FROM apps WHERE token=? AND ativo=1", (_hash(m[1]),))
    if not a:
        return None
    a["categorias"] = json.loads(a["categorias"])
    return a


def _freia(a):
    with _trava:
        l = [t for t in _uso.get(a["id"], []) if time.time() - t < 60]
        if len(l) >= POR_MINUTO:
            raise Nao(429, f"limite de {POR_MINUTO} pedidos por minuto")
        _uso[a["id"]] = l + [time.time()]
    banco.x("UPDATE apps SET usos=usos+1, visto=? WHERE id=?", (time.time(), a["id"]))


# ------------------------------------------------ o que ele pode ver
def _pode(a):
    c = ",".join(str(int(x)) for x in a["categorias"]) or "0"
    return f"d.lixo IS NULL AND d.estado='pronto' AND c.slug<>'indeterminado' AND d.categoria IN ({c})" + ("" if a["restritos"] else f" AND NOT {RESTRITO}")


_DE = "docs d JOIN categorias c ON c.id=d.categoria"
_CAMPOS = f"d.id, d.nome, d.titulo, d.resumo, d.data_doc, d.criado, d.mudou, d.tamanho, d.ext, d.paginas, d.etiquetas, d.campos, d.pessoa, d.exames, d.sha, c.slug, c.nome cnome, {RESTRITO} restrito"


def conta(a):
    return banco.um(f"SELECT COUNT(*) n FROM {_DE} WHERE {_pode(a)}")["n"]


def _mostra(d, a, tudo=False):
    o = {"id": d["id"], "titulo": d["titulo"] or d["nome"], "arquivo": d["nome"], "categoria": d["slug"], "categoria_nome": d["cnome"], "data": d["data_doc"], "resumo": d["resumo"],
         "etiquetas": json.loads(d["etiquetas"]), "tamanho": d["tamanho"], "sha256": d["sha"], "paginas": d["paginas"], "sigiloso": bool(d["restrito"]), "endereco": f"/#/doc/{d['id']}"}
    if tudo:
        o |= {"campos": json.loads(d["campos"]), "exames": json.loads(d["exames"]), "pessoa": d["pessoa"] if a["restritos"] else "", "enviado": int(d["criado"])}
    return o


def _um(a, i):
    d = banco.um(f"SELECT {_CAMPOS}, d.caminho FROM {_DE} WHERE d.id=? AND {_pode(a)}", (i,))
    if not d:
        raise Nao(404, "documento não encontrado ou não liberado para este token")      # não conta qual dos dois
    return d


def _texto(i):
    return (banco.um("SELECT texto FROM busca WHERE rowid=?", (i,)) or {}).get("texto") or ""


def _trechos(texto, termos, n, tam=700):
    """Os pedaços do documento que mais falam do que foi perguntado, inteiros o bastante para servir de resposta."""
    if not texto:
        return []
    plano, passo, notas = sem_acento(texto), tam // 2, []
    if len(plano) != len(texto):                                   # algum acento mudou de tamanho: procura no texto como está
        plano = texto.lower()
    for k in range(0, max(1, min(len(plano), 1_500_000) - passo), passo):
        p = plano[k:k + tam]
        achou = [p.count(t) for t in termos]
        if any(achou):
            notas.append((sum(1 for c in achou if c) * 10 + sum(min(c, 3) for c in achou), -k))
    usados = []
    for _, k in sorted(notas, reverse=True):
        if len(usados) >= n:
            break
        if all(abs(-k - u) >= tam for u in usados):
            usados.append(-k)
    out = []
    for k in sorted(usados):
        i = max(texto.rfind(" ", max(0, k - 40), k + 1), 0) if k else 0
        f = texto.find(" ", k + tam)
        out.append({"inicio": i, "texto": re.sub(r"[ \t]+", " ", texto[i:f if 0 <= f < k + tam + 60 else k + tam]).strip()})
    return out


def _numero(q, k, padrao, ate):
    try:
        return max(0, min(ate, int(q.get(k) or padrao)))
    except ValueError:
        raise Nao(400, f"{k} precisa ser um número")


def busca(a, q):
    pergunta = str(q.get("q") or "").strip()[:500]
    limite, pag, n = max(1, _numero(q, "limite", 10, 50)), _numero(q, "pagina", 0, 10000), _numero(q, "trechos", 2, 5)
    onde, args = [_pode(a)], []
    if q.get("categoria"):
        onde.append("c.slug=?"); args.append(q["categoria"])
    for k, op in (("de", ">="), ("ate", "<=")):
        if q.get(k):
            if not re.fullmatch(r"\d{4}-\d\d-\d\d", q[k]):
                raise Nao(400, f"{k} precisa ser AAAA-MM-DD")
            onde.append(f"COALESCE(d.data_doc, date(d.criado,'unixepoch','localtime')) {op} ?"); args.append(q[k])
    palavras = list(dict.fromkeys(p for p in re.findall(r"\w+", sem_acento(pergunta)) if p not in VAZIAS and (len(p) > 1 or p.isdigit())))[:20]
    if pergunta and not palavras:
        return {"total": 0, "modo": "nada para procurar", "resultados": []}
    tentativas = [("tudo", "")] if not palavras else [("todas as palavras", " AND ".join(f'"{p}"*' for p in palavras))] + ([("qualquer palavra", " OR ".join(f'"{p}"*' for p in palavras))] if len(palavras) > 1 else [])
    if q.get("modo") == "todas":
        tentativas = tentativas[:1]
    for modo, f in tentativas:
        de, w, ar = _DE + (" JOIN busca ON busca.rowid=d.id" if f else ""), " AND ".join(onde + (["busca MATCH ?"] if f else [])), args + ([f] if f else [])
        total = banco.um(f"SELECT COUNT(*) n FROM {de} WHERE {w}", ar)["n"]
        if total:
            break
    ds = banco.q(f"SELECT {_CAMPOS} FROM {de} WHERE {w} ORDER BY {'bm25(busca, 10, 6, 6, 4, 4, 1), ' if f else ''}d.id DESC LIMIT ? OFFSET ?", (*ar, limite, limite * pag)) if total else []
    return {"total": total, "pagina": pag, "modo": modo, "resultados": [{**_mostra(d, a), "trechos": _trechos(_texto(d["id"]), palavras, n) if palavras and n else []} for d in ds]}


def mudancas(a, q):
    """O que entrou, mudou ou saiu desde a última vez, para quem guarda uma cópia ou aprende com os documentos. Peça de novo com o "cursor" devolvido."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?::(\d+):(\d+))?", q.get("desde") or "0")
    if not m:
        raise Nao(400, "desde precisa ser o cursor da resposta anterior")
    t, i, limite = float(m[1]), int(m[2] or 0), max(1, _numero(q, "limite", 100, 500))
    regra = str(int((a["mudou"] or 0) * 1000))                      # vai no cursor: se as permissões do token mudaram, tudo de novo
    recomeca = bool(m[3]) and m[3] != regra
    if recomeca:
        t, i = 0.0, 0
    teto = time.time() - 1                                         # quem está sendo gravado agora fica para a próxima
    ds = banco.q("SELECT id, mudou, 1 vivo FROM docs WHERE estado IN ('pronto','erro') AND (mudou>? OR (mudou=? AND id>?)) AND mudou<=? "
                 "UNION ALL SELECT id, quando, 0 FROM apagados WHERE (quando>? OR (quando=? AND id>?)) AND quando<=? ORDER BY 2, 1 LIMIT ?", (t, t, i, teto, t, t, i, teto, limite))
    vis = {d["id"]: d for d in banco.q(f"SELECT {_CAMPOS} FROM {_DE} WHERE {_pode(a)} AND d.id IN ({','.join(str(d['id']) for d in ds) or '0'})")}
    ult = ds[-1] if ds else None
    return {"recomecou": recomeca, "documentos": [_mostra(vis[d["id"]], a) for d in ds if d["vivo"] and d["id"] in vis], "retirados": [d["id"] for d in ds if not d["vivo"] or d["id"] not in vis],
            "cursor": f"{ult['mudou']!r}:{ult['id']}:{regra}" if ult else f"{t!r}:{i}:{regra}", "tem_mais": len(ds) == limite}


def responde(a, c, q):
    """(json) ou ("arquivo", documento)."""
    _freia(a)
    if c in ("", "/"):
        return {"biblioteca": banco.VERSAO, "sistema": a["nome"], "documentos": conta(a), "ve_sigilosos": bool(a["restritos"]), "baixa_arquivos": bool(a["baixar"]),
                "so_ia_local": kia.config()["modo"] != "misto", "rotas": ["/categorias", "/buscar?q=", "/documentos/ID", "/documentos/ID/texto", "/documentos/ID/arquivo", "/mudancas?desde="]}
    if c == "/categorias":
        n = {r["categoria"]: r["n"] for r in banco.q(f"SELECT d.categoria, COUNT(*) n FROM {_DE} WHERE {_pode(a)} GROUP BY d.categoria")}
        return {"categorias": [{"codigo": x["slug"], "nome": x["nome"], "descricao": x["descricao"], "documentos": n.get(x["id"], 0)} for x in classifica.categorias() if x["id"] in a["categorias"]]}
    if c == "/buscar":
        return busca(a, q)
    if c == "/mudancas":
        return mudancas(a, q)
    m = re.fullmatch(r"/documentos/(\d{1,15})(?:/(texto|arquivo))?", c)
    if not m:
        raise Nao(404, "rota não encontrada; veja GET /api/v1")
    d = _um(a, int(m[1]))
    if m[2] == "texto":
        t, i, n = _texto(d["id"]), _numero(q, "inicio", 0, 10 ** 9), max(1, _numero(q, "tamanho", 20000, 200000))
        return {"id": d["id"], "titulo": d["titulo"] or d["nome"], "inicio": i, "total": len(t), "texto": t[i:i + n], "proximo": i + n if i + n < len(t) else None}
    if m[2] == "arquivo":
        if not a["baixar"]:
            raise Nao(403, "este token não pode baixar os arquivos originais")
        return ("arquivo", d)
    return _mostra(d, a, tudo=True)
