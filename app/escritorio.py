"""Pré-visualização de Word, Excel e parecidos, com o LibreOffice sem tela.
Documento vira PDF (e daí imagens, como os outros PDFs). Planilha vira tabela, com cada célula como o Excel mostra. O original não é tocado."""
import csv, json, os, pathlib, signal, subprocess, tempfile, threading
import banco, leitura

DOCUMENTOS = {"docx", "docm", "dotx", "dotm", "doc", "dot", "rtf", "odt", "ott", "pptx", "pptm", "potx", "ppsx", "ppsm", "ppt", "pps", "odp", "otp", "odg"}
PLANILHAS = {"xlsx", "xlsm", "xltx", "xltm", "xls", "ods", "ots"}
MAX_LINHAS, MAX_COLUNAS, MAX_ABAS = 1000, 60, 40
_um = threading.Lock()                                            # o LibreOffice pesa: um por vez
# arquivo de fora: sem macro e sem buscar imagem ou vínculo em outro lugar
SEGURO = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Calc/Content/Update"><prop oor:name="Link" oor:op="fuse"><value>2</value></prop></item>
<item oor:path="/org.openoffice.Setup/L10N"><prop oor:name="ooSetupSystemLocale" oor:op="fuse"><value>pt-BR</value></prop></item>
</oor:items>"""


class NaoDeu(ValueError):
    pass


OUTROS = {"pdf", "zip", "eml", "epub", *leitura.IMAGENS, *leitura.AUDIO, *leitura.VIDEO}


def previa_de(ext):
    return "paginas" if ext in DOCUMENTOS else "planilha" if ext in PLANILHAS else "" if ext in OUTROS else "texto"


def texto_puro(arq, ate=600_000):
    """O arquivo como ele é no disco, sem esperar a fila: código, script, configuração, log, txt."""
    with open(arq, "rb") as f:
        b = f.read(ate)
    t = leitura._texto(b)
    if t is None:
        raise NaoDeu("este arquivo não é de texto")
    return {"texto": t.replace("\r\n", "\n").replace("\r", "\n"), "cortou": os.path.getsize(arq) > ate}


def _converte(arq, ext, para, t):
    t = pathlib.Path(t)
    (t / "perfil" / "user").mkdir(parents=True); (t / "perfil" / "user" / "registrymodifications.xcu").write_text(SEGURO)
    (t / "fora").mkdir()
    entra = t / f"previa.{ext}"
    entra.symlink_to(arq)
    p = subprocess.Popen(["soffice", "--headless", "--norestore", "--nolockcheck", f"-env:UserInstallation=file://{t}/perfil", "--convert-to", para, "--outdir", str(t / "fora"), str(entra)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env={**os.environ, "HOME": str(t), "TMPDIR": str(t)})
    try:
        p.wait(timeout=150)
    except subprocess.TimeoutExpired:
        raise NaoDeu("demorou demais para abrir")
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)                      # o soffice deixa um filho trabalhando
        except ProcessLookupError:
            pass
        p.wait()
    fs = sorted((t / "fora").iterdir(), key=lambda f: f.stat().st_mtime_ns)
    if not fs:
        raise NaoDeu("não consegui abrir: pode ter senha ou estar danificado")
    return fs


def _guardado(sha, fim, faz):
    f = banco.DADOS / "previas" / f"{sha}-{fim}"
    if not f.exists():
        with _um:
            if not f.exists():
                f.parent.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory() as t:
                    b = faz(t)
                tmp = f.parent / f".{os.urandom(6).hex()}"
                tmp.write_bytes(b); os.replace(tmp, f)
    os.utime(f)
    return f


def pdf(arq, ext, sha):
    return _guardado(sha, "doc.pdf", lambda t: _converte(arq, ext, "pdf", t)[0].read_bytes())


def _tabela(arq, ext, t):
    # 44 = vírgula, 34 = aspas, 76 = UTF-8, "true" = como aparece na tela (datas, R$, %), -1 = todas as abas
    abas = []
    for f in _converte(arq, ext, "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,false,true,false,false,-1", t)[:MAX_ABAS]:
        linhas, cortou = [], False
        with open(f, encoding="utf-8", newline="") as a:
            for l in csv.reader(a):
                if len(linhas) >= MAX_LINHAS:
                    cortou = True; break
                cortou |= len(l) > MAX_COLUNAS
                linhas.append([c[:500] for c in l[:MAX_COLUNAS]])
        while linhas and not any(linhas[-1]):
            linhas.pop()
        larg = max((max((k + 1 for k, c in enumerate(l) if c), default=0) for l in linhas), default=0)
        abas.append({"nome": f.stem.removeprefix("previa-") or "Planilha", "linhas": [l[:larg] for l in linhas], "cortou": cortou})
    return json.dumps({"abas": abas, "max": MAX_LINHAS}, ensure_ascii=False).encode()


def planilha(arq, ext, sha):
    return json.loads(_guardado(sha, "tabela.json", lambda t: _tabela(arq, ext, t)).read_bytes())
