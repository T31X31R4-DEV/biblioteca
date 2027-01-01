"""Azkaban: a prateleira trancada. Quem está na Biblioteca pode mandar um livro para lá; ver, pegar ou apagar, só com a senha de Azkaban.
Não é só esconder: o arquivo e os dados dele ficam criptografados. A chave pública (aberta) só tranca; a chave que destranca fica embrulhada com a senha,
que não é guardada em lugar nenhum. Sem a senha não há como abrir, nem com acesso ao disco, ao banco ou ao backup.
Arquivo: "AZK1" + chave pública efêmera (32) + blocos AES-256-GCM de 1 MiB; o último bloco é marcado, então arquivo cortado ou mexido não abre."""
import contextlib, hashlib, json, os, pathlib, secrets, shutil, tempfile, threading, time
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
import backup, banco, escritorio, exames, fila, leitura

MARCA, BLOCO, MINUTOS = b"AZK1", 1 << 20, float(os.environ.get("AZKABAN_MINUTOS", "10"))
MEMORIA = "/dev/shm"                                               # o que precisa virar arquivo para ser mostrado fica só na memória
_abertos, _pdfs, _trava, _limpando = {}, {}, threading.Lock(), threading.Lock()
TXT = lambda v: json.dumps(v, ensure_ascii=False)


class Trancado(RuntimeError):
    pass


# ------------------------------------------------ chaves
def _deriva(segredo, efemera, publica):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=efemera + publica, info=b"biblioteca azkaban 1").derive(segredo)


def _embrulho(senha, sal):
    return hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 16, r=8, p=1, maxmem=2 ** 27, dklen=32)


def _publica():
    c = banco.le("azkaban")
    if not c:
        raise ValueError("crie primeiro a senha de Azkaban")
    return bytes.fromhex(c["publica"])


def _nova_chave():
    """(chave do arquivo, pública efêmera): quem tranca não consegue destrancar depois."""
    e, p = X25519PrivateKey.generate(), _publica()
    ef = e.public_key().public_bytes_raw()
    return _deriva(e.exchange(X25519PublicKey.from_public_bytes(p)), ef, p), ef


def _chave(priv, ef):
    k = X25519PrivateKey.from_private_bytes(priv)
    return _deriva(k.exchange(X25519PublicKey.from_public_bytes(ef)), ef, k.public_key().public_bytes_raw())


def _sela(j):
    k, ef = _nova_chave()
    return ef + AESGCM(k).encrypt(bytes(12), TXT(j).encode(), b"dados")


def _abre(priv, b):
    return json.loads(AESGCM(_chave(priv, b[:32])).decrypt(bytes(12), b[32:], b"dados"))


def _embrulha(senha, priv):
    sal = secrets.token_bytes(16)
    n = secrets.token_bytes(12)
    return {"sal": sal.hex(), "chave": (n + AESGCM(_embrulho(senha, sal)).encrypt(n, priv, b"chave")).hex()}


def _confere_senha(senha, entrada):
    if len(senha) < 10:
        raise ValueError("use uma senha de 10 caracteres ou mais")
    if entrada(senha):
        raise ValueError("use uma senha diferente da de entrada: senão quem entra na Biblioteca abre Azkaban")


def cria(senha, entrada):
    _confere_senha(senha, entrada)
    with _trava:
        if banco.le("azkaban"):
            raise ValueError("Azkaban já tem senha")
        k = X25519PrivateKey.generate()
        banco.grava("azkaban", {"publica": k.public_key().public_bytes_raw().hex(), **_embrulha(senha, k.private_bytes_raw())})


def _destranca(senha):
    c = banco.le("azkaban") or {}
    b = bytes.fromhex(c["chave"])
    try:
        return AESGCM(_embrulho(senha, bytes.fromhex(c["sal"]))).decrypt(b[:12], b[12:], b"chave")
    except InvalidTag:
        return None


def troca(atual, nova, entrada):
    priv = _destranca(atual)
    if not priv:
        return False
    _confere_senha(nova, entrada)
    banco.grava("azkaban", {**banco.le("azkaban"), **_embrulha(nova, priv)})
    with _trava:
        _abertos.clear(); _pdfs.clear()                            # quem estava com a porta aberta em outro aparelho precisa da nova
    return True


# ------------------------------------------------ porta: aberta só para quem digitou a senha, neste navegador, e por pouco tempo
def abre(sessao, senha):
    priv = _destranca(senha)
    if priv:
        with _trava:
            _abertos[sessao] = [priv, time.time() + MINUTOS * 60]
    return bool(priv)


def fecha(sessao=None):
    with _trava:
        for s in [s for s, (_, ate) in _abertos.items() if s == sessao or ate < time.time()]:
            del _abertos[s]
        if not _abertos:
            _pdfs.clear()


def aberto(sessao):
    a = _abertos.get(sessao)
    return bool(a and a[1] > time.time())


def _priv(sessao):
    with _trava:
        a = _abertos.get(sessao)
        if not a or a[1] < time.time():
            raise Trancado("Azkaban está trancada: digite a senha")
        a[1] = time.time() + MINUTOS * 60
        return a[0]


segue = _priv


def resumo(sessao=None):
    return {"existe": bool(banco.le("azkaban")), "aberto": aberto(sessao), "livros": banco.um("SELECT COUNT(*) n FROM cofre WHERE apagar IS NULL")["n"]}


# ------------------------------------------------ o arquivo trancado
def _num(i, fim):
    return i.to_bytes(11, "big") + bytes([fim])


class Cifra:
    """Vai trancando enquanto chega: o conteúdo em claro não passa pelo disco."""
    def __init__(self, f):
        self.k, ef = _nova_chave()
        self.a, self.f, self.resto, self.i, self.h, self.tam = AESGCM(self.k), f, bytearray(), 0, hashlib.sha256(), 0
        f.write(MARCA + ef)

    def _bloco(self, b, fim):
        self.f.write(self.a.encrypt(_num(self.i, fim), bytes(b), None)); self.i += 1

    def write(self, b):
        self.h.update(b); self.tam += len(b); self.resto += b
        while len(self.resto) > BLOCO:                             # sempre sobra algo, para marcar o último
            self._bloco(self.resto[:BLOCO], 0); del self.resto[:BLOCO]

    def termina(self):
        self._bloco(self.resto, 1)
        self.f.flush(); os.fsync(self.f.fileno())


class Leitor:
    """Lê qualquer pedaço do arquivo trancado, sem abrir o resto (o vídeo pode avançar)."""
    def __init__(self, arq, priv=None, chave=None):
        self.f = open(arq, "rb")
        c = self.f.read(36)
        if c[:4] != MARCA:
            self.f.close(); raise ValueError("o arquivo não é de Azkaban ou está danificado")
        self.a = AESGCM(chave or _chave(priv, c[4:]))
        corpo = os.path.getsize(arq) - 36
        self.n = max(1, -(-corpo // (BLOCO + 16)))
        self.tam = corpo - 16 * self.n

    def bloco(self, i):
        self.f.seek(36 + i * (BLOCO + 16))
        try:
            return self.a.decrypt(_num(i, int(i == self.n - 1)), self.f.read(BLOCO + 16), None)
        except InvalidTag:
            raise ValueError("o arquivo trancado está danificado ou foi mexido")

    def pedacos(self, de=0, ate=None):
        ate = self.tam if ate is None else ate
        for i in range(de // BLOCO, self.n):
            if i * BLOCO >= ate and i:
                return
            b = self.bloco(i)
            yield b[max(0, de - i * BLOCO):ate - i * BLOCO]

    def __enter__(self): return self
    def __exit__(self, *a): self.f.close()


def _novo():
    if m := banco.arquivos_ok():
        raise fila.SemPasta(m)
    (banco.ARQUIVOS / "azkaban").mkdir(exist_ok=True)
    return f"azkaban/{secrets.token_hex(16)}.azk"


def _poe(rel, cifra, cartao, resto):
    """Confere o que foi gravado (lendo de volta) e só então registra."""
    arq, tmp = banco.ARQUIVOS / rel, banco.ARQUIVOS / (rel + ".novo")
    h = hashlib.sha256()
    with Leitor(tmp, chave=cifra.k) as l:
        for b in l.pedacos():
            h.update(b)
    if h.digest() != cifra.h.digest():
        raise OSError("o arquivo trancado não ficou igual ao original; nada mudou")
    with open(tmp, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    with fila._guarda:
        if banco.mudando:
            raise fila.SemPasta("os documentos estão mudando de pasta; tente quando terminar")
        os.replace(tmp, arq)
        return banco.x("INSERT INTO cofre (caminho, sha, tamanho, criado, cartao, resto) VALUES (?,?,?,?,?,?)",
                       (rel, sha, arq.stat().st_size, time.time(), _sela(cartao), _sela(resto))).lastrowid


def _cartao(nome, ext, tam, sha, **k):
    return {"nome": nome, "ext": ext, "tamanho": tam, "sha": sha, "titulo": "", "resumo": "", "paginas": None, "categoria": "", "data_doc": None, **k}


def recebe(nome, pedacos, origem=""):
    """Envio direto: não passa pela biblioteca, pela leitura nem pela K-ia."""
    rel, nome = _novo(), fila.limpa_nome(nome)
    tmp = banco.ARQUIVOS / (rel + ".novo")
    try:
        with open(tmp, "wb") as f:
            c = Cifra(f)
            for b in pedacos:
                c.write(b)
            c.termina()
        sha = c.h.hexdigest()
        i = _poe(rel, c, _cartao(nome, os.path.splitext(nome)[1].lower().lstrip("."), c.tam, sha), {"origem": fila.limpa_origem(origem)})
    finally:
        tmp.unlink(missing_ok=True)
    fora = banco.um("SELECT id FROM docs WHERE sha=?", (sha,))
    return {"id": i, "azkaban": True, "fora": fora and fora["id"]}


def tranca(ids, limite=25):
    """Leva documentos da biblioteca para Azkaban e apaga tudo o que ficou para trás: arquivo, texto, prévias, busca. Em levas, para o navegador não esperar demais."""
    _publica()
    fim, n, erros, faltam = time.time() + limite, 0, [], 0
    for k, i in enumerate(ids):
        if time.time() > fim:
            faltam = len(ids) - k; break
        d = banco.um("SELECT * FROM docs WHERE id=? AND apagar IS NULL", (i,))
        if not d:
            continue
        try:
            _tranca_um(d); n += 1
        except fila.SemPasta:
            raise
        except (OSError, ValueError) as e:
            erros.append({"id": i, "nome": d["nome"], "erro": getattr(e, "strerror", None) or str(e)})
    if n:
        exames.vincula(); threading.Thread(target=limpa, daemon=True).start()
    return {"n": n, "faltam": faltam, "erros": erros}


def _tranca_um(d):
    i, arq = d["id"], banco.ARQUIVOS / d["caminho"]
    rel = _novo(); tmp = banco.ARQUIVOS / (rel + ".novo")
    banco.x("UPDATE docs SET lixo=COALESCE(lixo,?) WHERE id=?", (time.time(), i))      # a fila não pega mais este
    try:
        espera = time.time() + 8
        time.sleep(.02)
        while any(v.get("id") == i for v in list(fila.atual.values())):
            if time.time() > espera:
                raise ValueError("está sendo analisado agora; tente daqui a pouco")
            time.sleep(.2)
        if not arq.is_file():
            raise ValueError("o arquivo não está mais na pasta dos documentos")
        with open(arq, "rb") as a, open(tmp, "wb") as f:
            c = Cifra(f)
            while b := a.read(BLOCO):
                c.write(b)
            c.termina()
        d = {**banco.um("SELECT * FROM docs WHERE id=?", (i,)), "lixo": None}
        cat = (banco.um("SELECT slug FROM categorias WHERE id=?", (d["categoria"],)) or {}).get("slug") or ""
        texto = (banco.um("SELECT texto FROM busca WHERE rowid=?", (i,)) or {}).get("texto") or ""
        _poe(rel, c, _cartao(d["nome"], d["ext"], c.tam, c.h.hexdigest(), titulo=d["titulo"], resumo=d["resumo"], paginas=d["paginas"], categoria=cat, data_doc=d["data_doc"]),
             {"doc": d, "texto": texto, "origem": d["origem"], "mod": arq.stat().st_mtime})
        fila.apaga(d)
    except BaseException:
        banco.x("UPDATE docs SET lixo=? WHERE id=?", (d["lixo"], i))
        raise
    finally:
        tmp.unlink(missing_ok=True)


def limpa():
    """O SQLite deixa restos do que foi apagado. Aqui some com eles, e com a cópia do catálogo feita para o último backup."""
    with _limpando:
        try:
            banco.x("INSERT INTO busca(busca) VALUES('optimize')")
            banco.x("UPDATE config SET valor='null' WHERE chave='desfazer'")
            if not banco.le("sem_restos"):                         # uma vez: restos de antes da 1.9.0
                banco.x("VACUUM"); banco.grava("sem_restos", 1)
            banco.x("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception as e:
            print("azkaban, faxina:", e, flush=True)
        with backup.trava:
            (banco.DADOS / "copia" / "biblioteca.db").unlink(missing_ok=True)


# ------------------------------------------------ com a porta aberta
def _linha(i):
    r = banco.um("SELECT * FROM cofre WHERE id=? AND apagar IS NULL", (i,))
    if not r:
        raise LookupError("este livro não está em Azkaban")
    if not (banco.ARQUIVOS / r["caminho"]).is_file():
        raise LookupError(banco.arquivos_ok() or "o arquivo trancado não está mais na pasta dos documentos")
    return r


def _mostra(priv, r):
    c = _abre(priv, r["cartao"])
    return {**c, "id": r["id"], "criado": r["criado"], "previa": "pdf" if c["ext"] == "pdf" else escritorio.previa_de(c["ext"]),
            "midia": "audio" if c["ext"] in leitura.AUDIO else "video" if c["ext"] in leitura.VIDEO else "", "imagem": c["ext"] in leitura.IMAGENS}


def lista(sessao):
    if not aberto(sessao):
        return {**resumo(sessao), "itens": []}
    priv = _priv(sessao)
    itens = [_mostra(priv, r) for r in banco.q("SELECT id, criado, cartao FROM cofre WHERE apagar IS NULL")]
    return {**resumo(sessao), "minutos": MINUTOS, "itens": sorted(itens, key=lambda c: exames.sem_acento(c["titulo"] or c["nome"]))}


def um(sessao, i):
    return _mostra(_priv(sessao), _linha(i))


def leitor(sessao, i):
    priv, r = _priv(sessao), _linha(i)
    return _abre(priv, r["cartao"]), Leitor(banco.ARQUIVOS / r["caminho"], priv)


@contextlib.contextmanager
def _na_memoria(sessao, i):
    """O arquivo em claro num disco de memória, só enquanto é desenhado."""
    c, l = leitor(sessao, i)
    with l, tempfile.TemporaryDirectory(dir=MEMORIA) as t:
        if shutil.disk_usage(MEMORIA).free < l.tam * 1.2 + (30 << 20):
            raise escritorio.NaoDeu("este arquivo é grande demais para abrir na tela sem passar pelo disco; use Baixar")
        f = pathlib.Path(t) / "livro"
        with open(f, "wb") as a:
            for b in l.pedacos():
                a.write(b)
        yield c, f, t


def ver(sessao, i, a, n=1):
    """Prévias, sem guardar nada em disco. a: puro, planilha, folhas, pagina, imagem."""
    if a in ("folhas", "pagina") and (b := _pdfs.get(i)):
        _priv(sessao); _linha(i)
        with tempfile.NamedTemporaryFile(dir=MEMORIA) as f:
            f.write(b); f.flush()
            return leitura.paginas_pdf(f.name) if a == "folhas" else leitura.desenha(f.name, n, MEMORIA)
    with _na_memoria(sessao, i) as (c, f, t):
        qual = "pdf" if c["ext"] == "pdf" else escritorio.previa_de(c["ext"])
        if leitura.tipo(f, c["nome"])[0] != "documento":
            raise escritorio.NaoDeu("este arquivo não é o que o nome diz")
        if a == "puro" and qual == "texto":
            return escritorio.texto_puro(f)
        if a == "imagem" and c["ext"] in leitura.IMAGENS:
            return leitura.previa(f, MEMORIA)
        if a == "planilha" and qual == "planilha":
            with escritorio._um, tempfile.TemporaryDirectory(dir=MEMORIA) as t2:
                return json.loads(escritorio._tabela(f, c["ext"], t2))
        if a in ("folhas", "pagina") and qual in ("pdf", "paginas"):
            if qual == "paginas":
                with escritorio._um, tempfile.TemporaryDirectory(dir=MEMORIA) as t2:
                    b = escritorio._converte(f, c["ext"], "pdf", t2)[0].read_bytes()
                with _trava:
                    if _abertos and len(b) < 60 << 20:             # para a página 2 não converter tudo de novo; some quando tranca
                        while len(_pdfs) > 2:
                            _pdfs.pop(next(iter(_pdfs)))
                        _pdfs[i] = b
                f.write_bytes(b)
            return leitura.paginas_pdf(f) if a == "folhas" else leitura.desenha(f, n, MEMORIA)
    raise LookupError("este formato não abre assim")


def retira(sessao, i):
    """Volta para a biblioteca, com os dados de antes. Continua sigiloso: fora da API e longe da IA de nuvem."""
    priv, r = _priv(sessao), _linha(i)
    c, resto = _abre(priv, r["cartao"]), _abre(priv, r["resto"])
    tmp, h = fila.temporario(), hashlib.sha256()
    try:
        with Leitor(banco.ARQUIVOS / r["caminho"], priv) as l, open(tmp, "wb") as f:
            for b in l.pedacos():
                h.update(b); f.write(b)
            f.flush(); os.fsync(f.fileno())
        if h.hexdigest() != c["sha"]:
            raise ValueError("o arquivo trancado está danificado")
        d, extra = resto.get("doc"), None
        if d:
            cat = banco.um("SELECT id FROM categorias WHERE slug=?", (c["categoria"],)) if c["categoria"] else None
            extra = {k: d[k] for k in ("titulo", "resumo", "data_doc", "campos", "exames", "etiquetas", "pessoa", "paginas", "leitura", "metodo", "modelo", "confianca", "conferir", "travado", "criado", "pessoal") if k in d}
            extra |= {"categoria": cat and cat["id"], "estado": "pronto" if cat and d["leitura"] else "fila"}
        g = fila.guarda(tmp, h.hexdigest(), c["tamanho"], c["nome"], None, True, resto.get("mod"), resto.get("origem") or "", extra=extra, texto=resto.get("texto") or "")
    finally:
        pathlib.Path(tmp).unlink(missing_ok=True)
    _some(r); exames.vincula()
    return {"id": g["id"]}


def exclui(sessao, i):
    _priv(sessao); _linha(i)
    banco.x("UPDATE cofre SET apagar=? WHERE id=?", (time.time() + 25, i))
    return {"n": 1}


def desfaz(sessao, i):
    _priv(sessao)
    return {"n": banco.x("UPDATE cofre SET apagar=NULL WHERE id=? AND apagar IS NOT NULL", (i,)).rowcount}


def _some(r):
    (banco.ARQUIVOS / r["caminho"]).unlink(missing_ok=True)
    banco.x("DELETE FROM cofre WHERE id=?", (r["id"],))
    with _trava:
        _pdfs.pop(r["id"], None)


def ronda():
    """Tranca quem esqueceu a porta aberta e apaga o que passou do prazo de desfazer."""
    while True:
        time.sleep(3)
        try:
            fecha()
            if not banco.arquivos_ok():
                for r in banco.q("SELECT id, caminho FROM cofre WHERE apagar < ?", (time.time(),)):
                    _some(r)
        except Exception as e:
            print("azkaban:", e, flush=True)
