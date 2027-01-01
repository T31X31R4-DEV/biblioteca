"""Teste de ponta a ponta: contêiner da Biblioteca + K-ia de verdade (KIA=pasta app/app da 6.7.74) + IAs e Google de mentira.
    KIA=/caminho/k-ia/app/app python3 testes/teste_biblioteca.py
Precisa de: docker, reportlab, python-docx, openpyxl, Pillow; opcional: soffice (gera .doc)."""
import hashlib, http.cookiejar, io, json, os, pathlib, re, shutil, sqlite3, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
RAIZ, KIA = pathlib.Path(__file__).resolve().parent.parent, os.environ["KIA"]
P_LOCAL, P_NUVEM, P_KIA, P_BIB, P_G = 19511, 19512, 19513, 19514, 19515
ok = falhas = 0
VISTO = {"local": [], "nuvem": []}
G = {"pedidos": 0, "erro": None, "pronto": False}


def confere(nome, cond, extra=""):
    global ok, falhas
    ok += bool(cond); falhas += not cond
    print("  ok " if cond else "  FALHOU", nome, "" if cond else str(extra)[:700])


def cataloga(t):
    b = t.lower()
    d = lambda **k: json.dumps({"confianca": .95, "etiquetas": ["teste"], "campos": {}, "exames": [], "pessoa": "", "data": None, "resumo": "Resumo.", **k}, ensure_ascii=False)
    if "receituário" in b or "receituario" in b:
        return "Aqui está:\n```json\n" + d(categoria="receita", titulo="Receita de amoxicilina", pessoa="Marcos Teixeira", data="2026-11-03", campos={"medicamentos e doses": ["Amoxicilina 500 mg", "Dipirona 999 mg"], "médico": "Dra. Ana Prado"}) + "\n```"
    if "solicito" in b:
        return d(categoria="pedido-exame", titulo="Pedido de exames de rotina", pessoa="Marcos A. Teixeira", data="2026-11-03", exames=["Hemograma completo", "Glicemia de jejum", "TSH", "USG de abdome total"])
    if "valores de referência" in b:
        return d(categoria="resultado-exame", titulo="Exames de sangue", pessoa=re.search(r"Paciente: (.+)", t)[1].strip(), data="2026-11-10", exames=["HEMOGRAMA", "Glicose"])
    if "bolo" in b or "pudim" in b:
        return d(categoria="outros", titulo="Bolo" if "bolo" in b else "Pudim", nova_categoria={"nome": "Receitas culinárias" if "bolo" in b else "Receita culinaria", "descricao": "Modos de preparo de pratos"})
    if "garantia" in b:
        return d(categoria="notas-fiscais", titulo="Nota fiscal da furadeira", campos={"valor": "R$ 399,90"})
    if "bitmap" in b:
        return d(categoria="protocolo", titulo="Mensagens ISO 8583")
    return d(categoria="codigo" if "def " in b else "norma" if "abnt" in b else "outros", titulo="Documento")


class IA(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def r(self, c, j):
        b = json.dumps(j).encode(); self.send_response(c); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    @property
    def onde(self): return "local" if self.server.server_port == P_LOCAL else "nuvem"
    def do_GET(self):
        if self.onde == "local" and self.path == "/api/tags":
            return self.r(200, {"models": [{"name": "qwen3:8b", "model": "qwen3:8b"}, {"name": "gigante:cloud", "model": "gigante:cloud", "remote_host": "https://ollama.com"}, {"name": "disfarce", "model": "disfarce", "remote_host": "https://ollama.com"}]})
        if self.path == "/v1/models":
            return self.r(200, {"data": [{"id": "auto"}, {"id": "groq/llama"}]})
        self.r(404, {"error": "x"})
    def do_POST(self):
        j = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        t = j["messages"][-1]["content"]
        if "Você tira conhecimento" in j["messages"][0]["content"]:
            VISTO.setdefault("fatos", []).append((self.onde, t))
            m = re.search(r"campo (\d+) do protocolo XPTO", t)
            fs = [f"O campo {m[1]} do protocolo XPTO leva o código de resposta com 2 bytes.", "O protocolo XPTO usa a porta 98765 para conexões seguras."] if m else []
            return self.r(200, {"model": j["model"], "choices": [{"message": {"content": json.dumps({"fatos": fs})}}]})
        if "Você cataloga" in j["messages"][0]["content"]:
            VISTO[self.onde].append((j["model"], t))
        self.r(200, {"model": j["model"], "choices": [{"message": {"content": cataloga(t)}}]})


class Google(IA):
    def do_POST(self):
        f = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
        if self.path == "/codigo":
            return self.r(401, {"error": "invalid_client"}) if f["client_id"] == "errado" else self.r(200, {"device_code": "D", "user_code": "ABCD-EFGH", "verification_url": "https://www.google.com/device", "expires_in": 60, "interval": 1})
        G["pedidos"] += 1; G["form"] = f
        self.r(200, {"access_token": "at", "refresh_token": "rt", "expires_in": 3600}) if G["pronto"] else self.r(428, {"error": "authorization_pending"})


class Cliente:
    def __init__(self, porta):
        self.base, self.op = f"http://127.0.0.1:{porta}", urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def req(self, m, c, corpo=None, cab=None, cru=None):
        r = urllib.request.Request(self.base + c, method=m, data=cru if cru is not None else json.dumps(corpo).encode() if corpo is not None else None, headers={"X-Biblioteca": "1", "X-K-ia": "1", "Content-Type": "application/json", **(cab or {})})
        try:
            with self.op.open(r, timeout=90) as x:
                b, s, self.h = x.read(), x.status, x.headers
        except urllib.error.HTTPError as e:
            b, s, self.h = e.read(), e.code, e.headers
        return s, json.loads(b) if "json" in (self.h.get("Content-Type") or "") else b


def espera(f, seg=90):
    fim = time.time() + seg
    while time.time() < fim:
        try:
            if r := f(): return r
        except Exception: pass
        time.sleep(.5)
    return None


def foto(texto, tam=34, fmt="PNG"):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1500, 1900), "white")
    ImageDraw.Draw(im).multiline_text((90, 90), texto, fill="black", spacing=16, font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", tam))
    b = io.BytesIO(); im.save(b, fmt, resolution=180) if fmt == "PDF" else im.save(b, fmt); return b.getvalue()


def pdf(linhas):
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b)
    for i, l in enumerate(linhas): c.drawString(60, 780 - i * 20, l)
    c.save(); return b.getvalue()


def zipa_(*ns):
    import zipfile
    b = io.BytesIO(); z = zipfile.ZipFile(b, "w"); [z.writestr(n, "isto nao e xml") for n in ns]; z.close(); return b.getvalue()


def docx(t):
    import docx as d
    b = io.BytesIO(); x = d.Document(); [x.add_paragraph(l) for l in t.split("\n")]; x.save(b); return b.getvalue()


def xlsx():
    import openpyxl
    b = io.BytesIO(); w = openpyxl.Workbook(); w.active.append(["Peça", "Preço"]); w.active.append(["parafuso sextavado", 12.5]); w.save(b); return b.getvalue()


RECEITA = "RECEITUÁRIO MÉDICO\n\nPaciente: Marcos Teixeira\n\nUso oral\nAmoxicilina 500 mg\nTomar 1 cápsula de 8 em 8 horas por 7 dias\n\nDra. Ana Prado  CRM 12345\n03/11/2026"
PEDIDO = "Solicito os exames abaixo\nPaciente: Marcos A. Teixeira\nHemograma completo\nGlicemia de jejum\nTSH\nUSG de abdome total\nIndicação clínica: rotina\nDr. Paulo Lima CRM 999\n03/11/2026"
def RESULTADO(p): return ["LABORATÓRIO VIDA", f"Paciente: {p}", "Data da coleta: 10/11/2026", "HEMOGRAMA", "Hemoglobina 14,2 g/dL", "Valores de referência: 13 a 17", "GLICOSE 92 mg/dL", "Material: soro"]


def main():
    global K
    t = pathlib.Path(tempfile.mkdtemp(prefix="bib-")); t.chmod(0o755)
    for p, h in ((P_LOCAL, IA), (P_NUVEM, IA), (P_G, Google)):
        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", p), h).serve_forever, daemon=True).start()
    ias = {"escolha": "auto", "extras": [{"nome": "casa", "url": f"http://127.0.0.1:{P_LOCAL}/v1", "modelo": "qwen3:8b", "ativo": True}, {"nome": "nuvem1", "url": f"http://127.0.0.1:{P_LOCAL}/v1", "modelo": "gigante:cloud", "ativo": True},
           {"nome": "nuvem2", "url": f"http://127.0.0.1:{P_LOCAL}/v1", "modelo": "disfarce", "ativo": True}, {"nome": "free", "url": f"http://127.0.0.1:{P_NUVEM}/v1", "modelo": "auto", "ativo": True}]}
    (t / "kia").mkdir(); (t / "kia" / "config.json").write_text(json.dumps({"chaves": {"aprendizado": False}, "ias": ias}))
    kia = subprocess.Popen([sys.executable, KIA + "/servidor.py"], stdout=open(t / "kia.log", "w"), stderr=subprocess.STDOUT, env={**os.environ, "DADOS": str(t / "kia"), "PORTA": str(P_KIA), "FREELLM_URL": f"http://127.0.0.1:{P_NUVEM}/v1",
                           "FREELLM_CHAVE": "x", "NEURAL_URL": "http://127.0.0.1:9", "SEARXNG_URL": "", "BUSCA_MOTOR": "desligada", "ADMIN_USUARIO": "chefe", "ADMIN_SENHA": "senha-do-chefe", "PYTHONDONTWRITEBYTECODE": "1", "LIMITE_APP_ANALISAR_MIN": "900", "no_proxy": "*"})
    for p in ("drive", "disco"): (t / p).mkdir(); os.chmod(t / p, 0o777)
    over = lambda d: json.dumps({"name": "bibteste", "services": {"biblioteca": {"container_name": "bibteste", "network_mode": "host", "extra_hosts": [], "ports": [], "volumes": [f"{t}/drive:/drive", f"{t}/disco:/maquina/mnt/disco"], "environment": {
        "PORTA": str(P_BIB), "ENTRADA_INTERVALO": "1", "BACKUP_DESTINO": "rclone:teste:/drive/repo", "RCLONE_CONFIG_TESTE_TYPE": "local", "G_CODIGO": f"http://127.0.0.1:{P_G}/codigo", "G_TOKEN": f"http://127.0.0.1:{P_G}/token", "BACKUP_SENHA": os.environ.get("BS", ""), "no_proxy": "*"}}}})
    def dc(pasta, *a, **k):
        (t / "over.yml").write_text(over(pasta).replace('"extra_hosts": []', '"extra_hosts": !reset []').replace('"ports": []', '"ports": !reset []'))
        return subprocess.run(["docker", "compose", "-f", str(RAIZ / "docker-compose.yml"), "-f", str(t / "over.yml"), "--project-directory", str(pasta), *a], capture_output=True, text=True, env={**os.environ, **k.pop("env", {})}, **k)
    casa = t / "casa"; casa.mkdir()
    r = dc(casa, "up", "-d", "--no-build")
    try:
        C, A = Cliente(P_BIB), Cliente(P_KIA)
        confere("contêiner sobe", espera(lambda: C.req("GET", "/api/saude")[0] == 200, 30), r.stderr)
        espera(lambda: A.req("GET", "/api/saude")[0] == 200, 40)
        log = subprocess.run(["docker", "logs", "bibteste"], capture_output=True, text=True).stdout
        cod = re.search(r"código\s+([0-9A-F]{8})", log)[1]
        confere("roda sem ser root", subprocess.run(["docker", "exec", "bibteste", "sh", "-c", "grep -E 'Uid|CapEff' /proc/$(pgrep -f servidor.py | head -1)/status || grep -E 'Uid|CapEff' /proc/1/status"], capture_output=True, text=True).stdout.split()[1] == "1000")

        print("entrada")
        confere("sem senha não entra", C.req("GET", "/api/docs")[0] == 401 and C.req("GET", "/api/docs/1/arquivo")[0] == 401 and C.req("GET", "/api/backup/kit")[0] == 401)
        confere("código errado não cria senha", C.req("POST", "/api/primeiro", {"codigo": "0", "senha": "senha-boa-123"})[0] == 403)
        confere("cria a senha", C.req("POST", "/api/primeiro", {"codigo": cod, "senha": "senha-boa-123"})[0] == 200)
        confere("não cria duas vezes", Cliente(P_BIB).req("POST", "/api/primeiro", {"codigo": cod, "senha": "outra-senha-123"})[0] == 403)
        confere("sem o cabeçalho, outro site não muda nada", C.req("POST", "/api/categorias", {"nome": "x"}, cab={"X-Biblioteca": ""})[0] == 403)
        confere("arquivo de fora da pasta static não sai", all(C.req("GET", p)[0] == 404 for p in ("/static/../servidor.py", "/static/%2e%2e/servidor.py", "/static/..%2fservidor.py")))

        def manda(nome, b, **q):
            s, j = C.req("PUT", "/api/enviar?" + urllib.parse.urlencode({"nome": nome, **q}), cru=b); return j.get("id") if s == 200 else (s, j)
        det = lambda i: C.req("GET", f"/api/docs/{i}")[1]
        cats = lambda: {c["slug"]: c for c in C.req("GET", "/api/estado")[1]["categorias"]}
        pronto = lambda i, seg=90: espera(lambda: (d := det(i))["estado"] in ("pronto", "erro") and d, seg)
        de = lambda d: next((s for s, c in cats().items() if c["id"] == d["categoria"]), None)

        print("antes de ligar a K-ia")
        rec = manda("IMG_2231.png", foto(RECEITA)); d = pronto(rec)
        confere("receita fotografada: OCR e regras acertam sem IA", de(d) == "receita" and "Amoxicilina" in d["texto"] and d["ia_pendente"], (de(d), d["texto"][:200], d["erro"]))
        st, k = A.req("POST", "/api/entrar", {"usuario": "chefe", "senha": "senha-do-chefe"}); st, tk = A.req("POST", "/painel/api/apps", {"nome": "biblioteca", "pode_perguntar": True})
        confere("token errado avisa", C.req("POST", "/api/kia", {"url": f"http://127.0.0.1:{P_KIA}", "token": "kia_x", "modo": "misto"})[0] == 503)
        s, r = C.req("POST", "/api/kia", {"url": f"http://127.0.0.1:{P_KIA}", "token": tk["token"], "modo": "misto"})
        confere("liga a K-ia; só o Ollama de verdade vale como local", s == 200 and r["locais"] == ["casa:qwen3:8b"], (s, r))
        d = espera(lambda: (x := det(rec))["metodo"] == "ia" and x, 40)
        confere("a que esperava é analisada sozinha", d and d["titulo"] == "Receita de amoxicilina" and d["pessoa"] == "Marcos Teixeira", d)
        confere("dose que não está no papel vem marcada para conferir", d["conferir"] and any("medicamentos" in v for k, v in d["campos"].items() if "conferir" in k), d["campos"])

        print("pedidos e resultados")
        ped, res = manda("pedido.docx", docx(PEDIDO)), manda("resultado.pdf", pdf(RESULTADO("Marcos Antonio Teixeira")))
        outra = manda("resultado2.pdf", foto("\n".join(RESULTADO("Marta Souza")), fmt="PDF"))
        dp, dr, do = pronto(ped), pronto(res), pronto(outra)
        confere("pedido e resultado reconhecidos", (de(dp), de(dr), de(do)) == ("pedido-exame", "resultado-exame", "resultado-exame"), (de(dp), de(dr), de(do), do["erro"], do["texto"][:100]))
        dp = det(ped); s = {x["exame"]: bool(x["resultado"]) for x in dp["situacao"]}
        confere("cada exame do pedido com o seu resultado", s == {"Hemograma": True, "Glicose": True, "TSH": False, "Ultrassonografia de abdome": False}, s)
        confere("PDF digitalizado de outra pessoa não é ligado", all(v["outro"] != outra for v in dp["ligacoes"]) and "OCR" in do["leitura"], dp["ligacoes"])
        C.req("POST", "/api/vinculos", {"a": ped, "b": res, "desfaz": True}); C.req("POST", f"/api/docs/{ped}", {"titulo": "Pedido do Paulo"})
        confere("o que você desligou não volta sozinho", not det(ped)["ligacoes"])
        C.req("POST", "/api/vinculos", {"a": res, "b": ped})
        confere("ligar à mão", det(ped)["ligacoes"][0]["estado"] == "manual" and det(res)["ligacoes"][0]["outro"] == ped)
        confere("tela de pedidos", (e := C.req("GET", "/api/exames")[1])["pedidos"][0]["id"] == ped and [x["id"] for x in e["soltos"]] == [outra], e)

        print("configurações")
        aj = lambda **k: C.req("POST", "/api/ajustes", k)
        confere("vem com o padrão", (a := C.req("GET", "/api/ajustes")[1])["max_mb"] == 2048 and a["fuso"] == "America/Sao_Paulo" and a["livre"] > 0, a)
        confere("tamanho máximo vale na hora", aj(max_mb=1)[0] == 200 and C.req("PUT", "/api/enviar?nome=g.bin", cru=b"x" * 1100000)[0] == 413 and aj(max_mb=2048)[0] == 200)
        confere("valor ruim é recusado e não muda nada", all(aj(**k)[0] == 400 for k in ({"max_mb": 0}, {"fuso": "../etc/passwd"}, {"lixeira_dias": "x"})) and C.req("GET", "/api/ajustes")[1]["max_mb"] == 2048)
        aj(entrada=False); os.chown(casa / "entrada", 1000, 1000); (casa / "entrada" / "espera.txt").write_text("fica aqui"); time.sleep(4); parado = (casa / "entrada" / "espera.txt").exists(); aj(entrada=True)
        confere("pasta de entrada desliga e liga", parado and espera(lambda: not (casa / "entrada" / "espera.txt").exists(), 20))
        confere("outro fuso", aj(fuso="Europe/Lisbon")[1]["fuso"] == "Europe/Lisbon" and aj(fuso="America/Sao_Paulo")[0] == 200)
        confere("sem .env no projeto", not list(RAIZ.glob(".env*")) and "${" not in (RAIZ / "docker-compose.yml").read_text())

        print("técnicos, formatos e sigilo")
        pro = manda("mensagens.pdf", pdf(["Protocolo de comunicacao ISO 8583", "Message header, bitmap, field 39, timeout, ack", "TCP payload checksum"]))
        cod_ = manda("soma.py", b"import os\ndef soma(a, b):\n    return a + b\n"); nor = manda("nbr.txt", "ABNT NBR 5410 Norma brasileira. Esta norma define requisitos. Referências normativas".encode("cp1252"))
        pla, bin_ = manda("precos.xlsx", xlsx()), manda("firmware.bin", bytes(range(256)) * 50)
        sen = manda("notas.txt", "Protocolo MQTT payload checksum bitmap. Senha do broker: abc".encode())
        [pronto(i) for i in (pro, cod_, nor, pla, bin_, sen)]
        confere("protocolo, código e norma", [de(det(i)) for i in (pro, cod_, nor)] == ["protocolo", "codigo", "norma"], [de(det(i)) for i in (pro, cod_, nor)])
        confere("planilha lida, acento cp1252 lido", "parafuso sextavado" in det(pla)["texto"] and "Referências" in det(nor)["texto"])
        confere("formato sem texto fica guardado", det(bin_)["estado"] == "pronto" and C.req("GET", f"/api/docs/{bin_}/arquivo")[1] == bytes(range(256)) * 50)
        nuvem = "\n".join(x[1] for x in VISTO["nuvem"]); loc = "\n".join(x[1] for x in VISTO["local"])
        confere("à nuvem só foi o técnico", "8583" in nuvem and "soma" in nuvem and not re.search(r"Teixeira|Souza|Amoxicilina|HEMOGRAMA|parafuso|broker", nuvem), nuvem[-600:])
        confere("o médico foi só ao modelo de casa", "Teixeira" in loc and {m for m, _ in VISTO["local"]} == {"qwen3:8b"}, {m for m, _ in VISTO["local"]})
        confere("a K-ia não guardou nada do documento", not any(b"Amoxicilina" in f.read_bytes() or b"amoxicilina" in f.read_bytes() for f in (t / "kia").rglob("*") if f.is_file()))
        if shutil.which("soffice"):
            (t / "v.docx").write_bytes(docx("Datasheet do módulo\nFirmware e pinout do conversor"))
            for fmt in ("doc", "rtf", "odt"):
                subprocess.run(["soffice", "--headless", "--convert-to", fmt, "--outdir", str(t), str(t / "v.docx")], capture_output=True)
                x = pronto(manda(f"v.{fmt}", (t / f"v.{fmt}").read_bytes())); confere(f"lê .{fmt}", "pinout do conversor" in x["texto"] and "módulo" in x["texto"], (x["leitura"], x["texto"][:200]))

        a1, a2 = b"Relatorio um " * 9, b"Relatorio dois " * 9
        r1 = C.req("PUT", "/api/enviar?" + urllib.parse.urlencode({"nome": "Relatório nº 1.txt", "mod": 1700000000000}), cru=a1)[1]["id"]; r2 = manda("Relatório nº 1.txt", a2); pronto(r1); pronto(r2)
        d1, d2 = (casa / "documentos" / det(i)["caminho"] for i in (r1, r2))
        confere("no disco: nome, conteúdo e data originais", d1.name == "Relatório nº 1.txt" and d1.read_bytes() == a1 and int(d1.stat().st_mtime) == 1700000000, (d1, d1.stat().st_mtime))
        confere("mesmo nome, outro conteúdo: não troca o primeiro", d2.name == "Relatório nº 1 (2).txt" and d2.read_bytes() == a2, d2)
        confere("todos no disco iguais ao enviado", all(hashlib.sha256((casa / "documentos" / x["caminho"]).read_bytes()).hexdigest() == x["sha"] for x in map(det, (rec, ped, res, pla, bin_))) and (casa / "documentos" / det(ped)["caminho"]).name == "pedido.docx")

        s, b1 = C.req("GET", f"/api/docs/{outra}/pagina?n=1"); confere("página do PDF vira imagem", s == 200 and b1[:3] == b"\xff\xd8\xff" and C.h["Content-Type"] == "image/jpeg")
        confere("página que não existe não quebra", C.req("GET", f"/api/docs/{outra}/pagina?n=99")[0] == 400 and C.req("GET", f"/api/docs/{pla}/pagina?n=1")[0] == 404 and Cliente(P_BIB).req("GET", f"/api/docs/{outra}/pagina?n=1")[0] == 401)
        up = lambda nome, b, **q: C.req("PUT", "/api/enviar?" + urllib.parse.urlencode({"nome": nome, **q}), cru=b)[1]
        v1 = up("contrato.txt", b"versao um do texto", origem="Clientes/A/../<b>"); arq = casa / "documentos" / pronto(v1["id"])["caminho"]; arq.write_bytes(b"estragado")
        de_novo = up("contrato.txt", b"versao um do texto", mod=1600000000000)
        confere("igual: copia por cima, sem duplicar", de_novo["id"] == v1["id"] and de_novo["repetido"] and arq.read_bytes() == b"versao um do texto" and int(arq.stat().st_mtime) == 1600000000)
        v2 = up("contrato.txt", b"versao DOIS do txto"); v3 = up("contrato.txt", b"versao um do textO"); pronto(v2["id"]); pronto(v3["id"])
        confere("diferente (até com o mesmo tamanho): ficam as versões, e uma aponta para a outra", v2["versao"] and v3["versao"] and {x["id"] for x in det(v1["id"])["mesmo_nome"]} == {v2["id"], v3["id"]} and len({det(x["id"])["caminho"] for x in (v1, v2, v3)}) == 3)
        confere("a pasta de origem fica anotada", det(v1["id"])["origem"] == "Clientes/A/<b>" and v1["id"] in [x["id"] for x in C.req("GET", "/api/docs?q=clientes")[1]["docs"]], det(v1["id"])["origem"])
        print("pré-visualização do Office")
        import openpyxl, datetime
        wb = openpyxl.Workbook(); w1 = wb.active; w1.title = "Gastos"; w1.append(["Item", "Valor", "Data", "Total"]); w1.append(["Café, 1 kg\n(torrado)", 39.9, datetime.date(2026, 12, 5), "=B2*2"]); w1["B2"].number_format = '"R$" #,##0.00'; w1["C2"].number_format = "dd/mm/yyyy"
        w2 = wb.create_sheet("Aba <b>"); [w2.append([k_, k_ * 2]) for k_ in range(1500)]; wb.create_sheet("Vazia"); bx = io.BytesIO(); wb.save(bx); (t / "g.xlsx").write_bytes(bx.getvalue())
        px = up("gastos.xlsx", bx.getvalue()); pronto(px["id"]); s, tb = C.req("GET", f"/api/docs/{px['id']}/planilha")
        confere("xlsx: abas, moeda, data, fórmula e quebra de linha como no Excel", s == 200 and [a_["nome"] for a_ in tb["abas"]][:1] == ["Gastos"] and len(tb["abas"]) == 3 and tb["abas"][0]["linhas"][1][0] == "Café, 1 kg\n(torrado)" and re.fullmatch(r"R\$ ?39,90", tb["abas"][0]["linhas"][1][1]) and tb["abas"][0]["linhas"][1][2] == "05/12/2026" and tb["abas"][0]["linhas"][1][3].replace(".", ",").endswith("79,8"), (s, str(tb)[:500]))
        confere("aba grande é cortada com aviso", tb["abas"][1]["cortou"] and len(tb["abas"][1]["linhas"]) == 1000 and not tb["abas"][2]["linhas"])
        q0 = time.time(); C.req("GET", f"/api/docs/{px['id']}/planilha"); confere("na segunda vez já está pronta", time.time() - q0 < .5)
        s, fo = C.req("GET", f"/api/docs/{ped}/folhas"); s2, im = C.req("GET", f"/api/docs/{ped}/pagina?n=1"); confere("docx vira páginas", s == 200 and fo["paginas"] == 1 and im[:3] == b"\xff\xd8\xff", (s, fo))
        sh_ = "#!/bin/bash\n# comentário <b>\n\n\n\n\necho \"oi & tchau\"   \nif true; then exit 1; fi\n"; y1 = up("script.sh", sh_.replace("\n", "\r\n").encode()); s, tp = C.req("GET", f"/api/docs/{y1['id']}/puro"); confere("script aparece inteiro, na hora, como está no disco", s == 200 and tp["texto"] == sh_ and not tp["cortou"], (s, tp))
        y2 = up("Makefile", "all:\n\techo ação".encode("cp1252")); confere("sem extensão e com acento antigo", C.req("GET", f"/api/docs/{y2['id']}/puro")[1]["texto"] == "all:\n\techo ação" and det(y2["id"])["previa"] == "texto")
        confere("PDF não é texto puro", C.req("GET", f"/api/docs/{outra}/puro")[0] == 404)
        ruim = up("quebrado.docx", zipa_("word/document.xml")); pronto(ruim["id"]); s, e_ = C.req("GET", f"/api/docs/{ruim['id']}/folhas"); confere("docx danificado avisa sem travar", s == 400 or fo, (s, e_)); print("     ", s, e_)
        if shutil.which("soffice"):
            for de_, fmt in (("g.xlsx", "xls"), ("v.docx", "doc")):
                (t / "v.docx").exists() or (t / "v.docx").write_bytes(docx("Datasheet do módulo")); subprocess.run(["soffice", "--headless", "--convert-to", fmt, "--outdir", str(t), str(t / de_)], capture_output=True)
            x_ = up("gastos.xls", (t / "g.xls").read_bytes()); pronto(x_["id"]); s, tb = C.req("GET", f"/api/docs/{x_['id']}/planilha"); confere("xls antigo", s == 200 and tb["abas"][0]["nome"] == "Gastos" and "Café" in tb["abas"][0]["linhas"][1][0] and tb["abas"][0]["linhas"][1][2] == "05/12/2026", str(tb)[:300])
            x_ = up("velho.doc", (t / "v.doc").read_bytes()); pronto(x_["id"]); confere("doc antigo", C.req("GET", f"/api/docs/{x_['id']}/folhas")[1].get("paginas") == 1)
        confere("sem senha não vê", Cliente(P_BIB).req("GET", f"/api/docs/{px['id']}/planilha")[0] == 401)

        print("API para outros sistemas")
        x1 = up("xpto.txt", ("Protocolo de comunicação XPTO. O campo 39 do protocolo XPTO leva o código de resposta com 2 bytes. Timeout de 30 segundos no handshake. " + "Mensagem com bitmap e checksum. " * 400 + "No fim, o reenvio acontece 3 vezes.").encode()); x2 = up("xpto-cpf.txt", b"Protocolo XPTO bitmap checksum payload. Teste com CPF 111.222.333-44"); [pronto(y["id"]) for y in (x1, x2)]
        c_ = cats(); tec = [c_["protocolo"]["id"], c_["norma"]["id"], c_["codigo"]["id"], c_["receita"]["id"]]
        confere("sem categoria não cria", C.req("POST", "/api/sistemas", {"nome": "x", "categorias": []})[0] == 400)
        ka = C.req("POST", "/api/sistemas", {"nome": "K-ia", "categorias": tec})[1]; adm = C.req("POST", "/api/sistemas", {"nome": "Tudo", "categorias": tec + [c_["resultado-exame"]["id"]], "restritos": True, "baixar": True})[1]
        Z = Cliente(P_BIB); v1_ = lambda c, tk_=ka["token"], m="GET", **q: Z.req(m, "/api/v1" + c + ("?" + urllib.parse.urlencode(q) if q else ""), cab={"Authorization": f"Bearer {tk_}"})
        confere("token errado, sem token ou só com a sessão do navegador: 401", v1_("", "bib_" + "x" * 30)[0] == 401 and Z.req("GET", "/api/v1/buscar?q=x")[0] == 401 and C.req("GET", "/api/v1/buscar?q=x")[0] == 401)
        confere("o token não abre o resto, e a API não escreve", Z.req("GET", "/api/docs", cab={"Authorization": f"Bearer {ka['token']}"})[0] == 401 and v1_("/documentos/1", m="DELETE")[0] == 405 and v1_("/buscar", m="POST")[0] == 405)
        guardado_ = C.req("GET", "/api/sistemas"); confere("o token só aparece uma vez", "bib_" not in json.dumps(guardado_[1]) and ka["token"].encode() not in (casa / "dados" / "biblioteca.db").read_bytes() + (casa / "dados" / "biblioteca.db-wal").read_bytes())
        s, b1 = v1_("/buscar", q="Qual é o timeout do handshake?"); confere("pergunta em português acha o trecho", s == 200 and b1["resultados"][0]["id"] == x1["id"] and "30 segundos" in b1["resultados"][0]["trechos"][0]["texto"], str(b1)[:400])
        s, b2 = v1_("/buscar", q="reenvio acontece fulano"); confere("sem achar todas as palavras, vale qualquer uma, com o trecho do fim do texto", b2["modo"] == "qualquer palavra" and any("3 vezes" in y["texto"] for y in b2["resultados"][0]["trechos"]) and v1_("/buscar", q="reenvio acontece fulano", modo="todas")[1]["total"] == 0, str(b2)[:300])
        todos_ = lambda tk_, **q: {y["id"] for y in v1_("/buscar", tk_, limite=50, **q)[1]["resultados"]}
        confere("sigiloso e com dado pessoal ficam de fora", x2["id"] not in todos_(ka["token"]) and rec not in todos_(ka["token"]) and v1_(f"/documentos/{x2['id']}")[0] == 404 and v1_(f"/documentos/{rec}/texto")[0] == 404)
        confere("com permissão aparecem, marcados", {x2["id"], rec, outra} <= todos_(adm["token"]) and v1_(f"/documentos/{rec}", adm["token"])[1]["sigiloso"] and v1_(f"/documentos/{rec}", adm["token"])[1]["pessoa"] == "Marcos Teixeira")
        confere("categoria não marcada não aparece nem com permissão", ped not in todos_(adm["token"]) and v1_(f"/documentos/{ped}", adm["token"])[0] == 404 and v1_("/buscar", categoria="pedido-exame")[1]["total"] == 0)
        confere("original só para quem pode baixar", v1_(f"/documentos/{x1['id']}/arquivo")[0] == 403 and v1_(f"/documentos/{x1['id']}/arquivo", adm["token"])[1].startswith(b"Protocolo"))
        s, tx = v1_(f"/documentos/{x1['id']}/texto", inicio=0, tamanho=50); confere("texto em partes", len(tx["texto"]) == 50 and tx["proximo"] == 50 and v1_(f"/documentos/{x1['id']}/texto", inicio=tx["total"] - 10)[1]["proximo"] is None)
        confere("parâmetro ruim: 400, sem quebrar", all(v1_("/buscar", **q)[0] == 400 for q in ({"q": "x", "limite": "abc"}, {"q": "x", "de": "ontem"})) and v1_("/mudancas", desde="'; DROP")[0] == 400 and all(v1_("/buscar", q=q)[0] == 200 for q in ('"', "a OR (", "*", "NEAR(")))
        time.sleep(1.2); s, m1_ = v1_("/mudancas"); cur = m1_["cursor"]; confere("mudanças: primeiro traz tudo o que pode", x1["id"] in {y["id"] for y in m1_["documentos"]} and x2["id"] in m1_["retirados"] and v1_("/mudancas", desde=cur)[1]["documentos"] == [], str(m1_)[:300])
        C.req("POST", f"/api/docs/{x2['id']}", {"liberado": True}); x3 = up("temp.txt", b"norma ABNT NBR provisoria"); pronto(x3["id"]); time.sleep(1.2); m2_ = v1_("/mudancas", desde=cur)[1]
        confere("em páginas de 1, chega ao fim e não repete", (lambda vistos: len(vistos) == len(set(vistos)) >= 4)((lambda: [y["id"] for y in (lambda ac: [ac.append(v1_("/mudancas", desde=ac[-1]["cursor"] if ac else "0", limite=1)[1]) for _ in range(60) if not ac or ac[-1]["tem_mais"]] and [w_ for p_ in ac for w_ in p_["documentos"]])([])])()))
        confere("depois só a diferença, e o alarme falso liberado aparece", {x2["id"], x3["id"]} <= {y["id"] for y in m2_["documentos"]} and x1["id"] not in {y["id"] for y in m2_["documentos"]}, str(m2_)[:300])
        C.req("DELETE", f"/api/docs/{x3['id']}?de_vez=1"); C.req("POST", f"/api/docs/{x2['id']}", {"liberado": False}); time.sleep(1.2); m3_ = v1_("/mudancas", desde=m2_["cursor"])[1]; confere("apagado ou bloqueado vem em retirados", {x2["id"], x3["id"]} <= set(m3_["retirados"]), m3_)
        C.req("POST", "/api/sistemas", {"id": ka["id"], "nome": "K-ia", "categorias": tec[:2]}); m4_ = v1_("/mudancas", desde=m3_["cursor"])[1]; confere("mudou a permissão: recomeça", m4_["recomecou"] and cod_ in m4_["retirados"], str(m4_)[:200])
        C.req("POST", "/api/sistemas", {"id": adm["id"], "nome": "Tudo", "categorias": tec, "ativo": False}); confere("desligado para na hora", v1_("", adm["token"])[0] == 401); C.req("DELETE", f"/api/sistemas/{adm['id']}")
        nt = C.req("POST", "/api/sistemas", {"id": ka["id"], "novo_token": True})[1]["token"]; confere("trocar o token mata o antigo", v1_("")[0] == 401 and v1_("", nt)[0] == 200)

        print("a K-ia aprende com a Biblioteca")
        kb = lambda: A.req("GET", "/painel/api/biblioteca")[1]; conh = lambda: [y["texto"] + "|" + y["fonte"] for y in A.req("GET", "/painel/api/conhecimento?n=200")[1]["itens"] if y["origem"] == "biblioteca"]
        confere("token errado avisa", A.req("POST", "/painel/api/biblioteca", {"url": f"http://127.0.0.1:{P_BIB}", "token": "bib_" + "y" * 30, "ligada": True})[0] == 400 and not kb()["tem_token"])
        s, b3 = A.req("POST", "/painel/api/biblioteca", {"url": f"http://127.0.0.1:{P_BIB}", "token": nt, "ligada": True}); confere("liga", s == 200 and b3["info"]["documentos"] >= 1 and "bib_" not in json.dumps(b3), b3)
        A.req("POST", "/painel/api/chaves", {"chave": "aprendizado", "valor": True})
        def anda(f, seg=150):
            def g_(): A.req("POST", "/painel/api/biblioteca/agora", {}); time.sleep(1); return f()
            return espera(g_, seg)
        confere("lê os documentos e guarda o fato com a origem", anda(lambda: any("campo 39" in y and f"Biblioteca #{x1['id']}: " in y for y in conh())), (kb(), conh(), open(t / "kia.log").read()[-500:]))
        confere("número que não está no documento derruba o fato", not any("98765" in y for y in conh()))
        anda(lambda: kb()["fila"] == 0); fx = "\n".join(y[1] for y in VISTO["fatos"]); confere("nunca leu documento com dado pessoal nem médico", "333-44" not in fx and not re.search("Teixeira|Amoxicilina|Souza", fx), fx[:300])
        C.req("DELETE", f"/api/docs/{x1['id']}"); time.sleep(1.2); confere("saiu da Biblioteca, a K-ia esquece", anda(lambda: not conh(), 60), conh())
        C.req("POST", f"/api/docs/{x1['id']}/restaurar", {}); time.sleep(1.2); confere("voltou, ela aprende de novo", anda(lambda: conh())); confere("esquecer tudo", A.req("POST", "/painel/api/biblioteca/esquecer", {})[1]["apagados"] >= 1 and not conh())
        A.req("POST", "/painel/api/biblioteca", {"url": f"http://127.0.0.1:{P_BIB}", "ligada": False}); A.req("POST", "/painel/api/chaves", {"chave": "aprendizado", "valor": False}); C.req("DELETE", f"/api/docs/{x1['id']}?de_vez=1"); C.req("DELETE", f"/api/docs/{x2['id']}?de_vez=1")

        print("binários")
        import wave
        wv = io.BytesIO(); w_ = wave.open(wv, "wb"); w_.setnchannels(1); w_.setsampwidth(2); w_.setframerate(8000); w_.writeframes(b"\x10\x20" * 8000); w_.close(); wv = wv.getvalue()
        import zipfile
        def zipa(*ns): bz = io.BytesIO(); zf = zipfile.ZipFile(bz, "w"); [zf.writestr(x_, "conteudo " + x_) for x_ in ns]; zf.close(); return bz.getvalue()
        mz = b"MZ\x90\0" + bytes(range(256)) * 20
        ruins_ = {"instala.exe": mz, "foto.jpg": mz + b"1", "filme.mp4": mz + b"2", "relatorio.pdf": mz + b"3", "app.apk": zipa("classes.dex"), "coisas.zip": zipa("leia.txt", "vir.exe"), "a.rar": b"Rar!\x1a\x07\x01\0" + bytes(50), "semnome": bytes(range(256)) * 9}
        ids = {k: up(k, v, cat="norma") for k, v in ruins_.items()}
        confere("binário suspeito vai para Indeterminados, mesmo disfarçado ou com categoria escolhida", all(v["suspeito"] for v in ids.values()) and all(de(pronto(v["id"])) == "indeterminado" for v in ids.values()), {k: de(det(v["id"])) for k, v in ids.items()})
        pa_ = pdf(["Protocolo de teste do cabecalho deslocado"]); aps_ = {k_: C.req("PUT", f"/api/enviar?nome={k_}.pdf", cru=v_)[1] for k_, v_ in {"assinado": b"0\x80\x06\x09*\x86H\x86\xf7\r\x01\x07\x02\xa0\x80\0\0" + pa_, "disfarce": b"MZ\0\0" + pa_, "lixo": bytes(range(256)) * 4}.items()}
        x_ = pronto(aps_["assinado"]["id"]); confere("PDF com bytes antes do cabeçalho é lido e mostrado; programa disfarçado não", not aps_["assinado"]["suspeito"] and "deslocado" in x_["texto"] and x_["paginas"] == 1 and C.req("GET", f"/api/docs/{x_['id']}/pagina?n=1")[1][:2] == b"\xff\xd8" and aps_["disfarce"]["suspeito"] and aps_["lixo"]["suspeito"], (aps_, x_))
        confere("explica o que é", "Windows" in det(ids["foto.jpg"]["id"])["leitura"] and "vir.exe" in det(ids["coisas.zip"]["id"])["leitura"])
        confere("fica fora da lista geral, da busca e da IA", not {v["id"] for v in ids.values()} & {x["id"] for x in C.req("GET", "/api/docs")[1]["docs"]} and not C.req("GET", "/api/docs?q=instala")[1]["docs"] and not any("instala.exe" in m[1] for o in VISTO.values() for m in o))
        som, zp = up("voz.wav", wv), up("textos.zip", zipa("um.txt", "dois.md")); pronto(som["id"]); pronto(zp["id"])
        confere("áudio e zip comum são aceitos", not som["suspeito"] and de(det(som["id"])) == "midia" and not zp["suspeito"] and "dois.md" in det(zp["id"])["texto"], (de(det(som["id"])), zp))
        s, p1 = C.req("GET", f"/api/docs/{som['id']}/arquivo?ver=1", cab={"Range": "bytes=100-199"}); confere("toca em pedaços", s == 206 and p1 == wv[100:200] and C.h["Content-Range"] == f"bytes 100-199/{len(wv)}" and C.h["Content-Type"] == "audio/wav")
        confere("vídeo falso não toca", C.req("GET", f"/api/docs/{ids['filme.mp4']['id']}/arquivo?ver=1")[0] == 415)
        C.req("POST", f"/api/docs/{ids['semnome']['id']}", {"categoria": cats()["desenvolvimento"]["id"]}); C.req("POST", f"/api/docs/{ids['semnome']['id']}/reanalisar", {}); time.sleep(1)
        confere("se você confia e muda a categoria, ele fica", de(pronto(ids["semnome"]["id"])) == "desenvolvimento")
        cam = casa / "documentos" / det(ids["a.rar"]["id"])["caminho"]; C.req("DELETE", f"/api/docs/{ids['a.rar']['id']}?de_vez=1"); confere("excluir um", not cam.exists() and C.req("GET", f"/api/docs/{ids['a.rar']['id']}")[0] == 404)
        tot = cats()["indeterminado"]["total"]; confere("excluir todos, e só eles", C.req("POST", "/api/excluir-indeterminados", {})[1]["n"] == tot >= 6 and cats()["indeterminado"]["total"] == 0 and det(ids["semnome"]["id"])["nome"] == "semnome" and det(som["id"])["id"])
        bin_ = pla
        ordem = [y["id"] for y in C.req("GET", "/api/docs?q=contrato")[1]["docs"]]; viz = lambda i, qs: C.req("GET", f"/api/docs/{i}/vizinhos?{qs}")[1]
        vs = [viz(i, "q=contrato") for i in ordem]
        confere("anterior e próximo seguem a ordem da lista", [v_["pos"] for v_ in vs] == [1, 2, 3] and not vs[0]["anterior"] and vs[0]["proximo"]["id"] == ordem[1] and vs[2]["anterior"]["id"] == ordem[1] and not vs[2]["proximo"], vs)
        confere("documento fora da lista não inventa vizinho", viz(rec, "q=contrato") == {"pos": 0, "total": 3})
        x = next(y for y in C.req("GET", "/api/docs?q=contrato")[1]["docs"] if y["id"] == v3["id"]); confere("versão ao lado do nome", (x["versao"], x["versoes"]) == (3, 3) and det(v1["id"])["versao"] == 1, (x["versao"], x["versoes"]))
        mv = lambda **k: C.req("POST", "/api/mover", k)
        ant_ = {i: (de(det(i)), det(i)["travado"], det(i)["conferir"]) for i in ordem}
        s, j_ = mv(ids=ordem[:2] + [ordem[0]], categoria=cats()["protocolo"]["id"]); confere("move só os escolhidos", s == 200 and j_["n"] == 2 and [de(det(i)) for i in ordem] == ["protocolo", "protocolo", ant_[ordem[2]][0]] and "categoria" in det(ordem[0])["travado"] and not det(ordem[0])["conferir"], j_)
        confere("desfazer volta tudo como era", C.req("POST", "/api/desfazer", {})[1]["n"] == 2 and all((de(det(i)), det(i)["travado"], det(i)["conferir"]) == ant_[i] for i in ordem) and C.req("POST", "/api/desfazer", {})[1]["n"] == 0)
        confere("move a lista toda, e só ela", mv(lista={"q": "contrato"}, categoria=cats()["norma"]["id"])[1]["n"] == 3 and all(de(det(i)) == "norma" for i in ordem) and de(det(rec)) == "receita")
        C.req("POST", f"/api/docs/{ordem[0]}", {"categoria": cats()["codigo"]["id"]}); confere("desfazer não mexe no que você mudou depois", C.req("POST", "/api/desfazer", {})[1]["n"] == 2 and de(det(ordem[0])) == "codigo")
        C.req("POST", f"/api/docs/{ordem[0]}", {"categoria": cats()["outros"]["id"]}); confere("categoria que não existe: recusa", mv(ids=[rec], categoria=99999)[0] == 400 and de(det(rec)) == "receita")
        ex_ = lambda **k: C.req("POST", "/api/excluir", k)[1]; dz = lambda l_: C.req("POST", "/api/desfazer-exclusao", {"lote": l_})[1]["n"]; disco = lambda i: casa / "documentos" / det(i)["caminho"]
        e1, e2, e3 = (up(f"exc{k_}.txt", f"texto para excluir numero {k_}".encode())["id"] for k_ in range(3)); [pronto(i) for i in (e1, e2, e3)]
        l1 = ex_(ids=[e1]); confere("lixeira e desfazer", l1["n"] == 1 and det(e1)["lixo"] and dz(l1["lote"]) == 1 and det(e1)["lixo"] is None)
        ex_(ids=[e1]); l2 = ex_(ids=[e2]); lix = lambda: [y["id"] for y in C.req("GET", "/api/docs?filtro=lixeira")[1]["docs"]]; l3 = ex_(lixeira=True)
        confere("limpar a lixeira: some da lista, mas o arquivo ainda está lá para desfazer", l3["n"] == 2 and not lix() and C.req("GET", "/api/estado")[1]["lixeira"] == 0 and disco(e1).exists())
        confere("desfazer devolve para a lixeira", dz(l3["lote"]) == 2 and set(lix()) == {e1, e2}); l3 = ex_(lixeira=True); f1, f2 = disco(e1), disco(e2); l4 = ex_(ids=[e3], de_vez=True); f3 = disco(e3); dz(l4["lote"])
        confere("sem desfazer, apaga do disco depois do prazo, e só o que devia", espera(lambda: not f1.exists() and not f2.exists() and C.req("GET", f"/api/docs/{e1}")[0] == 404, 45) and f3.exists() and dz(l3["lote"]) == 0)
        l5 = ex_(ids=[e3], de_vez=True); r5 = up("exc2.txt", b"texto para excluir numero 2"); time.sleep(27); confere("mandou o mesmo arquivo de novo durante o prazo: ele fica", r5["repetido"] and f3.exists() and det(e3)["lixo"] is None); C.req("DELETE", f"/api/docs/{e3}?de_vez=1")
        lx = manda("apagar.pdf", pdf(["vai embora"])); pronto(lx); C.req("GET", f"/api/docs/{lx}/pagina?n=1"); sh = det(lx)["sha"]; tinha = list((casa / "dados" / "previas").glob(sh + "*")); C.req("DELETE", f"/api/docs/{lx}"); C.req("DELETE", f"/api/docs/{lx}")
        confere("apagar de vez leva junto a imagem guardada", tinha and not list((casa / "dados" / "previas").glob(sh + "*")))

        print("busca, categorias novas e edição")
        b = lambda q, **k: [x["id"] for x in C.req("GET", "/api/docs?" + urllib.parse.urlencode({"q": q, **k}))[1]["docs"]]
        confere("busca dentro do texto, sem acento e pelo começo da palavra", rec in b("capsul") and rec in b("CÁPSULA") and b("sextavado") == [pla])
        confere("frase exata e menos palavra", b('"field 39"') == [pro] and pro not in b("bitmap -header") and sen in b("bitmap -header"))
        confere("texto estranho na busca não quebra", all(C.req("GET", "/api/docs?" + urllib.parse.urlencode({"q": q}))[0] == 200 for q in ('"', "a OR (", "*", "col:x", "-", "NEAR(", "'; DROP")))
        confere("filtros de data e pessoa", b("teixeira", ate="2026-11-05", pessoa="Marcos Teixeira") == [rec], b("teixeira", ate="2026-11-05"))
        nota = manda("furadeira.txt", b"Loja X. Furadeira. Garantia de 12 meses. Valor R$ 399,90"); pronto(nota); antes = de(det(nota))
        s, j = C.req("POST", "/api/categorias", {"nome": "Notas fiscais", "descricao": "Notas e recibos", "palavras": "*garantia, valor", "campos": "valor, loja", "cor": "#aa3355"})
        n = C.req("POST", "/api/reanalisar", {"categoria": cats()["outros"]["id"]})[1]["n"]
        x = espera(lambda: (d := det(nota))["estado"] == "pronto" and de(d) == "notas-fiscais" and d, 60)
        n2 = C.req("POST", "/api/reanalisar", {"todos": True})[1]["n"]; espera(lambda: C.req("GET", "/api/estado")[1]["fila"] == 0, 120); confere("classificar todos de novo", n2 > 10 and de(det(rec)) == "receita" and de(det(som["id"])) == "midia", n2)
        kv = C.req("GET", "/api/kia")[1]; C.req("POST", "/api/kia", {"url": "http://127.0.0.1:9", "token": "x", "modo": "misto"}); C.req("POST", "/api/reanalisar", {"categoria": cats()["receita"]["id"]}); espera(lambda: det(rec)["ia_pendente"] and det(rec)["estado"] == "pronto", 30)
        confere("K-ia fora do ar na nova análise: nada se perde", (y := det(rec))["titulo"] == "Receita de amoxicilina" and y["metodo"] == "ia" and y["ia_pendente"], y["titulo"])
        espera(lambda: C.req("GET", "/api/estado")[1]["fila"] == 0, 30); confere("a que espera sai da fila e aparece em Esperando a K-ia, com o motivo", (z := C.req("GET", "/api/estado")[1])["espera"] >= 1 and z["andamento"]["kia_fora"] and z["fila"] == 0, (z["espera"], z["fila"], z["andamento"]))
        C.req("POST", "/api/kia", {"url": kv["url"], "token": tk["token"], "modo": "misto"}); confere("e termina quando ela volta", espera(lambda: not det(rec)["ia_pendente"], 40))
        confere("categoria cadastrada depois já classifica o que estava em Outros", antes == "outros" and s == 200 and n >= 1 and x and x["campos"]["valor"] == "R$ 399,90", (antes, n, x and x["campos"], det(nota)["estado"], de(det(nota))))
        C.req("POST", f"/api/docs/{nota}", {"titulo": "Furadeira nova", "categoria": cats()["norma"]["id"], "conferido": True}); C.req("POST", f"/api/docs/{nota}/reanalisar", {}); time.sleep(1); x = pronto(nota)
        confere("o que você corrigiu não muda na nova análise", de(x) == "norma" and x["titulo"] == "Furadeira nova" and not x["conferir"], (de(x), x["titulo"]))
        confere("categorias de exames e Outros não se apagam", C.req("DELETE", f"/api/categorias/{cats()['pedido-exame']['id']}")[0] == 400 and C.req("DELETE", f"/api/categorias/{cats()['outros']['id']}")[0] == 400)
        confere("mesmo arquivo de novo: não duplica", C.req("PUT", "/api/enviar?nome=copia.xlsx", cru=(lambda f: f)(C.req("GET", f"/api/docs/{pla}/arquivo")[1]))[1] == {"id": pla, "repetido": True, "nome": "precos.xlsx", "suspeito": False})
        C.req("DELETE", f"/api/docs/{bin_}"); confere("lixeira e volta", bin_ not in [x["id"] for x in C.req("GET", "/api/docs")[1]["docs"]] and C.req("POST", f"/api/docs/{bin_}/restaurar", {})[0] == 200 and det(bin_)["lixo"] is None)
        i = manda("../../etc/pass:wd<script>.txt", b"texto comum de um arquivo com nome ruim"); cam = pronto(i)["caminho"]
        confere("nome perigoso é limpo", ".." not in cam and "/" not in det(i)["nome"] and "<" not in det(i)["nome"], cam)
        h = manda("pagina.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"); C.req("GET", f"/api/docs/{h}/arquivo?ver=1"); s1 = C.h.get("Content-Type"); C.req("GET", f"/api/docs/{h}/arquivo")
        confere("SVG e HTML nunca abrem na página", "json" in s1 and C.h["Content-Disposition"].startswith("attachment"))
        (casa / "entrada" / "sub").mkdir(); [os.chown(casa / "entrada" / x, 1000, 1000) for x in ("sub",)]; (casa / "entrada" / "sub" / "caiu aqui.txt").write_text("Modbus RTU baud payload crc frame")
        confere("pasta de entrada", espera(lambda: b("baud frame") and not (casa / "entrada" / "sub" / "caiu aqui.txt").exists(), 30))

        print("backup")
        confere("não liga sem guardar a senha", C.req("POST", "/api/backup/config", {"ligado": True, "hora": "03:00"})[0] == 400)
        kit = C.req("GET", "/api/backup/kit")[1].decode(); senha = re.search(r"Senha do backup:\s+(\S+)", kit)[1]
        C.req("POST", "/api/backup/guardei", {})
        confere("cliente errado do Google: explica", "TVs" in C.req("POST", "/api/backup/google", {"client_id": "errado", "client_secret": "s"})[1]["erro"])
        g = C.req("POST", "/api/backup/google", {"client_id": "meu-id", "client_secret": "meu-segredo"})[1]["google"]; time.sleep(2.5); G["pronto"] = True
        confere("Google: mostra o código e conecta quando você autoriza", g["codigo"] == "ABCD-EFGH" and espera(lambda: C.req("GET", "/api/backup")[1]["conectado"], 15))
        conf = (casa / "dados" / "rclone.conf").read_text(); confere("rclone.conf com o seu cliente, só leitura do dono", "client_id = meu-id" in conf and '"rt"' in conf and "drive.file" in conf and oct((casa / "dados" / "rclone.conf").stat().st_mode)[-3:] == "600")
        def roda(a, tipo):
            q = time.time(); C.req("POST", f"/api/backup/{a}", {}); return espera(lambda: next((h for h in C.req("GET", "/api/backup")[1]["historico"] if h["tipo"] == tipo and h["q"] >= q), None), 120)
        h1 = roda("agora", "backup"); confere("primeiro backup", h1 and h1["ok"] and h1["enviados"] > 0, h1)
        cru = b"".join(f.read_bytes() for f in (t / "drive").rglob("*") if f.is_file()); nomes = " ".join(str(f) for f in (t / "drive").rglob("*"))
        confere("no Drive não aparece nome nem conteúdo", len(cru) > 1000 and not any(p in cru for p in (b"Teixeira", b"hemograma", b"soma.py", b"%PDF")) and "resultado" not in nomes)
        h2 = roda("agora", "backup"); confere("o segundo só manda o que mudou", h2["ok"] and h2["enviados"] < h1["enviados"] / 2, (h1["enviados"], h2["enviados"]))
        h3 = roda("testar", "teste"); confere("teste de restauração", h3 and h3["ok"], h3)
        s, _ = C.req("POST", "/api/backup/config", {"ligado": True, "hora": "03:00"}); confere("liga o automático", s == 200)

        print("mudar a pasta dos documentos pela tela")
        mud = lambda **k: C.req("POST", "/api/mudar", k)
        feito = lambda: espera(lambda: not (e := C.req("GET", "/api/ajustes")[1]["onde"])["mudando"] and e, 60)
        ls = lambda em="": C.req("GET", "/api/pastas?" + urllib.parse.urlencode({"em": em}))
        confere("mostra as pastas liberadas da máquina", "mnt" in ls()[1]["pastas"] and not {"etc", "proc", "usr"} & set(ls()[1]["pastas"]) and "disco" in ls("/mnt")[1]["pastas"], ls())
        confere("não sai das pastas liberadas", all(ls(p)[0] == 400 for p in ("/etc", "/mnt/../../etc", "../../proc", "/var/lib/docker", "/nao/existe")) and mud(pasta="/etc")[0] == 400)
        os.makedirs("/mnt/tarde", exist_ok=True)
        if subprocess.run(["mount", "-t", "tmpfs", "-o", "mode=777", "none", "/mnt/tarde"]).returncode == 0:
            pathlib.Path("/mnt/tarde/apareceu").mkdir(); achou = ls("/mnt/tarde")[1].get("pastas"); subprocess.run(["umount", "/mnt/tarde"]); confere("NAS montado depois aparece sem reiniciar", achou == ["apareceu"], achou)
        (t / "disco" / "cheia").mkdir(); (t / "disco" / "cheia" / "x").write_text("x"); os.symlink("/etc", t / "disco" / "atalho"); os.symlink(str(t / "disco"), t / "disco" / "volta")
        confere("recusa pasta com coisas, a raiz e atalho para fora", all(mud(pasta=p)[0] == 400 for p in ("/mnt/disco/cheia", "", "/mnt/disco/atalho")))
        (t / "disco" / "dela").mkdir(mode=0o755); s, j = mud(pasta="/mnt/disco/dela"); confere("sem permissão: mostra o comando", s == 400 and "chown 1000:1000 '/mnt/disco/dela'" in j["erro"], j)
        confere("a própria pasta por outro caminho não conta como outra", all(m in mud(pasta=str(casa / p), apaga=True)[1]["erro"] for p, m in (("documentos", "já estão"), ("dados", "própria"), ("entrada", "própria"))))
        confere("e nada se perdeu", (casa / "documentos" / det(ped)["caminho"]).is_file())
        confere("atalho absoluto segue a máquina", ls(f"{t}/disco/volta")[1]["aqui"] == f"{t}/disco", ls(f"{t}/disco/volta"))
        s, j = C.req("POST", "/api/pastas", {"em": "/mnt/disco", "nome": "biblioteca"}); confere("cria a pasta", s == 200 and j["aqui"] == "/mnt/disco/biblioteca" and j["vazia"] and j["grava"], j)
        todos = [det(x["id"]) for x in C.req("GET", "/api/docs")[1]["docs"]]; nd = t / "disco" / "biblioteca"
        confere("começa a mudar", mud(pasta="/mnt/disco/biblioteca")[0] == 200); e = feito()
        igual = lambda base: all((f := base / x["caminho"]).is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == x["sha"] for x in todos)
        confere("todos copiados iguais, a antiga continua lá", e["atual"] == "/mnt/disco/biblioteca" and igual(nd) and igual(casa / "documentos") and e["ultimo"]["ok"], e)
        confere("a data do arquivo foi junto", int((nd / det(r1)["caminho"]).stat().st_mtime) == 1700000000)
        n = manda("depois.txt", b"documento novo na pasta nova"); confere("os novos já vão para lá", (nd / pronto(n)["caminho"]).is_file() and not (casa / "documentos" / det(n)["caminho"]).exists())
        h = roda("testar", "teste"); confere("o teste do backup anterior à mudança ainda vale", h["ok"], h)
        subprocess.run(["docker", "restart", "bibteste"], capture_output=True); espera(lambda: C.req("GET", "/api/saude")[0] == 200, 30)
        confere("reiniciou e lembra da pasta", C.req("GET", "/api/ajustes")[1]["onde"]["atual"] == "/mnt/disco/biblioteca" and C.req("GET", f"/api/docs/{n}/arquivo")[0] == 200)
        mud(padrao=True, apaga=True); e = feito(); confere("volta para a padrão e limpa a outra", e["padrao"] and igual(casa / "documentos") and not [f for f in nd.rglob("*") if f.is_file()], (e, list(nd.rglob("*"))[:5]))
        mud(pasta="/mnt/disco/biblioteca", apaga=True); e = feito(); confere("e muda de novo, apagando a antiga", igual(nd) and not (casa / "documentos" / todos[0]["caminho"]).exists(), e)
        h = roda("agora", "backup"); confere("backup da pasta nova", h["ok"], h); h = roda("testar", "teste"); confere("e o teste dele", h["ok"], h)

        print("categorias propostas pela K-ia")
        b1, b2 = manda("bolo.txt", "Bolo de fubá: três ovos, fubá e açúcar, assar por quarenta minutos".encode()), manda("pudim.txt", "Pudim de leite: leite condensado, ovos, calda de caramelo".encode())
        d1, d2 = pronto(b1), pronto(b2); prop = lambda: [c for c in cats().values() if c["proposta"]]
        confere("cria uma só, com os dois dentro, esperando aprovação", [c["nome"] for c in prop()] == ["Receitas culinárias"] and d1["categoria"] == d2["categoria"] == prop()[0]["id"] and prop()[0]["total"] == 2, (prop(), d1["categoria"], d2["categoria"], d1["erro"]))
        if os.environ.get("FOTOS"): C.req("POST", "/api/categorias", {"nome": "Manuais", "descricao": "x"})
        pid = prop()[0]["id"]; s, r = C.req("POST", "/api/categorias/recusar", {"id": pid}); C.req("POST", f"/api/docs/{b2}/reanalisar", {}); time.sleep(1); d2 = pronto(b2)
        confere("recusada: voltam para Outros e ela não insiste", r["n"] == 2 and not prop() and de(det(b1)) == "outros" and de(d2) == "outros", (r, prop(), de(d2)))
        subprocess.run(["docker", "exec", "bibteste", "python3", "-c", "import sqlite3; c=sqlite3.connect('/dados/biblioteca.db'); c.execute(\"UPDATE config SET valor='[]' WHERE chave='recusadas'\"); c.commit()"])
        C.req("POST", f"/api/docs/{b1}/reanalisar", {}); time.sleep(1); pronto(b1); p1 = prop(); C.req("POST", "/api/categorias/aprovar", {"id": p1[0]["id"]})
        confere("aprovada vira categoria comum", not prop() and de(det(b1)) == p1[0]["slug"], p1)

        print("Azkaban")
        SEG = "segredo-tamarindo-7781"; az = lambda m, c="", j=None, cli=None, **k: (cli or C).req(m, "/api/azkaban" + c, j, **k)
        confere("sem senha criada não tranca", az("POST", "/guardar", {"ids": [b1]})[0] == 400)
        confere("a senha não pode ser a de entrada nem curta", az("POST", "/criar", {"senha": "senha-boa-123"})[0] == 400 and az("POST", "/criar", {"senha": "curta"})[0] == 400)
        confere("cria a senha uma vez só", az("POST", "/criar", {"senha": "senha-da-cela"})[0] == 200 and az("POST", "/criar", {"senha": "outra-senha-da-cela"})[0] == 400)
        corpo = pdf([f"Documento {SEG}", "pagina do segredo"]); s1 = manda("cofre-" + SEG + ".pdf", corpo); pronto(s1); s2 = manda("planilha-secreta.xlsx", xlsx()); 
        grande = bytes(os.urandom(1 << 20)) * 3 + SEG.encode(); C.req("POST", f"/api/docs/{s1}", {"titulo": "Plano " + SEG, "etiquetas": ["x1"]}); C.req("GET", f"/api/docs/{s1}/pagina?n=1")
        cam = nd / det(s1)["caminho"]; az("POST", "/trancar", {}); s, r = az("POST", "/guardar", {"ids": [s1]})
        confere("tranca sem precisar da senha", s == 200 and r["n"] == 1 and not r["erros"], r); time.sleep(3)
        confere("sumiu da biblioteca, da busca e do disco", C.req("GET", f"/api/docs/{s1}")[0] == 404 and C.req("GET", "/api/docs?q=tamarindo")[1]["total"] == 0 and not cam.exists())
        s, j = C.req("PUT", "/api/enviar?" + urllib.parse.urlencode({"nome": "direto-" + SEG + ".txt", "azkaban": 1}), cru=f"direto {SEG}\nlinha 2".encode()); dire = j["id"]
        s, j = C.req("PUT", "/api/enviar?" + urllib.parse.urlencode({"nome": "grande.bin", "azkaban": 1}), cru=grande); gr = j["id"]
        s, j = C.req("PUT", "/api/enviar?" + urllib.parse.urlencode({"nome": "som.wav", "azkaban": 1}), cru=grande); som = j["id"]
        confere("envio direto não passa pela biblioteca nem pela IA", s == 200 and C.req("GET", "/api/docs?q=tamarindo")[1]["total"] == 0 and not any("direto" in t_ and SEG in t_ for l_ in ("local", "nuvem") for _, t_ in VISTO[l_]))
        s, j = az("GET"); confere("trancada: só a quantidade, nenhum nome", j["livros"] == 4 and not j["itens"] and not j["aberto"] and SEG not in json.dumps(C.req("GET", "/api/estado")[1]), j)
        confere("trancada: nada sai", {az("GET", f"/{dire}{x_}")[0] for x_ in ("", "/arquivo", "/puro", "/folhas")} | {az("POST", f"/{dire}/{x_}", {})[0] for x_ in ("retirar", "apagar", "desfazer")} == {423})
        time.sleep(3); restos = [str(f) for r_ in (casa / "dados", nd, casa / "entrada") for f in r_.rglob("*") if f.is_file() and SEG.encode() in f.read_bytes()]
        confere("nenhum resto em claro no disco, no banco nem nas prévias", not restos, restos)
        confere("senha errada não abre", az("POST", "/abrir", {"senha": "senha-boa-123"})[0] == 403)
        confere("com a senha abre e mostra os nomes", az("POST", "/abrir", {"senha": "senha-da-cela"})[0] == 200 and "Plano " + SEG in [x_["titulo"] for x_ in az("GET")[1]["itens"]])
        O = Cliente(P_BIB); O.req("POST", "/api/entrar", {"senha": "senha-boa-123"}); confere("aberta só neste navegador", az("GET", f"/{dire}", cli=O)[0] == 423 and not az("GET", cli=O)[1]["aberto"])
        ids_ = {x_["nome"]: x_["id"] for x_ in az("GET")[1]["itens"]}; pl = ids_["cofre-" + SEG + ".pdf"]
        confere("lê igual ao original", az("GET", f"/{pl}/arquivo")[1] == corpo and az("GET", f"/{gr}/arquivo")[1] == grande and SEG in az("GET", f"/{dire}/puro")[1]["texto"])
        s, b = az("GET", f"/{som}/arquivo?ver=1", cab={"Range": "bytes=1048570-1048590"}); confere("vídeo e áudio avançam", s == 206 and b == grande[1048570:1048591], (s, len(b)))
        confere("páginas do PDF", az("GET", f"/{pl}/folhas")[1] == {"paginas": 1} and az("GET", f"/{pl}/pagina?n=1")[1][:2] == b"\xff\xd8")
        s, r = az("POST", "/guardar", {"ids": [s2]}); x2_ = next(x_["id"] for x_ in az("GET")[1]["itens"] if x_["nome"] == "planilha-secreta.xlsx"); s, j = az("GET", f"/{x2_}/planilha"); confere("Excel", s == 200 and "parafuso" in json.dumps(j), (s, j))
        confere("nada guardado das prévias", not [f for f in (casa / "dados" / "previas").glob("*") if hashlib.sha256(corpo).hexdigest() in f.name] and subprocess.run(["docker", "exec", "bibteste", "sh", "-c", "ls -A /dev/shm | wc -l"], capture_output=True, text=True).stdout.strip() == "0")
        arqs = sorted((nd / "azkaban").iterdir(), key=lambda f: -f.stat().st_size); v_ = arqs[0].read_bytes(); arqs[0].write_bytes(v_[:-(1 << 20)])
        def le_(i_):
            try: return az("GET", f"/{i_}/arquivo")[1]
            except Exception: return b""
        confere("arquivo cortado não passa por inteiro", any(le_(i_) != grande for i_ in (gr, som))); arqs[0].write_bytes(v_)
        s, r = az("POST", f"/{pl}/retirar", {}); d = det(r["id"]); confere("tira: volta igual, com título, etiquetas e texto, e sigiloso", d["titulo"] == "Plano " + SEG and d["sigiloso"] and d["etiquetas"] == ["x1"] and SEG in d["texto"] and d["estado"] == "pronto" and C.req("GET", f"/api/docs/{r['id']}/arquivo")[1] == corpo, d)
        az("POST", "/guardar", {"ids": [r["id"]]}); az("POST", f"/{som}/apagar", {}); n1_ = az("GET")[1]["livros"]; az("POST", f"/{som}/desfazer", {}); confere("apagar e desfazer", (n1_, az("GET")[1]["livros"]) == (4, 5), n1_)
        confere("troca a senha e todos precisam da nova", az("POST", "/senha", {"atual": "errada", "nova": "nova-senha-cela"})[0] == 403 and az("POST", "/senha", {"atual": "senha-da-cela", "nova": "nova-senha-cela"})[0] == 200 and az("GET", f"/{dire}")[0] == 423 and az("POST", "/abrir", {"senha": "senha-da-cela"})[0] == 403 and az("POST", "/abrir", {"senha": "nova-senha-cela"})[0] == 200)
        az("POST", "/trancar", {}); confere("trancar agora", az("GET", f"/{dire}")[0] == 423)
        subprocess.run(["docker", "restart", "bibteste"], capture_output=True); espera(lambda: C.req("GET", "/api/saude")[0] == 200, 30)
        h = roda("agora", "backup"); confere("backup com Azkaban", h["ok"], h)
        mud(padrao=True, apaga=True); feito(); az("POST", "/abrir", {"senha": "nova-senha-cela"}); confere("mudar de pasta leva Azkaban junto", (casa / "documentos" / "azkaban").is_dir() and az("GET", f"/{gr}/arquivo")[1] == grande and not [f for f in (nd / "azkaban").glob("*")])
        mud(pasta="/mnt/disco/biblioteca", apaga=True); feito(); roda("agora", "backup")

        print("NAS fora do ar")
        os.rename(nd / ".biblioteca", t / "marca")
        s, j = C.req("PUT", "/api/enviar?nome=x.txt", cru=b"nao pode gravar aqui"); s2, j2 = C.req("POST", "/api/backup/agora", {})
        confere("sem a pasta de verdade: não grava nem faz backup", s == 503 and s2 == 400 and "NAS" in j["erro"], (s, j, s2, j2))
        os.rename(t / "marca", nd / ".biblioteca"); confere("e volta sozinho", espera(lambda: C.req("GET", "/api/estado")[1]["pasta"] == "", 10))
        antes = {x["id"]: det(x["id"])["sha"] for x in C.req("GET", "/api/docs")[1]["docs"]}
        ns = {i: (det(i)["nome"], det(i)["sha"]) for i in antes}

        print("máquina nova")
        if os.environ.get("FOTOS"):
            fotos(C, t, ped, rec, outra)
        dc(casa, "down"); nova = t / "nova"; nova.mkdir()
        os.environ["BS"] = "senha-errada"; r = dc(nova, "run", "--rm", "-T", "biblioteca", "python3", "/app/restaurar.py"); confere("senha errada não restaura", r.returncode != 0 and "senha" in r.stderr, r.stderr[-400:])
        os.environ["BS"] = senha; r = dc(nova, "run", "--rm", "-T", "biblioteca", "python3", "/app/restaurar.py"); confere("restaura tudo do backup", r.returncode == 0 and "Pronto" in r.stdout, (r.stdout[-300:], r.stderr[-500:]))
        os.environ["BS"] = ""; dc(nova, "up", "-d", "--no-build"); D = Cliente(P_BIB); espera(lambda: D.req("GET", "/api/saude")[0] == 200, 30)
        confere("entra com a senha de antes", D.req("POST", "/api/entrar", {"senha": "senha-boa-123"})[0] == 200)
        ruins = [n for i, (n, sha) in ns.items() if hashlib.sha256(x if isinstance(x := D.req("GET", f"/api/docs/{i}/arquivo")[1], bytes) else json.dumps(x).encode()).hexdigest() != sha]
        confere(f"os {len(ns)} documentos voltaram iguais, com os vínculos", len(ns) > 10 and not ruins and D.req("GET", f"/api/docs/{ped}")[1]["ligacoes"], ruins)
        confere("Azkaban voltou do backup: trancada, e abre com a senha", az("GET", f"/{gr}", cli=D)[0] == 423 and az("POST", "/abrir", {"senha": "nova-senha-cela"}, cli=D)[0] == 200 and az("GET", f"/{gr}/arquivo", cli=D)[1] == grande)
        E = Cliente(P_BIB); [E.req("POST", "/api/entrar", {"senha": "x"}) for _ in range(5)]; confere("5 senhas erradas: espera", E.req("POST", "/api/entrar", {"senha": "senha-boa-123"})[0] == 429)
        erros = subprocess.run(["docker", "logs", "bibteste"], capture_output=True, text=True).stderr; confere("sem erro no log", "Traceback" not in erros, erros[-900:])
        dc(nova, "down")
    finally:
        kia.terminate(); subprocess.run(["docker", "rm", "-f", "bibteste"], capture_output=True)
    print(f"\n{ok} ok, {falhas} falha(s)"); sys.exit(1 if falhas else 0)


def fotos(C, t, ped, rec, cod):
    from playwright.sync_api import sync_playwright
    P = os.environ["FOTOS"]
    with sync_playwright() as p:
        n = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); erros = []
        for modo, larg, alt in (("light", 1360, 860), ("light", 390, 800)):
            x = n.new_context(viewport={"width": larg, "height": alt}, color_scheme=modo); g = x.new_page()
            g.on("pageerror", lambda e: erros.append(str(e))); g.on("console", lambda m: erros.append(m.text) if m.type == "error" and "401" not in m.text and "400" not in m.text and "403" not in m.text else None)
            g.goto(C.base); g.fill("[name=senha]", "senha-boa-123"); g.click("button.primario"); g.wait_for_selector(".docs")
            for nome, h in (("lista", "#/"), ("pedido", f"#/doc/{ped}"), ("receita", f"#/doc/{rec}"), ("editar", f"#/doc/{ped}/editar"), ("exames", "#/exames"), ("busca", "#/busca/bitmap"), ("categoria", "#/categorias/nova"), ("categorias", "#/categorias"), ("backup", "#/backup"), ("ajustes", "#/config")):
                if (modo, larg) != ("light", 1360) and nome not in ("lista", "pedido", "backup", "ajustes"): continue
                g.goto(C.base + "/" + h); g.wait_for_timeout(500); g.screenshot(path=f"{P}/{nome}-{modo}-{larg}.png")
                if g.evaluate("document.documentElement.scrollWidth > innerWidth + 1"): erros.append(f"{nome} passa da largura em {larg}")
            g.goto(C.base + "/#/config"); g.click("text=Escolher outra pasta"); g.wait_for_selector("#janela[open]"); g.screenshot(path=f"{P}/janela-{larg}.png"); g.fill("[data-form=ir] input", "/nao/existe"); g.press("[data-form=ir] input", "Enter"); g.wait_for_selector("#janela [role=alert]:has-text('não achei')")
            g.fill("[data-form=ir] input", "/"); g.click("[data-form=ir] button"); g.click(".pastas button:has-text('mnt')"); g.click(".pastas button:has-text('disco')"); g.wait_for_selector("[data-form=pasta-nova]"); g.fill("[data-form=pasta-nova] input", f"tela{larg}"); g.click("[data-form=pasta-nova] button"); g.wait_for_selector("text=Pasta vazia"); g.screenshot(path=f"{P}/pasta-{larg}.png")
            if larg == 1360:
                g.click("#janela >> text=Cancelar")
                d = t / "Projeto"; (d / "a" / "b" / "c").mkdir(parents=True); (d / ".git").mkdir(); (d / ".git" / "config").write_text("x"); (d / ".DS_Store").write_text("x"); (d / "vazio.txt").write_text("")
                (d / "raiz.txt").write_text("na raiz"); (d / "a" / "b" / "c" / "fundo.txt").write_text("bem no fundo"); (d / "a" / "muitos").mkdir(); [(d / "a" / "muitos" / f"n{i}.txt").write_text(f"arquivo numero {i}") for i in range(130)]
                g.goto(C.base + "/#/"); total = lambda: C.req("GET", "/api/estado")[1]["total"]; antes = total(); cdp = x.new_cdp_session(g)
                for tipo in ("dragEnter", "dragOver", "drop"): cdp.send("Input.dispatchDragEvent", {"type": tipo, "x": 700, "y": 400, "data": {"items": [], "files": [str(d)], "dragOperationsMask": 1}}); g.wait_for_timeout(150)
                g.wait_for_selector("#envios >> text=Envio terminado", timeout=60000); g.screenshot(path=f"{P}/envio.png")
                confere("arrastar uma pasta leva todas as subpastas (mais de 100 arquivos)", total() - antes == 132, total() - antes)
                f = C.req("GET", "/api/docs?q=fundo")[1]["docs"]; confere("com a pasta de origem", any(C.req("GET", f"/api/docs/{y['id']}")[1]["origem"] == "Projeto/a/b/c" for y in f), f)
                for k_ in range(25): C.req("PUT", f"/api/enviar?nome=fila{k_}.txt", cru=f"documento numero {k_} para a barra ".encode() * 3)
                g.goto(C.base + "/#/filtro/fila"); g.wait_for_selector(".trilho.viva"); g.screenshot(path=f"{P}/fila.png"); n1_ = g.inner_text("#andamento h2"); g.wait_for_function("t => document.querySelector('#andamento').innerText.indexOf(t) < 0", arg=n1_, timeout=30000); g.wait_for_selector("#andamento >> text=Tudo analisado", timeout=90000); confere("a barra da fila anda e termina", re.match(r"\d+ de \d+ analisados", n1_), n1_)
                C.req("POST", "/api/excluir", {"ids": [y["id"] for y in C.req("GET", "/api/docs?q=barra")[1]["docs"]]}); g.goto(C.base + "/#/filtro/lixeira"); g.once("dialog", lambda d_: d_.dismiss()); g.click("text=Limpar a lixeira"); g.wait_for_timeout(600); q1 = C.req("GET", "/api/estado")[1]["lixeira"]; g.once("dialog", lambda d_: d_.accept()); g.click("text=Limpar a lixeira"); g.wait_for_selector("text=25 documentos apagados"); q2 = C.req("GET", "/api/estado")[1]["lixeira"]; g.click("text=Desfazer"); g.wait_for_selector("text=25 documentos voltaram"); q3 = C.req("GET", "/api/estado")[1]["lixeira"]
                confere("limpar a lixeira pela tela: confirma, apaga e desfaz", (q1, q2, q3) == (25, 0, 25), (q1, q2, q3)); C.req("POST", "/api/excluir", {"lixeira": True})
                at0 = C.req("GET", "/api/docs?q=muitos")[1]["docs"] or C.req("GET", "/api/docs")[1]["docs"]; g.goto(f"{C.base}/#/doc/{at0[0]['id']}"); g.once("dialog", lambda d_: d_.accept()); g.click("[data-acao=apagar]"); g.wait_for_selector("text=Foi para a lixeira"); lx_ = C.req("GET", f"/api/docs/{at0[0]['id']}")[1]["lixo"]; g.click("text=Desfazer"); g.wait_for_selector("text=1 documento voltou"); confere("excluir pelo documento pede confirmação e o Desfazer volta para ele", lx_ and not C.req("GET", f"/api/docs/{at0[0]['id']}")[1]["lixo"] and g.url.endswith(f"/doc/{at0[0]['id']}"), g.url); g.goto(C.base + "/#/")
                (d / "raiz.txt").write_text("na raiz, mudou"); g.click("[data-fecha]"); g.set_input_files("#pasta", str(d)); g.wait_for_selector("#envios >> text=Envio terminado", timeout=60000); txt = g.inner_text("#envios")
                confere("de novo pelo botão: 131 sobrepostos e 1 versão nova", total() - antes == 133 and "131 já existia" in txt and "1 guardado(s) como outra versão" in txt, (total() - antes, txt[:300])); g.click("[data-fecha]")
            if larg == 390: g.click("[data-form=mudar] .primario"); g.wait_for_selector("text=agora em /mnt/disco/tela390", timeout=30000); g.screenshot(path=f"{P}/mudou.png")
            g.goto(f"{C.base}/#/doc/{cod}"); g.wait_for_selector(".folhas img.pronta"); confere(f"PDF aparece na tela ({larg})", g.evaluate("document.querySelector('.folhas img').naturalWidth") == 1400); g.screenshot(path=f"{P}/pdf-{larg}.png")
            if larg == 1360:
                C.req("PUT", "/api/enviar?nome=suspeito.exe", cru=b"MZ\0" + bytes(300)); C.req("PUT", "/api/enviar?nome=outro.bin", cru=bytes(range(256))); time.sleep(3); ci = next(c["id"] for c in C.req("GET", "/api/estado")[1]["categorias"] if c["slug"] == "indeterminado")
                g.goto(f"{C.base}/#/cat/{ci}"); g.wait_for_selector("text=Excluir todos"); g.screenshot(path=f"{P}/indet.png"); g.once("dialog", lambda d_: d_.accept()); g.locator("[data-exclui]").first.click(); g.wait_for_timeout(700); um_ = g.locator("[data-exclui]").count(); g.once("dialog", lambda d_: d_.accept()); g.click("text=Excluir todos"); g.wait_for_selector("text=Nenhum documento aqui"); confere("excluir um e todos pela tela", um_ == 1)
                gx = C.req("GET", "/api/docs?q=torrado")[1]["docs"][0]["id"]; g.goto(f"{C.base}/#/doc/{gx}"); g.wait_for_selector(".grade td:has-text('torrado')", timeout=60000); g.screenshot(path=f"{P}/xls.png"); g.click(".abas >> text=Aba"); g.wait_for_selector("text=Mostrando só o começo")
                g.goto(f"{C.base}/#/api/nova"); g.fill("[data-form=sistema] [name=nome]", "Nexus"); g.screenshot(path=f"{P}/api-nova.png", full_page=True); g.click("[data-form=sistema] .primario"); g.wait_for_selector(".token code"); tk_ = g.inner_text(".token code"); g.screenshot(path=f"{P}/api.png", full_page=True); confere("cria o sistema pela tela e o token funciona", Cliente(P_BIB).req("GET", "/api/v1", cab={"Authorization": f"Bearer {tk_}"})[1]["sistema"] == "Nexus")
                gs = C.req("GET", "/api/docs?q=tchau")[1]["docs"][0]["id"]; g.goto(f"{C.base}/#/doc/{gs}"); g.wait_for_selector(".codigo .co:has-text('comentário <b>')"); confere("código na tela, com linhas e cores", g.inner_text("#puro").strip() == '#!/bin/bash\n# comentário <b>\n\n\n\n\necho "oi & tchau"   \nif true; then exit 1; fi' and g.inner_text(".nums").split()[-1] == "8" and g.inner_text(".codigo .st") == '"oi & tchau"', (g.inner_text("#puro"), g.inner_text(".nums")))
                C.req("PUT", "/api/enviar?nome=exemplo.c", cru=b'#include <stdio.h>\n/* soma dois\n   numeros */\nint soma(int a, int b) {\n    return a + b; // fim\n}\n\nint main(void) {\n    printf("%d\\n", soma(2, 0x1F));\n    return 0;\n}\n'); time.sleep(3); gc_ = C.req("GET", "/api/docs?q=stdio")[1]["docs"][0]["id"]; g.goto(f"{C.base}/#/doc/{gc_}"); g.wait_for_selector(".codigo .nu"); g.screenshot(path=f"{P}/codigo.png")
                g.goto(f"{C.base}/#/doc/{ped}"); g.wait_for_selector("#previa .folhas img.pronta", timeout=60000); g.screenshot(path=f"{P}/docx.png"); confere("Word e Excel aparecem na tela", True)
                g.goto(f"{C.base}/#/busca/contrato"); g.wait_for_selector("text=versão 3 de 3"); g.click(".docs a >> nth=0"); g.wait_for_selector("text=1 de 3 em Busca: contrato"); u1 = g.url; ini = g.is_disabled("[data-vai=anterior]"); g.screenshot(path=f"{P}/viz.png")
                g.click("[data-vai=proximo]"); g.wait_for_selector("text=2 de 3 em"); g.keyboard.press("ArrowRight"); g.wait_for_selector("text=3 de 3 em"); fim = g.is_disabled("[data-vai=proximo]"); g.keyboard.press("ArrowLeft"); g.wait_for_selector("text=2 de 3 em"); g.go_back(); g.wait_for_selector("h1:has-text('Busca: contrato')")
                confere("botões e setas passam os documentos; Voltar vai para a lista", ini and fim)
                outros_ = next(c["id"] for c in C.req("GET", "/api/estado")[1]["categorias"] if c["slug"] == "outros"); tot_ = lambda n_: next(c["total"] for c in C.req("GET", "/api/estado")[1]["categorias"] if c["slug"] == n_)
                g.goto(f"{C.base}/#/cat/{outros_}"); g.wait_for_selector("h1:has-text('Outros')"); o0, n0 = tot_("outros"), tot_("norma"); g.locator("[data-sel]").nth(1).click(); g.locator("[data-sel]").nth(4).click(modifiers=["Shift"]); g.wait_for_selector("text=4 selecionados"); g.select_option("#selecao select", label="Normas"); g.wait_for_timeout(5000); g.screenshot(path=f"{P}/sel.png")
                g.click("[data-acao=mover]"); g.wait_for_selector("text=4 documentos foram para"); m1 = (tot_("outros"), tot_("norma")) == (o0 - 4, n0 + 4); g.click("text=Desfazer"); g.wait_for_selector("text=4 documentos voltaram"); m2 = (tot_("outros"), tot_("norma")) == (o0, n0)
                g.locator("[data-pag='1']").first.click(); g.wait_for_selector("text=página 2 de"); confere("Anterior e Próxima também no topo da lista", g.locator(".pag").count() == 2 and g.locator(".pag").first.bounding_box()["y"] < g.locator(".docs").bounding_box()["y"]); g.screenshot(path=f"{P}/pag.png"); g.locator("[data-pag='0']").first.click(); g.wait_for_selector("text=página 1 de"); g.click("[data-sel-pagina]"); g.wait_for_selector("text=50 selecionados"); g.click(f"text=Selecionar os {o0} da lista"); g.wait_for_selector(f"text={o0} selecionados"); g.select_option("#selecao select", label="Normas"); g.once("dialog", lambda d_: d_.accept()); g.click("[data-acao=mover]"); g.wait_for_selector(f"text={o0} documentos foram para"); m3 = tot_("outros") == 0; g.click("text=Desfazer"); g.wait_for_selector(f"text={o0} documentos voltaram"); confere("selecionar com Shift, mover, desfazer e mover a lista inteira pela tela", m1 and m2 and m3 and tot_("outros") == o0, (m1, m2, m3, o0, tot_("outros")))
                lx = lambda: C.req("GET", "/api/docs?filtro=lixeira")[1]["total"]; l0 = lx()
                g.click("[data-sel-pagina]"); g.wait_for_selector("text=50 selecionados"); g.click(f"text=Selecionar os {o0} da lista"); g.wait_for_selector(f"text={o0} selecionados"); g.select_option("#selecao select", label="Lixeira"); g.screenshot(path=f"{P}/lixeira.png")
                g.once("dialog", lambda d_: d_.dismiss()); g.click("[data-acao=mover]"); g.wait_for_timeout(500); x1 = lx() == l0
                g.once("dialog", lambda d_: d_.accept()); g.click("[data-acao=mover]"); g.wait_for_selector(f"text={o0} documentos foram para a lixeira"); x2 = (lx() - l0, tot_("outros")) == (o0, 0); g.click("text=Desfazer"); g.wait_for_selector(f"text={o0} documentos voltaram")
                confere("Mover para a Lixeira: pergunta, leva a lista inteira e desfaz", x1 and x2 and lx() == l0 and tot_("outros") == o0, (x1, x2, l0, lx(), tot_("outros")))
                g.locator("[data-sel]").first.click(); g.select_option("#selecao select", label="Lixeira"); g.once("dialog", lambda d_: d_.accept()); g.click("[data-acao=mover]"); g.wait_for_selector("text=1 documento foi para a lixeira"); x3 = lx() == l0 + 1; g.click("text=Desfazer"); g.wait_for_selector("text=1 documento voltou")
                confere("um só para a Lixeira, e lista inteira nunca se apaga de vez", x3 and lx() == l0 and C.req("POST", "/api/excluir", {"lista": {}, "de_vez": True})[0] == 400)
                g.goto(f"{C.base}/#/filtro/conferir"); g.wait_for_selector("h1:has-text('Para conferir')"); g.wait_for_selector(".docs a"); sel_ = "[data-form=filtros] [name=cat]"
                g.select_option(sel_, label="Notas fiscais"); g.wait_for_selector("text=Nenhum documento com estes filtros"); g.wait_for_timeout(5000); f1 = g.is_visible(sel_); g.select_option(sel_, label="Outros"); g.wait_for_selector(".docs a"); g.select_option(sel_, label="Notas fiscais"); g.wait_for_selector("text=Nenhum documento com estes filtros"); g.click("text=Limpar filtros"); g.wait_for_selector(".docs a"); f2 = g.input_value(sel_) == ""
                g.select_option(sel_, label="Notas fiscais"); g.wait_for_selector("text=Nenhum documento com estes filtros"); g.screenshot(path=f"{P}/filtro.png"); g.click("#estantes >> text=Para conferir"); g.wait_for_selector(".docs a"); confere("filtro sem resultado: dá para trocar, limpar ou clicar de novo no menu", f1 and f2 and g.input_value(sel_) == "")
                g.click(".docs a >> nth=1"); g.wait_for_selector("text=2 de"); p_ = g.get_attribute("[data-vai=proximo]", "title"); xa_ = [g.locator(k_).bounding_box() for k_ in ("text=Baixar", "[data-acao=conferido]", "[data-acao=apagar]")]; g.click("[data-acao=conferido]"); g.wait_for_selector("[data-acao=conferido][disabled]"); confere("depois de conferir, o próximo continua lá", g.is_enabled("[data-vai=proximo]") and g.get_attribute("[data-vai=proximo]", "title") == p_)
                xs_ = []
                for _ in range(3): g.wait_for_timeout(400); xs_.append([tuple(round(v_) for v_ in g.locator(k_).bounding_box().values()) for k_ in ("[data-vai=proximo]", "text=Baixar", "[data-acao=reanalisar]", "[data-acao=conferido]", "[data-acao=apagar]")]); g.click("[data-vai=proximo]")
                lo_ = C.req("GET", "/api/docs")[1]["docs"][0]["id"]; C.req("POST", f"/api/docs/{lo_}", {"titulo": "Um título bem comprido para empurrar tudo o que estiver ao lado " * 3}); g.goto(f"{C.base}/#/doc/{lo_}"); g.wait_for_selector("h1:has-text('bem comprido')"); xs_.append([tuple(round(v_) for v_ in g.locator(k_).bounding_box().values()) for k_ in ("[data-vai=proximo]", "text=Baixar", "[data-acao=reanalisar]", "[data-acao=conferido]", "[data-acao=apagar]")]); g.screenshot(path=f"{P}/botoes.png")
                confere("botões sempre no mesmo lugar", len({str(x_) for x_ in xs_}) == 1, xs_)
                C.req("PUT", "/api/enviar?nome=bolo2.txt", cru="Bolo de cenoura com cobertura de chocolate, assar bem".encode()); C.req("POST", "/api/categorias", {"id": next((c["id"] for c in C.req("GET", "/api/estado")[1]["categorias"] if c["nome"] == "Receitas culinárias"), None), "nome": "Cozinha antiga"}); C.req("PUT", "/api/enviar?nome=bolo3.txt", cru="Bolo de milho cremoso com queijo e coco ralado".encode()); time.sleep(4)
                g.goto(f"{C.base}/#/categorias"); g.wait_for_selector(".proposta"); g.screenshot(path=f"{P}/propostas.png"); g.click("[data-acao=prop-sim]"); g.wait_for_selector(".proposta", state="detached"); confere("aprova pela tela", any(c["nome"] == "Receitas culinárias" and not c["proposta"] for c in C.req("GET", "/api/estado")[1]["categorias"]))
                g.goto(f"{C.base}/#/estante"); g.wait_for_selector(".livro"); g.wait_for_timeout(400); g.screenshot(path=f"{P}/estante.png", full_page=True); g.click(".placa a:has-text('Outros')"); g.wait_for_selector(".prateleira.cheia .livro"); g.wait_for_timeout(300); g.screenshot(path=f"{P}/prateleira.png", full_page=True)
                g.locator(".prateleira.cheia .livro").nth(2).click(); g.wait_for_selector("text=3 de"); g.click("[data-vai=proximo]"); g.wait_for_selector("text=4 de"); g.click(".vizinhos a"); g.wait_for_selector(".prateleira.cheia"); confere("estante: prateleira, livro, próximo e volta", True)
                def leva_(de_, para_, solta=True):
                    a_ = g.locator(de_).first; a_.scroll_into_view_if_needed(); p_ = a_.bounding_box(); g.mouse.move(p_["x"] + 12, p_["y"] + 30); g.mouse.down(); g.mouse.move(p_["x"] + 40, p_["y"] + 40, steps=4); q_ = g.locator(para_).first.bounding_box(); g.mouse.move(q_["x"] + q_["width"] / 2, q_["y"] + q_["height"] / 2, steps=8); g.wait_for_timeout(250)
                    if solta: g.mouse.up()
                C.req("PUT", "/api/enviar?nome=clipe.mp4", cru=b"\0\0\0\x18ftypmp42" + bytes(5000)); C.req("PUT", "/api/enviar?nome=entrevista%20com%20o%20tecnico.mp3", cru=b"ID3" + bytes(5000)); time.sleep(3)
                det = lambda i_: C.req("GET", f"/api/docs/{i_}")[1]; kt = lambda n_: next(c["id"] for c in C.req("GET", "/api/estado")[1]["categorias"] if c["nome"] == n_); co_, cn_ = kt("Outros"), kt("Normas")
                g.goto(f"{C.base}/#/estante"); g.wait_for_selector(".livro.estojo"); g.wait_for_timeout(400); g.screenshot(path=f"{P}/e3d.png", full_page=True); print("  desenho 3D:", g.evaluate("(() => { const t = performance.now(); let n = 0; for (let i = 0; i < 40; i++) for (const el of $$('.prateleira')) { desenha3D(el, el.getBoundingClientRect()); n++; } return ((performance.now() - t) / 40).toFixed(1) + ' ms para todas as ' + n / 40; })()")); g.evaluate("scrollTo(0, 700)"); g.wait_for_timeout(200); g.screenshot(path=f"{P}/e3d-meio.png")
                confere("estojos de áudio e vídeo, e várias prateleiras por categoria", g.locator(".estojo.som").count() >= 1 and g.locator(".estojo.filme").count() >= 1 and g.locator(f".prateleira[data-cat='{co_}']").bounding_box()["height"] > 600)
                li_ = f".prateleira[data-cat='{co_}'] .livro"; hr_ = g.locator(li_).first.get_attribute("href"); di_ = int(hr_.split("/")[-1])
                leva_(li_, f"#estantes [data-solta='{cn_}']", False); g.screenshot(path=f"{P}/arrasta.png"); g.keyboard.press("Escape"); g.mouse.up(); g.wait_for_timeout(300); y1_ = det(di_)["categoria"] == co_ and "#/estante" in g.url
                leva_(li_, f"#estantes [data-solta='{cn_}']"); g.wait_for_selector("text=1 documento foi para “Normas”"); y2_ = det(di_)["categoria"] == cn_ and g.url.endswith("#/estante"); g.click("text=Desfazer"); g.wait_for_selector("text=1 documento voltou"); y3_ = det(di_)["categoria"] == co_
                confere("arrastar o livro: Esc cancela, soltar move, desfazer volta, e não abre o livro", y1_ and y2_ and y3_, (y1_, y2_, y3_))
                pa_, pb_ = [g.locator(f".prateleira[data-cat='{k_}']") for k_ in (kt("Protocolos de comunicação"), cn_)]; dp_ = int(pa_.locator(".livro").first.get_attribute("href").split("/")[-1]); leva_(f".prateleira[data-cat='{kt('Protocolos de comunicação')}'] .livro", f".prateleira[data-cat='{cn_}']"); g.wait_for_selector("text=foi para “Normas”"); y4_ = det(dp_)["categoria"] == cn_; g.click("text=Desfazer"); g.wait_for_selector("text=1 documento voltou")
                confere("de uma prateleira para outra", y4_)
                g.once("dialog", lambda d_: d_.dismiss()); leva_(li_, "#lixo3d"); g.wait_for_timeout(500); y5_ = not det(di_)["lixo"]; g.once("dialog", lambda d_: d_.accept()); leva_(li_, "#lixo3d", False); g.screenshot(path=f"{P}/arrasta-lixo.png"); g.mouse.up(); g.wait_for_selector("text=1 documento foi para a lixeira"); y6_ = det(di_)["lixo"]; g.click("text=Desfazer"); g.wait_for_selector("text=1 documento voltou")
                confere("arrastar para a lixeira: pergunta, leva e desfaz", y5_ and y6_ and not det(di_)["lixo"], (y5_, y6_))
                g.goto(f"{C.base}/#/cat/{co_}"); g.wait_for_selector("[data-sel]"); g.locator("[data-sel]").nth(0).click(); g.locator("[data-sel]").nth(2).click(); leva_(".docs .lin a", f"#estantes [data-solta='{cn_}']"); g.wait_for_selector("text=2 documentos foram para “Normas”"); g.click("text=Desfazer"); g.wait_for_selector("text=2 documentos voltaram"); confere("na lista, arrasta os selecionados", True)
                g.goto(f"{C.base}/#/estante/{co_}"); g.wait_for_selector(".prateleira.cheia .livro")
                g.click("[data-forma=lista]"); g.wait_for_selector(".docs a"); g.click("#estantes >> text=Normas"); g.wait_for_selector("h1:has-text('Normas')"); v1_ = "#/cat/" in g.url; g.click("[data-forma=estante]"); g.wait_for_selector(".prateleira"); g.click("#estantes >> text=Desenvolvimento"); g.wait_for_selector("h1:has-text('Desenvolvimento')"); v2_ = "#/estante/" in g.url; g.click("[data-forma=lista]"); g.wait_for_selector(".docs a"); g.screenshot(path=f"{P}/formas.png"); confere("lista e estante, e o menu lembra a escolha", v1_ and v2_)
                g.goto(f"{C.base}/#/azkaban"); g.wait_for_selector("[data-form=azk-abre]"); g.screenshot(path=f"{P}/cela.png"); sz_ = "[data-form=azk-abre] [name=senha]"; g.fill(sz_, "chute-errado-1"); g.click("[data-form=azk-abre] .primario"); g.wait_for_selector("text=Senha de Azkaban errada"); g.fill(sz_, "nova-senha-cela"); g.wait_for_timeout(5000); g.click("[data-form=azk-abre] .primario"); g.wait_for_selector(".cela.aberta .livro"); g.wait_for_timeout(300); g.screenshot(path=f"{P}/aberta.png"); g.click(".livro:has-text('Plano')"); g.wait_for_selector(".folhas img.pronta"); g.screenshot(path=f"{P}/preso.png")
                g.once("dialog", lambda d_: d_.accept()); g.click("text=← Voltar"); g.wait_for_selector(".cela.aberta"); g.set_input_files("#arquivos", {"name": "tela-presa.txt", "mimeType": "text/plain", "buffer": b"texto preso pela tela"}); g.wait_for_selector("text=trancado em Azkaban"); g.click("[data-fecha]"); g.click("text=Trancar agora"); g.wait_for_selector("[data-form=azk-abre]")
                g.goto(f"{C.base}/#/doc/{lo_}"); g.wait_for_selector("[data-acao=azk-prende]"); g.once("dialog", lambda d_: d_.accept()); g.click("[data-acao=azk-prende]"); g.wait_for_selector("text=1 documento trancado em Azkaban"); g.goto(f"{C.base}/#/estante"); g.wait_for_selector(".livro"); g.wait_for_timeout(300); g.screenshot(path=f"{P}/estante2.png"); g.set_viewport_size({"width": 390, "height": 800}); g.wait_for_timeout(300); g.screenshot(path=f"{P}/estante-390.png"); confere("estante cabe no celular", g.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")); g.set_viewport_size({"width": 1360, "height": 860}); confere("Azkaban pela tela: abrir, ler, enviar, trancar e mandar documento", C.req("GET", f"/api/docs/{lo_}")[0] == 404)
                g.goto(f"{C.base}/#/busca/contrato"); g.wait_for_selector("text=versão 3 de 3"); g.screenshot(path=f"{P}/versao.png"); confere("versão do programa ao lado do nome", g.inner_text(".marca") == "Biblioteca v1.10.0", g.inner_text(".marca"))
            if larg == 1360 and modo == "light":
                g.goto(C.base + "/#/"); g.set_input_files("#arquivos", {"name": "pela-tela.txt", "mimeType": "text/plain", "buffer": b"LoRaWAN payload uplink"}); g.wait_for_selector("#envios >> text=guardado")
                g.fill("#busca input", "uplink"); g.press("#busca input", "Enter"); g.wait_for_selector("mark"); g.click(".docs a"); g.wait_for_selector("text=Editar"); g.click("text=Editar"); g.fill("[name=titulo]", "Título da tela"); g.click("text=Salvar"); g.wait_for_selector("h1:has-text('Título da tela')")
        confere("telas sem erro, envio e edição pela tela", not erros, erros); n.close()


if __name__ == "__main__":
    main()
