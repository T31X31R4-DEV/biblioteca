"""Backup no Google Drive: restic (compacta, criptografa e só manda o que mudou) por cima do rclone (fala com o Google).
O Google recebe só blocos cifrados (AES-256): nem os nomes dos arquivos aparecem."""
import hashlib, json, os, pathlib, random, re, secrets, shutil, sqlite3, subprocess, tempfile, threading, time, traceback, urllib.error, urllib.parse, urllib.request
import banco

PASTA = "Biblioteca-backup"
ESCOPO = "https://www.googleapis.com/auth/drive.file"               # só enxerga o que a própria Biblioteca criou no Drive
G_CODIGO = os.environ.get("G_CODIGO", "https://oauth2.googleapis.com/device/code")
G_TOKEN = os.environ.get("G_TOKEN", "https://oauth2.googleapis.com/token")
trava = threading.Lock()
agora = {"fazendo": "", "google": None}


def config():
    return {"ligado": False, "hora": "03:30", "senha": "", "senha_guardada": False, "client_id": "", "client_secret": "", "conectado": False, "historico": [], "teste": None, **(banco.le("backup") or {})}


def muda(**k):
    c = {**config(), **k}; banco.grava("backup", c); return c


def senha():
    c = config()
    if not c["senha"]:
        abc = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
        c = muda(senha="-".join("".join(secrets.choice(abc) for _ in range(5)) for _ in range(6)))
    return c["senha"]


# ------------------------------------------------ Google: a pessoa digita um código em google.com/device
def _google(url, **d):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=urllib.parse.urlencode(d).encode()), timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except ValueError:
            return {"error": f"HTTP {e.code}"}


ERROS = {"invalid_client": "o Google não reconheceu o ID ou a chave do cliente. O tipo do cliente precisa ser \"TVs e dispositivos de entrada limitada\".",
         "access_denied": "o acesso foi recusado na tela do Google", "expired_token": "o código venceu; peça outro", "admin_policy_enforced": "o administrador do Google Workspace bloqueou este acesso",
         "invalid_scope": "o projeto não tem a API do Google Drive ligada"}


def google_inicia(cid, seg):
    r = _google(G_CODIGO, client_id=cid, scope=ESCOPO)
    if "device_code" not in r:
        raise ValueError(ERROS.get(r.get("error"), f"o Google respondeu: {r.get('error_description') or r.get('error')}"))
    g = {"codigo": r["user_code"], "endereco": r.get("verification_url") or r.get("verification_uri"), "vence": time.time() + int(r.get("expires_in", 1800)), "erro": "", "id": secrets.token_hex(4)}
    agora["google"] = g
    threading.Thread(target=_google_espera, args=(g, cid, seg, r["device_code"], int(r.get("interval", 5))), daemon=True).start()
    return g


def _google_espera(g, cid, seg, dispositivo, passo):
    while time.time() < g["vence"] and agora["google"] is g:
        time.sleep(passo)
        try:
            r = _google(G_TOKEN, client_id=cid, client_secret=seg, device_code=dispositivo, grant_type="urn:ietf:params:oauth:grant-type:device_code")
        except OSError:
            continue
        if r.get("access_token"):
            venc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + int(r.get("expires_in", 3600))))
            f = banco.DADOS / "rclone.conf"
            novo = f.with_suffix(".novo")
            novo.touch(mode=0o600)
            novo.write_text("[gdrive]\ntype = drive\nscope = drive.file\nclient_id = %s\nclient_secret = %s\ntoken = %s\n" % (cid, seg, json.dumps(
                {"access_token": r["access_token"], "token_type": "Bearer", "refresh_token": r["refresh_token"], "expiry": venc})))
            os.replace(novo, f)
            muda(client_id=cid, client_secret=seg, conectado=True)
            agora["google"] = None
            return
        e = r.get("error")
        if e == "slow_down":
            passo += 5
        elif e != "authorization_pending":
            g["erro"] = ERROS.get(e, f"o Google respondeu: {e}"); return
    g["erro"] = g["erro"] or "o código venceu; peça outro"


# ------------------------------------------------ restic
def _amb():
    return {**os.environ, "RESTIC_PASSWORD": senha(), "RESTIC_REPOSITORY": os.environ.get("BACKUP_DESTINO") or f"rclone:gdrive:{PASTA}", "RCLONE_CONFIG": str(banco.DADOS / "rclone.conf"),
            "RESTIC_CACHE_DIR": str(banco.DADOS / "cache"), "RESTIC_COMPRESSION": "max", "RESTIC_PROGRESS_FPS": "0.01", "HOME": str(banco.DADOS)}


class Falha(RuntimeError):
    pass


def _erro(r):
    t = (r.stderr.decode("utf-8", "replace") if isinstance(r.stderr, bytes) else r.stderr or "").strip()
    if "invalid_grant" in t:
        return "o Google cancelou o acesso: conecte de novo. Se isso acontece toda semana, o projeto está \"Em teste\" no Google: publique o app."
    if "storageQuotaExceeded" in t or "quota has been exceeded" in t:
        return "o Google Drive está cheio"
    if "wrong password" in t:
        return "a senha não é a deste backup"
    uteis = [l for l in t.splitlines() if l.strip() and not l.startswith("rclone:") or "ERROR" in l]
    return " ".join(uteis[-3:])[-400:] or f"o restic terminou com o código {r.returncode}"


def restic(*a, ok=(0,), tempo=None, saida=subprocess.PIPE):
    r = subprocess.run(["restic", *a], env=_amb(), stdout=saida, stderr=subprocess.PIPE, timeout=tempo)
    if r.returncode not in ok:
        raise Falha(_erro(r))
    return r


def pasta_da_copia(c):
    """Onde os documentos estavam quando aquela cópia foi feita (a pasta pode ter mudado depois)."""
    r = c.execute("SELECT valor FROM config WHERE chave='pasta'").fetchone()
    return (json.loads(r[0]) if r else None) or os.environ.get("ARQUIVOS", "/arquivos")


def copia_banco(alvo):
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.unlink(missing_ok=True)
    d = sqlite3.connect(alvo)
    try:
        banco.con().backup(d)
        d.execute("DELETE FROM sessoes"); d.commit()
    finally:
        d.close()


def pronto():
    c = config()
    if not (c["conectado"] or os.environ.get("BACKUP_DESTINO")):
        return "conecte o Google Drive primeiro"
    if not c["senha_guardada"]:
        return "guarde a senha do backup primeiro"
    return banco.arquivos_ok()


def _anota(tipo, ok, texto, **k):
    c = config()
    e = {"q": time.time(), "tipo": tipo, "ok": ok, "texto": texto, **k}
    muda(historico=[e, *c["historico"]][:40], **({"teste": e} if tipo == "teste" else {}))
    return e


def faz():
    if not trava.acquire(blocking=False):
        raise Falha("já tem um backup em andamento")
    ini = time.time()
    try:
        agora["fazendo"] = "preparando"
        if m := pronto():
            raise Falha(m)
        r = restic("cat", "config", ok=(0, 10), tempo=300)
        if r.returncode == 10:                                    # 10 = o repositório não existe (outra falha não cria um novo)
            restic("init", tempo=300)
        restic("unlock", tempo=300)
        copia_banco(banco.DADOS / "copia" / "biblioteca.db")
        agora["fazendo"] = "enviando"
        r = restic("backup", "--json", "--host", "biblioteca", "--exclude", str(banco.ARQUIVOS / ".tmp"), str(banco.ARQUIVOS), str(banco.DADOS / "copia"), ok=(0, 3))
        s = next((j for l in reversed(r.stdout.decode().splitlines()) if (j := json.loads(l)).get("message_type") == "summary"), {})
        if r.returncode == 3:
            raise Falha("alguns arquivos não puderam ser lidos: " + _erro(r))
        agora["fazendo"] = "arrumando as cópias antigas"
        restic("forget", "--host", "biblioteca", "--group-by", "host", "--keep-daily", "7", "--keep-weekly", "5", "--keep-monthly", "12", "--keep-yearly", "5", "--prune")
        return _anota("backup", True, f"{s.get('files_new', 0)} arquivo(s) novo(s)", enviados=s.get("data_added_packed", s.get("data_added", 0)), total=s.get("total_bytes_processed", 0), segundos=round(time.time() - ini))
    except Exception as e:
        _anota("backup", False, str(e)[:500])
        raise
    finally:
        agora["fazendo"] = ""; trava.release()


def testa(n=5):
    """Baixa do backup o banco e alguns documentos, e confere cada um pelo SHA-256. É o que prova que dá para restaurar."""
    if not trava.acquire(blocking=False):
        raise Falha("espere o backup terminar")
    try:
        agora["fazendo"] = "testando a restauração"
        with tempfile.TemporaryDirectory(dir=banco.DADOS) as t:
            db = pathlib.Path(t) / "b.db"
            with open(db, "wb") as f:
                restic("dump", "--host", "biblioteca", "latest", str(banco.DADOS / "copia" / "biblioteca.db"), saida=f)
            c = sqlite3.connect(db)
            try:
                if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise Falha("o banco que veio do backup está com defeito")
                docs, pasta = c.execute("SELECT nome, sha, caminho FROM docs").fetchall(), pasta_da_copia(c)
            finally:
                c.close()
            for nome, sha, cam in random.sample(docs, min(n, len(docs))):
                with open(pathlib.Path(t) / "a", "wb+") as f:
                    restic("dump", "--host", "biblioteca", "latest", f"{pasta}/{cam}", saida=f)
                    f.seek(0)
                    if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                        raise Falha(f"\"{nome}\" voltou diferente do original")
        return _anota("teste", True, f"banco e {min(n, len(docs))} documento(s) sorteado(s) voltaram iguais")
    except Exception as e:
        _anota("teste", False, str(e)[:500])
        raise
    finally:
        agora["fazendo"] = ""; trava.release()


def em_segundo_plano(f):
    def vai():
        try:
            f()
        except Exception as e:
            print("backup:", e, flush=True)
    threading.Thread(target=vai, daemon=True).start()


def kit():
    c = config()
    return f"""KIT DE RECUPERAÇÃO DA BIBLIOTECA ({time.strftime('%d/%m/%Y')})

Guarde FORA desta máquina e fora do Google Drive do backup (gerenciador de senhas ou papel).
Sem a senha abaixo ninguém abre o backup: nem você, nem o Google, nem eu.

Senha do backup:        {senha()}
ID do cliente Google:   {c['client_id'] or '(ainda não conectado)'}
Chave do cliente:       {c['client_secret'] or '-'}
Pasta no Google Drive:  {PASTA}

Para restaurar numa máquina nova, na pasta da Biblioteca:
  docker compose build
  docker compose run --rm biblioteca python3 /app/restaurar.py
Ele pede os dados acima e traz tudo de volta.
O backup é um repositório restic comum: também abre com restic + rclone, sem a Biblioteca.
"""


def agenda():
    while True:
        time.sleep(30)
        try:
            c = config()
            if not c["ligado"] or pronto() or agora["fazendo"]:
                continue
            h, m = map(int, c["hora"].split(":"))
            t = time.localtime()
            alvo = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, m, 0, 0, 0, -1))
            if alvo > time.time():
                alvo -= 86400
            b = [e for e in c["historico"] if e["tipo"] == "backup"]
            certo = next((e["q"] for e in b if e["ok"]), 0)
            if certo < alvo and (not b or b[0]["ok"] or time.time() - b[0]["q"] > 3600):      # falhou: tenta de novo em 1 h
                faz()
                if not c["teste"] or time.time() - c["teste"]["q"] > 7 * 86400:
                    testa()
        except Exception as e:
            print("backup:", e, flush=True)
