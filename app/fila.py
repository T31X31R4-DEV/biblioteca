"""Guarda os arquivos e processa a fila: ler → classificar → ligar pedidos e resultados. Um documento por vez."""
import collections, datetime as dt, hashlib, json, os, pathlib, re, shutil, threading, time, traceback
import banco, classifica, exames, kia, leitura

atual = {}                                                         # {"lendo": {...}, "analisando": {...}}: o que cada um dos dois está fazendo
kia_fora = {"ate": 0, "motivo": ""}                                # a K-ia não está respondendo a ninguém: não insiste documento por documento
_guarda = threading.Lock()
TXT = lambda v: json.dumps(v, ensure_ascii=False)
DUVIDA = "⚠ conferir no original"
_avisados = set()


class SemPasta(RuntimeError):
    pass


def temporario():
    m = banco.arquivos_ok()
    if m:
        raise SemPasta(m)
    d = banco.ARQUIVOS / ".tmp"
    d.mkdir(exist_ok=True)
    return d / os.urandom(12).hex()


def limpa_nome(n):
    n = pathlib.PurePath(str(n or "").replace("\\", "/")).name
    n = re.sub(r"[\x00-\x1f\x7f/:*?\"<>|]+", "_", n).strip(" .") or "documento"
    base, ext = os.path.splitext(n)
    ext = ext[:20]
    return base.encode()[:230 - len(ext.encode())].decode("utf-8", "ignore") + ext      # o disco aceita até 255 bytes


def limpa_origem(o):
    """"Projetos/LoRa/docs": a pasta de onde o arquivo veio. Só informação; não vira caminho no disco."""
    return "/".join(re.sub(r"[\x00-\x1f\x7f]+", " ", p).strip() for p in str(o or "").replace("\\", "/").split("/") if p.strip() not in ("", ".", ".."))[:500]


def guarda(tmp, sha, tamanho, nome, categoria=None, sigiloso=False, data=None, origem="", extra=None, texto=""):
    """Põe um arquivo já gravado (temporário, na mesma pasta) na biblioteca. Devolve {id, repetido, versao}.
    Conteúdo igual: sobrepõe o que está no disco, sem duplicar. Mesmo nome com conteúdo diferente: ficam as duas versões."""
    nome, origem = limpa_nome(nome), limpa_origem(origem)
    suspeito = leitura.tipo(tmp, nome)[0] == "suspeito"
    if suspeito:
        categoria = None                                           # vai para Indeterminados, mesmo que você tenha escolhido outra no envio
    if data and 0 < data < time.time() + 86400:
        os.utime(tmp, (data, data))
    with _guarda:
        if banco.mudando or pathlib.Path(tmp).parent.parent != banco.ARQUIVOS:
            raise SemPasta("os documentos estão mudando de pasta; envie de novo quando terminar")
        ja = banco.um("SELECT id, nome, lixo, caminho, origem FROM docs WHERE sha=?", (sha,))
        if ja:
            alvo = banco.ARQUIVOS / ja["caminho"]
            alvo.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, alvo)
            banco.x("UPDATE docs SET lixo=NULL, apagar=NULL, lote=NULL, origem=? WHERE id=?", (ja["origem"] or origem, ja["id"]))
            if ja["lixo"]:
                exames.vincula()
            return {"id": ja["id"], "repetido": True, "nome": ja["nome"], "suspeito": suspeito}
        base, ext = os.path.splitext(nome)
        pasta, n = time.strftime("%Y/%m"), 1
        (banco.ARQUIVOS / pasta).mkdir(parents=True, exist_ok=True)
        rel = f"{pasta}/{nome}"                                    # o nome de origem; só outro arquivo com o mesmo nome ganha "(2)"
        while (banco.ARQUIVOS / rel).exists() or banco.um("SELECT 1 FROM docs WHERE caminho=?", (rel,)):
            n += 1
            rel = f"{pasta}/{base} ({n}){ext}"
        versao = bool(banco.um("SELECT 1 FROM docs WHERE nome=? AND (origem=? OR origem='' OR ?='') AND lixo IS NULL", (nome, origem, origem)))
        os.replace(tmp, banco.ARQUIVOS / rel)
        c = banco.um("SELECT id FROM categorias WHERE slug=?", (categoria,)) if categoria else None
        v = {"nome": nome, "ext": ext.lower().lstrip("."), "tamanho": tamanho, "sha": sha, "caminho": rel, "criado": banco.agora(), "titulo": "", "categoria": c and c["id"], "sigiloso": int(sigiloso),
             "travado": TXT(["categoria"] if c else []), "origem": origem, **(extra or {})}      # extra: os dados de quem volta de Azkaban, já prontos
        i = banco.x(f"INSERT INTO docs ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", tuple(v.values())).lastrowid
        indexa(i, texto)
    acorda.set()
    return {"id": i, "repetido": False, "versao": versao, "suspeito": suspeito}


def indexa(i, texto=None):
    d = banco.um("SELECT * FROM docs WHERE id=?", (i,))
    campos = " ".join([d["pessoa"], d["origem"], *json.loads(d["campos"]).values(), *json.loads(d["exames"])])
    v = (d["titulo"], d["nome"], " ".join(json.loads(d["etiquetas"])), d["resumo"], campos)
    if texto is None:
        banco.x("UPDATE busca SET titulo=?, nome=?, etiquetas=?, resumo=?, campos=? WHERE rowid=?", (*v, i))
    else:
        with banco.transacao():
            banco.x("DELETE FROM busca WHERE rowid=?", (i,))
            banco.x("INSERT INTO busca (rowid, titulo, nome, etiquetas, resumo, campos, texto) VALUES (?,?,?,?,?,?,?)", (i, *v, texto))


def le(d):
    """Primeira metade: tipo e texto. True se o documento já terminou (áudio, vídeo, suspeito) e não precisa da K-ia."""
    i, arq = d["id"], banco.ARQUIVOS / d["caminho"]
    p = lambda **k: banco.x(f"UPDATE docs SET {', '.join(f'{c}=?' for c in k)} WHERE id=?", (*k.values(), i))
    trav = set(json.loads(d["travado"]))
    qual, motivo = leitura.tipo(arq, d["nome"])
    if qual == "midia" or qual == "suspeito" and "categoria" not in trav:      # nada para a IA ler
        slug = "midia" if qual == "midia" else "indeterminado"
        c = banco.um("SELECT id FROM categorias WHERE slug=?", (slug,))["id"]
        p(categoria=d["categoria"] if "categoria" in trav else c, titulo=d["titulo"] if "titulo" in trav else d["nome"], leitura=motivo or "áudio ou vídeo", resumo=d["resumo"] if "resumo" in trav else "",
          metodo="voce" if "categoria" in trav else "tipo", confianca=1, conferir=0, estado="pronto", erro="", ia_pendente=0, tentativas=0)
        indexa(i, "")
        return True
    texto, pag, como = leitura.le(arq, d["nome"])
    indexa(i, texto); p(paginas=pag, leitura=como, pessoal=int(classifica.tem_pessoal(texto, d["nome"])), estado="lido")
    return False


def _volta(t):
    """Quando tentar este de novo. Se a K-ia está fora para todos, tenta assim que ela voltar."""
    return 0 if kia_fora["ate"] else banco.agora() + min(3600, 300 * 2 ** min(t, 4))


def _pergunta(texto, d, r, c):
    """(resposta em JSON, dados da resposta, aviso, precisa tentar de novo)"""
    if c["modo"] == "desligada" or len(texto.strip()) < 20:
        return None, None, "", False
    if kia_fora["ate"] > time.time():
        return None, None, kia_fora["motivo"], True
    nuvem, aviso, usado = c["modo"] == "misto" and classifica.pode_nuvem(r, d), "", None
    try:
        for _ in (0, 1):
            usado = kia.analisa(classifica.instrucao(), classifica.amostra(texto, d["nome"], 16000 if nuvem else 7000), not nuvem)
            if kia_fora["ate"]:                                    # voltou: os que esperavam entram já
                kia_fora.update(ate=0, motivo=""); banco.x("UPDATE docs SET proxima=0 WHERE ia_pendente=1")
            try:
                return classifica.le_json(usado["resposta"]), usado, "", False
            except ValueError:
                aviso = "a IA respondeu fora do formato"
        return None, usado, aviso, False
    except kia.Fora as e:
        try:
            kia.estado()                                           # responde, então o problema foi só com este documento
        except kia.Fora as g:
            if kia.config() == c:                                  # você pode ter acabado de trocar o endereço ou o token
                kia_fora.update(ate=time.time() + 60, motivo=str(g))
        return None, None, str(e), True


def analisa(d):
    """Segunda metade: classificar pelo texto já lido."""
    i = d["id"]
    p = lambda **k: banco.x(f"UPDATE docs SET {', '.join(f'{c}=?' for c in k)} WHERE id=?", (*k.values(), i))
    texto = (banco.um("SELECT texto FROM busca WHERE rowid=?", (i,)) or {}).get("texto") or ""
    r, c = classifica.regras(texto, d["nome"]), kia.config()
    j, usado, aviso, espera = _pergunta(texto, d, r, c)
    d = banco.um("SELECT * FROM docs WHERE id=?", (i,))           # você pode ter editado enquanto isso
    if not d:
        return
    trav = set(json.loads(d["travado"]))
    if espera and d["metodo"] == "ia":                             # nova análise sem a K-ia no ar: fica como estava até ela voltar
        t = d["tentativas"] + 1
        p(estado="pronto", erro=aviso, ia_pendente=1, tentativas=t, proxima=_volta(t) if kia.config() == c else 0)
        return
    slug, conf, metodo = r["slug"], r["confianca"], "regras"
    if j and j["slug"]:
        slug, conf, metodo = j["slug"], j["confianca"], "ia"
    nova = None
    if j and j["nova"] and slug == "outros" and "categoria" not in trav:      # nada serve: a K-ia pode criar uma categoria, para você aprovar
        nova = classifica.propoe(j["nova"], r["pessoal"] or d["sigiloso"])
        slug = nova or slug
    conferir = conf < .7 or bool(j and not nova and r["confianca"] >= .7 and r["slug"] != slug)
    cat = banco.um("SELECT * FROM categorias WHERE slug=?", (slug,)) or banco.um("SELECT * FROM categorias WHERE slug='outros'")
    if "categoria" in trav and d["categoria"]:
        cat = banco.um("SELECT * FROM categorias WHERE id=?", (d["categoria"],)) or cat
        conf, metodo, conferir = 1, "voce", False
    campos = (j or {}).get("campos") or {}
    duvida = classifica.confere_no_texto(campos, texto)
    ex = exames.canoniza([*(j or {}).get("exames", []), *exames.acha(texto)]) if cat["papel"] else []
    novo = {"categoria": cat["id"], "titulo": (j or {}).get("titulo") or os.path.splitext(d["nome"])[0].replace("_", " "), "resumo": (j or {}).get("resumo") or "",
            "data_doc": (j or {}).get("data") or classifica.data(texto), "pessoa": (j or {}).get("pessoa") or (classifica.pessoa(texto) if cat["sigiloso"] else ""),
            "campos": TXT({**campos, **({DUVIDA: ", ".join(duvida)} if duvida else {})}), "exames": TXT(ex), "etiquetas": TXT((j or {}).get("etiquetas") or [])}
    novo = {k: v for k, v in novo.items() if k not in trav}
    t = d["tentativas"] + 1 if espera else 0
    p(**novo, confianca=conf, metodo=metodo, modelo=(usado or {}).get("modelo", "") + (" (local)" if (usado or {}).get("local") else "") if j else "", conferir=int(conferir or bool(duvida)),
      estado="pronto", erro=aviso if not j else "", ia_pendente=int(espera), tentativas=t, proxima=_volta(t) if espera and kia.config() == c else 0)      # mudou a K-ia no meio: tenta já
    indexa(i)
    if cat["papel"] or d["categoria"]:
        exames.vincula()


_fins = collections.deque(maxlen=40)                               # a hora em que cada um terminou: dá o ritmo
_conta = threading.Lock()
FALTA = "lixo IS NULL AND estado IN ('fila','lendo','lido','analisando')"
leitura.andou = lambda feito, total: atual.get("lendo", {}).update(pagina=[feito, total])


def andamento():
    """Para a barra: quantos desta leva já foram, quantos faltam e o que está sendo feito agora."""
    n = {x["estado"]: x["n"] for x in banco.q(f"SELECT estado, COUNT(*) n FROM docs WHERE {FALTA} GROUP BY estado")}
    f, agora = list(_fins), time.time()
    return {"feitos": banco.le("feitos") or 0, "falta": sum(n.values()), "por_ler": n.get("fila", 0) + n.get("lendo", 0), "media": round((f[-1] - f[0]) / (len(f) - 1), 1) if len(f) > 4 else 0,
            "agora": {k: {**v, "ha": round(agora - v["desde"])} for k, v in list(atual.items())}, "ultimo": round(agora - f[-1]) if f else None, "parado": banco.arquivos_ok(), "kia_fora": kia_fora["motivo"]}


def _contou():
    with _conta:
        _fins.append(time.time())
        falta = banco.um(f"SELECT 1 FROM docs WHERE {FALTA} LIMIT 1")
        banco.grava("feitos", (banco.le("feitos") or 0) + 1 if falta else 0)
        if not falta:
            _fins.clear()


def exclui(onde, a=(), de_vez=False):
    """Tira da vista na hora. De vez = o arquivo só é apagado do disco 25 segundos depois, para dar tempo de desfazer."""
    lote = int(time.time() * 1000)
    n = banco.x(f"UPDATE docs SET lote=?, lixo_antes=lixo, lixo=COALESCE(lixo,?), apagar=? WHERE apagar IS NULL AND ({onde})", (lote, time.time(), time.time() + 25 if de_vez else None, *a)).rowcount
    exames.vincula()
    return {"n": n, "lote": lote}


def desfaz_exclusao(lote):
    n = banco.x("UPDATE docs SET lixo=lixo_antes, apagar=NULL, lote=NULL WHERE lote=? AND lixo IS NOT NULL", (lote,)).rowcount
    exames.vincula(); acorda.set()
    return {"n": n}


def _apaga_vencidos():
    for d in banco.q("SELECT id FROM docs WHERE apagar < ?", (time.time(),)):
        with _guarda:                                             # o mesmo arquivo pode estar chegando de novo agora
            v = banco.um("SELECT id, caminho FROM docs WHERE id=? AND apagar < ?", (d["id"], time.time()))
            if v:
                apaga(v)


# Dois trabalhando juntos: um lê os arquivos (OCR), o outro conversa com a K-ia. Um PDF enorme não segura a classificação dos outros.
_PEGA = {"lendo": "lixo IS NULL AND estado='fila' AND ia_pendente=0 ORDER BY proxima=1 DESC, id",
         "analisando": "lixo IS NULL AND (estado='lido' OR (estado='fila' AND ia_pendente=1) OR (estado='pronto' AND ia_pendente=1 AND proxima<:agora AND :kia)) ORDER BY estado='pronto', proxima=1 DESC, id"}
_chama = {k: threading.Event() for k in _PEGA}


class _Todos:
    def set(self):
        for e in _chama.values():
            e.set()


acorda = _Todos()


def roda(qual):
    while True:
        d = None
        try:
            if not banco.arquivos_ok():
                d = banco.um(f"SELECT * FROM docs WHERE {_PEGA[qual]} LIMIT 1", {"agora": banco.agora(), "kia": kia_fora["ate"] < time.time()} if qual == "analisando" else ())
            if d:
                atual[qual] = {"id": d["id"], "nome": d["nome"], "desde": time.time()}
                novo = d["estado"] != "pronto"                    # nova tentativa com a K-ia não conta de novo
                banco.x("UPDATE docs SET estado=? WHERE id=?", (qual, d["id"]))
                if (analisa(d) or True) if qual == "analisando" else le(d):
                    if novo:
                        _contou()
                else:
                    _chama["analisando"].set()
        except Exception as e:
            traceback.print_exc()
            if d:
                banco.x("UPDATE docs SET estado='erro', erro=?, ia_pendente=0 WHERE id=?", (str(e)[:300] or type(e).__name__, d["id"]))
                _contou()
        atual.pop(qual, None)
        if not d:
            _chama[qual].wait(10); _chama[qual].clear()


# ------------------------------------------------ pasta de entrada: o que cair lá entra sozinho
def _entrada(vistos):
    if not banco.ajustes()["entrada"] or not banco.ENTRADA.is_dir() or banco.arquivos_ok():
        return {}
    novos = {}
    for raiz, pastas, nomes in os.walk(banco.ENTRADA):
        pastas[:] = [p for p in pastas if not p.startswith((".", "@", "#"))]
        for n in nomes:
            f = pathlib.Path(raiz) / n
            if n.startswith((".", "~$")) or n.lower().endswith((".part", ".tmp", ".crdownload", ".filepart")) or f.is_symlink() or n in ("Thumbs.db", "desktop.ini"):
                continue
            try:
                s = f.stat()
            except OSError:
                continue
            k = (s.st_size, s.st_mtime)
            if vistos.get(str(f)) != k or not s.st_size:         # ainda copiando: espera ficar parado uma volta
                novos[str(f)] = k; continue
            tmp, h = temporario(), hashlib.sha256()
            try:
                if not os.access(raiz, os.W_OK):
                    raise PermissionError("sem permissão para tirar o arquivo desta pasta")
                with open(f, "rb") as a, open(tmp, "wb") as b:
                    while bloco := a.read(1 << 20):
                        h.update(bloco); b.write(bloco)
                    b.flush(); os.fsync(b.fileno())
                guarda(tmp, h.hexdigest(), s.st_size, n, data=s.st_mtime, origem=os.path.relpath(raiz, banco.ENTRADA))
                f.unlink()
            except (OSError, SemPasta) as e:
                if str(f) not in _avisados:
                    _avisados.add(str(f)); print(f"entrada: não consegui guardar {f}: {e}", flush=True)
                novos[str(f)] = k
            finally:
                pathlib.Path(tmp).unlink(missing_ok=True)
    return novos


def vigia():
    vistos, faxina = {}, 0
    while True:
        try:
            if not banco.arquivos_ok():
                _apaga_vencidos()
            vistos = _entrada(vistos)
            if time.time() - faxina > 3600 and not banco.arquivos_ok():
                faxina = time.time()
                leitura.limpa_previas()
                for d in banco.q("SELECT id, caminho FROM docs WHERE lixo < ?", (banco.agora() - banco.ajustes()["lixeira_dias"] * 86400,)):
                    apaga(d)
                for f in (banco.ARQUIVOS / ".tmp").glob("*"):
                    if time.time() - f.stat().st_mtime > 86400:
                        f.unlink()
        except Exception:
            traceback.print_exc()
        time.sleep(float(os.environ.get("ENTRADA_INTERVALO", "10")))


def apaga(d):
    (banco.ARQUIVOS / d["caminho"]).unlink(missing_ok=True)
    r = banco.um("SELECT sha FROM docs WHERE id=?", (d["id"],))
    if r:
        leitura.limpa_previas(r["sha"])
    with banco.transacao():
        for s in ("DELETE FROM busca WHERE rowid=?", "DELETE FROM vinculos WHERE pedido=?1 OR resultado=?1", "DELETE FROM docs WHERE id=?"):
            banco.x(s, (d["id"],))


def _marca_pessoais():
    """Documentos de antes da 1.7.0: vê uma vez se há sinal de dado pessoal. Até lá, a API não os mostra."""
    while l := banco.q("SELECT d.id, d.nome, b.texto FROM docs d LEFT JOIN busca b ON b.rowid=d.id WHERE d.pessoal IS NULL AND d.estado NOT IN ('fila','lendo','lido') LIMIT 50"):
        for d in l:
            banco.x("UPDATE docs SET pessoal=? WHERE id=?", (int(classifica.tem_pessoal(d["texto"] or "", d["nome"])), d["id"]))


def _recupera_pdfs():
    """1.9.1: PDFs bons que antes foram tomados por binário voltam para a leitura."""
    if banco.arquivos_ok():
        return
    for d in banco.q("SELECT id, nome, caminho FROM docs WHERE ext='pdf' AND lixo IS NULL AND estado='pronto' AND leitura LIKE 'binário sem formato conhecido%'"):
        try:
            if leitura.tipo(banco.ARQUIVOS / d["caminho"], d["nome"])[0] == "documento":
                banco.x("UPDATE docs SET estado='fila', erro='', tentativas=0, proxima=0, ia_pendente=0 WHERE id=?", (d["id"],)); acorda.set()
        except Exception as e:
            print("pdf", d["id"], e, flush=True)


def inicia():
    threading.Thread(target=_recupera_pdfs, daemon=True).start()
    threading.Thread(target=_marca_pessoais, daemon=True).start()
    for f, a in ((roda, ("lendo",)), (roda, ("analisando",)), (vigia, ())):
        threading.Thread(target=f, args=a, daemon=True).start()
