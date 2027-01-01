"""Tira o texto dos documentos. O trabalho pesado é de programas em C/C++ (Poppler, Tesseract, catdoc), cada um com tempo limite."""
import email, email.policy, html.parser, os, pathlib, re, shutil, subprocess, tempfile, threading, zipfile
import xml.etree.ElementTree as ET

import banco

max_ocr = lambda: banco.ajustes()["ocr_paginas"]
MAX_TEXTO = 3_000_000
IMAGENS = {"png", "jpg", "jpeg", "jfif", "gif", "bmp", "tif", "tiff", "webp", "heic", "heif"}
ZIPS = {"docx", "docm", "xlsx", "xlsm", "pptx", "pptm", "odt", "ods", "odp", "epub"}


andou = lambda feito, total: None                                 # a fila põe aqui quem conta as páginas


def _roda(*cmd, tempo=120, entrada=None):
    r = subprocess.run(cmd, capture_output=True, timeout=tempo, input=entrada, env={**os.environ, "OMP_THREAD_LIMIT": "2"})
    return r.stdout.decode("utf-8", "replace")


def _ocr(imagem):
    return _roda("tesseract", str(imagem), "stdout", "-l", banco.ajustes()["ocr_idiomas"], "--psm", "3", tempo=240)


def _heic(origem, pasta):
    """Foto de iPhone → JPEG (libheif, C++)."""
    fora = pathlib.Path(pasta) / "heic.jpg"
    _roda("heif-convert", "-q", "95", str(origem), str(fora))
    return fora if fora.exists() else next(iter(sorted(pathlib.Path(pasta).glob("heic-*.jpg"))))


def _prepara(origem, destino):
    """Endireita (EXIF), tira a transparência e aumenta a imagem pequena, para o Tesseract ler melhor."""
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 120_000_000
    if _assinatura(origem) == "heic":
        origem = _heic(origem, destino)
    n = 0
    with Image.open(origem) as im:
        for i in range(min(getattr(im, "n_frames", 1) if im.format == "TIFF" else 1, max_ocr())):
            if i:
                im.seek(i)
            q = ImageOps.exif_transpose(im)
            if q.mode in ("RGBA", "LA", "P"):
                q = q.convert("RGBA"); f = Image.new("RGBA", q.size, "white"); f.alpha_composite(q); q = f
            q = q.convert("L")
            lado = max(q.size)
            if lado < 1800:
                k = min(3, 1800 / lado); q = q.resize((int(q.width * k), int(q.height * k)), Image.LANCZOS)
            elif lado > 5000:
                q.thumbnail((5000, 5000))
            q.save(pathlib.Path(destino) / f"p{i:04d}.png"); n += 1
    return n


def _pdf(arq):
    texto = _roda("pdftotext", "-layout", "-enc", "UTF-8", str(arq), "-", tempo=300)
    paginas = texto.split("\f")
    if paginas and not paginas[-1].strip():
        paginas.pop()
    info = _roda("pdfinfo", str(arq), tempo=30)
    m = re.search(r"Pages:\s+(\d+)", info)
    total = int(m[1]) if m else len(paginas)
    if not total:
        raise ValueError("PDF com senha ou danificado: não consegui abrir")
    paginas += [""] * (total - len(paginas))
    vazias = [i for i, p in enumerate(paginas) if len(re.sub(r"\W", "", p)) < 30]
    ocr = 0
    ler = vazias[:max_ocr()]
    for k, i in enumerate(ler):
        andou(k + 1, len(ler))
        with tempfile.TemporaryDirectory() as t:
            _roda("pdftoppm", "-r", "300", "-gray", "-png", "-f", str(i + 1), "-l", str(i + 1), "-scale-to", "4200", str(arq), f"{t}/p")
            for f in sorted(pathlib.Path(t).glob("*.png")):
                lido = _ocr(f)
                if len(lido.strip()) > len(paginas[i].strip()):
                    paginas[i] = lido; ocr += 1
    nota = "texto do PDF" if not ocr else "OCR" if ocr == total else f"texto do PDF, OCR em {ocr} página(s)"
    if len(vazias) > max_ocr():
        nota += f" (só as primeiras {max_ocr()} digitalizadas)"
    return "\n\f\n".join(paginas), total, nota


def _xml(z, nome):
    i = z.getinfo(nome)
    if i.file_size > 80_000_000:
        raise ValueError("arquivo interno grande demais")
    return ET.fromstring(z.read(nome))


_sem = lambda t: t.rsplit("}", 1)[-1]


def _paragrafos(raiz, quebra=("p", "h", "tr"), texto=("t",)):
    out = []

    def anda(n):
        tag = _sem(n.tag) if isinstance(n.tag, str) else ""
        if tag in texto or texto == ("*",):
            out.append(n.text or "")
        if tag in ("tab", "tc", "table-cell"):
            out.append("\t")
        for f in n:
            anda(f)
            if texto == ("*",) and f.tail:
                out.append(f.tail)
        if tag in quebra or tag == "br":
            out.append("\n")
    anda(raiz)
    return "".join(out)


def _zipado(arq, ext):
    with zipfile.ZipFile(arq) as z:
        nomes = z.namelist()
        if sum(i.file_size for i in z.infolist()) > 1_500_000_000:
            raise ValueError("arquivo compactado grande demais por dentro")
        natural = lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)]
        if ext.startswith("doc"):
            partes = ["word/document.xml"] + sorted(n for n in nomes if re.match(r"word/(header|footer|footnotes)\d*\.xml", n))
            return "\n".join(_paragrafos(_xml(z, n)) for n in partes if n in nomes), None
        if ext.startswith("ppt"):
            s = sorted((n for n in nomes if re.match(r"ppt/slides/slide\d+\.xml", n)), key=natural)
            return "\n\f\n".join(_paragrafos(_xml(z, n)) for n in s), len(s)
        if ext.startswith("xls"):
            comp = []
            if "xl/sharedStrings.xml" in nomes:
                comp = ["".join(t.text or "" for t in si.iter() if _sem(t.tag) == "t") for si in _xml(z, "xl/sharedStrings.xml")]
            abas = [f.get("name") for f in _xml(z, "xl/workbook.xml").iter() if _sem(f.tag) == "sheet"] if "xl/workbook.xml" in nomes else []
            out = []
            for k, n in enumerate(sorted((n for n in nomes if re.match(r"xl/worksheets/sheet\d+\.xml", n)), key=natural)):
                out.append(f"[{abas[k] if k < len(abas) else n}]")
                for lin in _xml(z, n).iter():
                    if _sem(lin.tag) != "row":
                        continue
                    cel = []
                    for c in lin:
                        v = next((f.text for f in c.iter() if _sem(f.tag) in ("v", "t")), None)
                        cel.append(comp[int(v)] if c.get("t") == "s" and v and v.isdigit() and int(v) < len(comp) else v or "")
                    out.append("\t".join(cel))
            return "\n".join(out), len(abas) or None
        if ext.startswith("od"):
            return _paragrafos(_xml(z, "content.xml"), quebra=("p", "h", "table-row"), texto=("*",)), None
        s = sorted((n for n in nomes if n.lower().endswith((".xhtml", ".html", ".htm"))), key=natural)          # epub
        return "\n".join(_html(z.read(n).decode("utf-8", "replace")) for n in s[:400]), None


class _H(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.o, self.fora = [], 0

    def handle_starttag(self, t, a):
        self.fora += t in ("script", "style")
        if t in ("p", "br", "div", "tr", "li", "h1", "h2", "h3", "h4", "td", "th"):
            self.o.append("\t" if t in ("td", "th") else "\n")

    def handle_endtag(self, t):
        self.fora = max(0, self.fora - (t in ("script", "style")))

    def handle_data(self, d):
        if not self.fora:
            self.o.append(d)


def _html(s):
    h = _H(); h.feed(s); return re.sub(r"\n\s*\n+", "\n\n", "".join(h.o))


def _texto(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    if b"\0" in b[:8000]:
        return None
    for c in ("utf-8-sig", "cp1252"):
        try:
            return b.decode(c)
        except UnicodeDecodeError:
            pass
    return b.decode("latin-1")


def _assinatura(arq, nome=""):
    with open(arq, "rb") as f:
        b = f.read(1024)
    for a, e in ((b"%PDF", "pdf"), (b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF8", "gif"), (b"II*\0", "tif"), (b"MM\0*", "tif"), (b"{\\rtf", "rtf"),
                 (b"\xd0\xcf\x11\xe0", "ole"), (b"PK\x03\x04", "zip")):
        if b.startswith(a):
            return e
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    if b[4:8] == b"ftyp" and b[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"hevc"):
        return "heic"
    # PDF que não começa por %PDF: os assinados e os de alguns sistemas trazem algo antes. Vale se o leitor de PDF conta as páginas.
    if (b"%PDF-" in b or nome.lower().endswith(".pdf")) and not b.startswith((b"MZ", b"\x7fELF", b"#!", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")):
        try:
            return "pdf" if paginas_pdf(arq) else ""
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


AUDIO = {"mp3": "audio/mpeg", "m4a": "audio/mp4", "aac": "audio/aac", "wav": "audio/wav", "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg", "flac": "audio/flac", "wma": "audio/x-ms-wma", "amr": "audio/amr",
         "aif": "audio/aiff", "aiff": "audio/aiff", "mid": "audio/midi", "midi": "audio/midi", "mp2": "audio/mpeg"}
VIDEO = {"mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/quicktime", "webm": "video/webm", "mkv": "video/x-matroska", "avi": "video/x-msvideo", "wmv": "video/x-ms-wmv", "mpg": "video/mpeg", "mpeg": "video/mpeg",
         "3gp": "video/3gpp", "ogv": "video/ogg", "flv": "video/x-flv", "ts": "video/mp2t", "mts": "video/mp2t", "m2ts": "video/mp2t"}
MODELOS = {"dotx": "docx", "dotm": "docx", "xltx": "xlsx", "xltm": "xlsx", "potx": "pptx", "ppsx": "pptx", "ppsm": "pptx", "ott": "odt", "ots": "ods", "otp": "odp", "odg": "odp"}
PROGRAMA = re.compile(r"\.(exe|dll|scr|com|msi|sys|cpl|jar|apk|so|dylib|vbs|lnk|hta)$", re.I)


def _midia(b, ext):
    """Pelo conteúdo, não pelo nome: um programa chamado filme.mp4 não passa."""
    if b[:3] == b"ID3" or b[:4] in (b"fLaC", b"OggS", b"MThd", b"\x1aE\xdf\xa3", b"\x30\x26\xb2\x75", b"FLV\x01", b"\0\0\x01\xba", b"\0\0\x01\xb3") or b[:5] == b"#!AMR":
        return True
    if b[:4] == b"RIFF" and b[8:12] in (b"WAVE", b"AVI ") or b[:4] == b"FORM" and b[8:12] in (b"AIFF", b"AIFC"):
        return True
    if b[4:8] in (b"ftyp", b"moov", b"wide", b"mdat") and ext in (*AUDIO, *VIDEO):
        return True
    if ext in ("mp3", "mp2", "aac") and len(b) > 1 and b[0] == 0xFF and b[1] & 0xE0 == 0xE0:
        return True
    return ext in ("ts", "mts", "m2ts") and any(len(b) > k + 376 and b[k] == b[k + p] == b[k + 2 * p] == 0x47 for k, p in ((0, 188), (4, 192)))


def tipo(arq, nome):
    """("documento" | "midia" | "suspeito", explicação). Suspeito = binário que não é documento, imagem, áudio nem vídeo conhecido."""
    ext, real = pathlib.PurePath(nome).suffix.lower().lstrip("."), _assinatura(arq, nome)
    with open(arq, "rb") as f:
        b = f.read(65536)
    if real == "zip":
        try:
            with zipfile.ZipFile(arq) as z:
                dentro = [n for n in z.namelist() if PROGRAMA.search(n)]
        except (zipfile.BadZipFile, OSError):
            return "suspeito", "arquivo compactado danificado"
        if ext in ZIPS or ext in MODELOS:
            return "documento", ""
        if ext != "zip":
            return "suspeito", f"pacote .{ext or '(sem extensão)'}: pode ser um programa"
        return ("suspeito", f"zip com programa dentro ({dentro[0][:80]})") if dentro else ("documento", "")
    if real == "ole":
        return ("documento", "") if ext in ("doc", "xls", "ppt", "dot", "pps") else ("suspeito", "formato antigo da Microsoft que não é documento do Office")
    if real:
        return "documento", ""
    if _midia(b, ext):
        return "midia", ""
    for a, o in ((b"MZ", "programa do Windows"), (b"\x7fELF", "programa do Linux"), (b"\xcf\xfa\xed\xfe", "programa do Mac"), (b"\xca\xfe\xba\xbe", "programa do Mac ou Java"), (b"Rar!", "arquivo RAR: não abro para conferir"),
                 (b"7z\xbc\xaf", "arquivo 7z: não abro para conferir"), (b"\x1f\x8b", "arquivo gzip: não abro para conferir"), (b"SQLite format 3", "banco de dados SQLite")):
        if b.startswith(a) and (a != b"MZ" or b"\0" in b):
            return "suspeito", o
    if ext in IMAGENS and b[:2] == b"BM":
        return "documento", ""
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "documento", ""
    if b"\0" in b or sum(c < 32 and c not in (7, 8, 9, 10, 12, 13, 27) for c in b) > len(b) * .05:
        return "suspeito", "binário sem formato conhecido" + (f", com nome de .{ext}" if ext else "")
    return "documento", ""


def le(arq, nome):
    """(texto, páginas ou None, como foi lido). Formato sem texto devolve ('', None, motivo)."""
    ext, real = pathlib.PurePath(nome).suffix.lower().lstrip("."), _assinatura(arq, nome)
    ext = MODELOS.get(ext, ext)
    try:
        if real == "pdf":
            t, p, nota = _pdf(arq)
        elif real in IMAGENS or ext in IMAGENS:
            with tempfile.TemporaryDirectory() as d:
                p = _prepara(arq, d)
                t, nota = "\n\f\n".join(_ocr(f) for f in sorted(pathlib.Path(d).glob("*.png"))), "OCR"
        elif real == "zip" and ext in ZIPS:
            t, p = _zipado(arq, ext); nota = "texto do arquivo"
        elif real == "zip":
            with zipfile.ZipFile(arq) as z:
                t, p, nota = "\n".join(z.namelist()[:5000]), None, "lista dos arquivos de dentro"
        elif real == "ole" and ext in ("doc", "xls", "ppt", "dot", "pps"):
            cmd = {"xls": "xls2csv", "ppt": "catppt", "pps": "catppt"}.get(ext, "catdoc")
            t, p, nota = _roda(cmd, "-d", "utf-8", str(arq)), None, "texto do arquivo"
        elif real == "rtf":
            t, p, nota = re.sub(r"(?m)^###.*$", "", _html(_roda("unrtf", "--html", str(arq)))), None, "texto do arquivo"
        elif ext == "eml":
            with open(arq, "rb") as f:
                m = email.message_from_binary_file(f, policy=email.policy.default)
            c = m.get_body(preferencelist=("plain", "html"))
            corpo = c.get_content() if c else ""
            t = "\n".join(f"{k}: {m[k]}" for k in ("From", "To", "Date", "Subject") if m[k]) + "\n\n" + (_html(corpo) if c and c.get_content_type() == "text/html" else corpo)
            anexos = [a.get_filename() for a in m.iter_attachments() if a.get_filename()]
            t, p, nota = t + ("\n\nAnexos: " + ", ".join(anexos) if anexos else ""), None, "texto do e-mail"
        else:
            with open(arq, "rb") as f:
                t = _texto(f.read(12_000_000))
            p, nota = None, "texto do arquivo"
            if t is None:
                return "", None, "formato sem texto: guardado e classificado só pelo nome"
            if ext in ("html", "htm", "xhtml", "mht"):
                t = _html(t)
    except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError, StopIteration, subprocess.TimeoutExpired) as e:
        return "", None, f"não consegui ler ({type(e).__name__}): guardado e classificado só pelo nome"
    t = re.sub(r"[^\S\n\t\f]+$", "", t.replace("\r\n", "\n").replace("\0", ""), flags=re.M)
    t = re.sub(r"\n{4,}", "\n\n\n", t).strip()
    return t[:MAX_TEXTO], p, nota if t else "não achei texto (foto sem escrita ou letra que o OCR não lê)"


_desenha = threading.Semaphore(2)


def paginas_pdf(arq):
    m = re.search(r"Pages:\s+(\d+)", _roda("pdfinfo", str(arq), tempo=30))
    return int(m[1]) if m else 0


def desenha(arq, n, onde=None):
    with _desenha, tempfile.TemporaryDirectory(dir=onde) as t:
        _roda("pdftoppm", "-jpeg", "-jpegopt", "quality=85", "-f", str(n), "-l", str(n), "-scale-to-x", "1400", "-scale-to-y", "-1", str(arq), f"{t}/p", tempo=60)
        feito = next(iter(pathlib.Path(t).glob("*.jpg")), None)
        if not feito:
            raise ValueError("não consegui desenhar esta página")
        return feito.read_bytes()


def pagina_pdf(arq, sha, n):
    """Uma página do PDF como JPEG, desenhada aqui (Poppler): não depende do visualizador do navegador. Fica guardada para a próxima vez."""
    pasta = banco.DADOS / "previas"
    f = pasta / f"{sha}-{n}.jpg"
    if f.exists():
        os.utime(f)
        return f.read_bytes()
    b = desenha(arq, n)
    pasta.mkdir(exist_ok=True)
    tmp = pasta / f".{os.urandom(6).hex()}"
    tmp.write_bytes(b); os.replace(tmp, f)
    return b


def limpa_previas(sha=None):
    """Some com as de um documento apagado, ou deixa só as 600 usadas por último."""
    pasta = banco.DADOS / "previas"
    fs = list(pasta.glob(f"{sha}-*")) if sha else sorted((f for f in pasta.glob("*") if not f.name.startswith(".")), key=lambda f: -f.stat().st_mtime)[600:]
    for f in fs:
        f.unlink(missing_ok=True)


def previa(arq, onde=None):
    """JPEG para mostrar no navegador o que ele não abre sozinho (HEIC, TIFF, BMP)."""
    import io
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 120_000_000
    with tempfile.TemporaryDirectory(dir=onde) as t:
        with Image.open(_heic(arq, t) if _assinatura(arq) == "heic" else arq) as im:
            im = ImageOps.exif_transpose(im).convert("RGB"); im.thumbnail((2000, 2000))
            b = io.BytesIO(); im.save(b, "JPEG", quality=85); return b.getvalue()


def faltando():
    return [p for p in ("pdftotext", "pdftoppm", "tesseract", "catdoc", "unrtf", "heif-convert", "soffice", "restic", "rclone") if not shutil.which(p)]
