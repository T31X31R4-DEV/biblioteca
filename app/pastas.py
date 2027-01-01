"""Onde ficam os documentos: escolher a pasta pela tela e mudar tudo de lugar com segurança.
O Docker mostra o disco da máquina dentro de /maquina (ver docker-compose.yml): /dados da máquina é /maquina/dados aqui."""
import hashlib, os, pathlib, shutil, threading, time
import backup, banco, fila

MAQUINA = pathlib.Path(os.environ.get("MAQUINA", "/maquina"))
PADRAO = banco.ARQUIVOS
MUDANDO = ".biblioteca-mudando"
_trava = threading.Lock()
ultimo = {}


def mostra(p):
    """O caminho como a pessoa conhece, na máquina dela."""
    p = pathlib.Path(p)
    return "/" + str(p.relative_to(MAQUINA)).lstrip(".") if p.is_relative_to(MAQUINA) else "documentos (ao lado do programa)"


SISTEMA = {"proc", "sys", "dev", "run", "boot", "etc", "bin", "sbin", "usr", "lib", "lib32", "lib64", "libx32", "System", "Library", "private", "cores"}


def _resolve(caminho):
    """Segue os atalhos como a máquina seguiria: um atalho para /mnt/x vale /mnt/x de lá, não daqui de dentro."""
    falta, feito, voltas = [p for p in str(caminho).split("/") if p not in ("", ".")][::-1], [], 0
    while falta:
        p = falta.pop()
        if p == "..":
            feito = feito[:-1]; continue
        aqui = MAQUINA.joinpath(*feito, p)
        if aqui.is_symlink():
            voltas += 1
            if voltas > 20:
                raise ValueError("atalho sem fim")
            alvo = os.readlink(aqui)
            if alvo.startswith("/"):
                feito = []
            falta += [x for x in alvo.split("/") if x not in ("", ".")][::-1]
        else:
            feito.append(p)
    return feito


def _dentro(caminho):
    if "\0" in str(caminho or ""):
        raise ValueError("caminho inválido")
    try:
        partes = _resolve(caminho or "")
        if partes and (partes[0] in SISTEMA or partes[:3] == ["var", "lib", "docker"]):
            raise ValueError("esta pasta é do sistema; escolha outra")
        p = MAQUINA.joinpath(*partes)
        if not p.is_dir():
            raise ValueError(f"não achei a pasta /{'/'.join(partes)} nesta máquina")
    except PermissionError:
        raise ValueError(f"a Biblioteca não tem permissão para abrir {caminho}")
    return p


def _mesma(a, b):
    """A mesma pasta pode aparecer por dois caminhos (/arquivos e /maquina/opt/biblioteca/documentos)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _livre(p):
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return 0


def lista(caminho=""):
    p = _dentro(caminho)
    raiz = p == MAQUINA

    def serve(d):
        if d.name.startswith((".", "@", "#", "lost+found")) or raiz and d.name in SISTEMA:
            return False
        if not d.is_symlink():
            return d.is_dir()
        try:
            return bool(_dentro(f"{caminho}/{d.name}"))
        except (ValueError, OSError):
            return False
    try:
        l = sorted((d.name for d in os.scandir(p) if serve(d)), key=str.lower)
    except PermissionError:
        raise ValueError(f"a Biblioteca não tem permissão para abrir {mostra(p)}")
    return {"aqui": "/" if raiz else mostra(p), "pai": None if raiz else mostra(p.parent), "pastas": l[:500], "grava": not raiz and os.access(p, os.W_OK | os.X_OK),
            "vazia": not raiz and _serve(p) == "", "atual": _mesma(p, banco.ARQUIVOS), "livre": 0 if raiz else _livre(p), "dono": f"{os.getuid()}:{os.getgid()}"}


def cria(caminho, nome):
    p, nome = _dentro(caminho), str(nome or "").strip()
    if p == MAQUINA:
        raise ValueError("escolha uma pasta dentro da raiz do disco")
    if not nome or nome.startswith(".") or "/" in nome or "\0" in nome or len(nome.encode()) > 200:
        raise ValueError("nome de pasta inválido")
    try:
        (p / nome).mkdir()
    except FileExistsError:
        raise ValueError("já existe uma pasta com esse nome")
    except OSError as e:
        raise ValueError(f"não consegui criar a pasta ({e.strerror}). {_ajuda(p)}")
    return lista(mostra(p / nome))


def _ajuda(p):
    return f"Na máquina, libere com: sudo chown {os.getuid()}:{os.getgid()} '{mostra(p)}'. Se for pasta de NAS por SMB, o chown não vale: monte com uid={os.getuid()},gid={os.getgid()}"


def _serve(p):
    """'' se a pasta pode receber os documentos: vazia, desta biblioteca, ou uma mudança que parou no meio."""
    nomes = {n for n in os.listdir(p) if n not in ("lost+found", ".DS_Store", "@eaDir", "#recycle")}
    if not nomes:
        return ""
    for f in (banco.MARCA, MUDANDO):
        if f in nomes:
            return "" if (p / f).read_text().strip() == banco.le("marca") else "esta pasta é de outra Biblioteca"
    return "a pasta precisa estar vazia: crie uma pasta nova dentro dela"


def _sha(f):
    with open(f, "rb") as a:
        return hashlib.file_digest(a, "sha256").hexdigest()


def estado():
    return {"atual": mostra(banco.ARQUIVOS), "padrao": banco.ARQUIVOS == PADRAO, "mudando": dict(banco.mudando), "ultimo": dict(ultimo)}


def muda(caminho, apaga=False, padrao=False):
    novo = PADRAO if padrao else _dentro(caminho)
    if novo == MAQUINA:
        raise ValueError("escolha uma pasta")
    velho = banco.ARQUIVOS
    if _mesma(novo, velho):
        raise ValueError("os documentos já estão nesta pasta")
    if not padrao and _mesma(novo, PADRAO):
        novo = PADRAO
    for q in novo.parents:
        if _mesma(q, velho) or _mesma(q, PADRAO):
            raise ValueError("uma pasta não pode ficar dentro da outra")
    for q in (novo, *novo.parents):
        if _mesma(q, banco.DADOS) or _mesma(q, banco.ENTRADA):
            raise ValueError("esta pasta é usada pela própria Biblioteca; escolha outra")
    if m := banco.arquivos_ok():
        raise ValueError("não dá para mudar agora: " + m)
    if not os.access(novo, os.W_OK | os.X_OK):
        raise ValueError(f"sem permissão para gravar em {mostra(novo)}. {_ajuda(novo)}")
    if m := _serve(novo):
        raise ValueError(m)
    precisa = sum(d["tamanho"] for d in banco.q("SELECT tamanho, caminho FROM docs UNION ALL SELECT tamanho, caminho FROM cofre") if not (novo / d["caminho"]).exists())
    if _livre(novo) < precisa + (50 << 20):
        raise ValueError("não cabe: falta espaço nesta pasta")
    if not _trava.acquire(blocking=False):
        raise ValueError("já tem uma mudança em andamento")
    if not backup.trava.acquire(blocking=False):
        _trava.release()
        raise ValueError("espere o backup terminar")
    banco.mudando.update(feito=0, total=0, para=mostra(novo))      # a partir daqui não entra nem sai arquivo
    threading.Thread(target=_vai, args=(velho, novo, apaga), daemon=True).start()


def _vai(velho, novo, apaga):
    ultimo.clear()
    try:
        with fila._guarda:                                         # quem estava guardando termina primeiro
            pass
        while fila.atual:                                          # os dois terminam o que têm na mão
            time.sleep(.2)
        (novo / MUDANDO).write_text(banco.le("marca"))
        docs, faltam = banco.q("SELECT nome, sha, caminho FROM docs UNION ALL SELECT 'livro de Azkaban', sha, caminho FROM cofre"), []
        banco.mudando["total"] = len(docs)
        for d in docs:
            de, para = velho / d["caminho"], novo / d["caminho"]
            if not de.is_file():
                if not para.is_file():
                    faltam.append(d["nome"])
            elif not (para.is_file() and _sha(para) == d["sha"]):
                para.parent.mkdir(parents=True, exist_ok=True)
                tmp = para.with_name(".copiando-" + d["sha"][:16])
                try:
                    with open(de, "rb") as a, open(tmp, "wb") as b:
                        shutil.copyfileobj(a, b, 1 << 20); b.flush(); os.fsync(b.fileno())
                    if _sha(tmp) != d["sha"]:
                        raise OSError(f"\"{d['nome']}\" chegou diferente do original")
                    s = de.stat(); os.utime(tmp, (s.st_mtime, s.st_mtime))
                    os.replace(tmp, para)
                finally:
                    tmp.unlink(missing_ok=True)
            banco.mudando["feito"] += 1
        (novo / banco.MARCA).write_text(banco.le("marca"))
        (novo / MUDANDO).unlink()
        banco.grava("pasta", None if novo == PADRAO else str(novo))
        banco.ARQUIVOS = novo                                      # só troca depois de tudo copiado e conferido
        texto = f"{len(docs) - len(faltam)} documento(s) agora em {mostra(novo)}"
        if faltam:
            texto += f". {len(faltam)} já não estava(m) na pasta antiga: {', '.join(faltam[:5])}"
        if apaga:
            for d in docs:
                if (novo / d["caminho"]).is_file() and not _mesma(novo / d["caminho"], velho / d["caminho"]):
                    (velho / d["caminho"]).unlink(missing_ok=True)
            for f in [velho / banco.MARCA, *(velho / ".tmp").glob("*")]:
                f.unlink(missing_ok=True)
            for raiz, _, _ in sorted(os.walk(velho), key=lambda x: -len(x[0])):
                if raiz != str(velho):
                    try:
                        os.rmdir(raiz)
                    except OSError:
                        pass
        ultimo.update(ok=True, texto=texto + ("" if apaga else f". A cópia antiga continua em {mostra(velho)}"))
    except Exception as e:
        ultimo.update(ok=False, texto=f"Nada mudou, os documentos continuam em {mostra(velho)}. Motivo: {getattr(e, 'strerror', None) or e}")
    finally:
        banco.mudando.clear(); backup.trava.release(); _trava.release(); fila.acorda.set()
