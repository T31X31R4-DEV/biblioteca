"""Banco da Biblioteca (SQLite + FTS5) e lugares onde as coisas ficam.
O banco mora em /dados, no disco da máquina: SQLite em pasta de rede (NAS) corrompe. Os documentos moram em /arquivos, que pode ser NAS."""
import json, os, pathlib, secrets, sqlite3, threading, time, zoneinfo

VERSAO = "1.10.0"
DADOS = pathlib.Path(os.environ.get("DADOS", "/dados"))
ARQUIVOS = pathlib.Path(os.environ.get("ARQUIVOS", "/arquivos"))
ENTRADA = pathlib.Path(os.environ.get("ENTRADA", "/entrada"))
MARCA = ".biblioteca"
mudando = {}                                                       # preenchido enquanto os documentos mudam de pasta
_local, _trava = threading.local(), threading.RLock()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS sessoes (id TEXT PRIMARY KEY, criado REAL, visto REAL);
CREATE TABLE IF NOT EXISTS categorias (id INTEGER PRIMARY KEY, slug TEXT UNIQUE, nome TEXT, descricao TEXT DEFAULT '', palavras TEXT DEFAULT '',
  campos TEXT DEFAULT '', sigiloso INTEGER DEFAULT 0, papel TEXT DEFAULT '', cor TEXT DEFAULT '#64748b', ordem INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY, nome TEXT, ext TEXT, tamanho INTEGER, sha TEXT UNIQUE, caminho TEXT, criado REAL, data_doc TEXT,
  titulo TEXT DEFAULT '', resumo TEXT DEFAULT '', categoria INTEGER, confianca REAL DEFAULT 0, metodo TEXT DEFAULT '', modelo TEXT DEFAULT '', pessoa TEXT DEFAULT '',
  campos TEXT DEFAULT '{}', exames TEXT DEFAULT '[]', etiquetas TEXT DEFAULT '[]', paginas INTEGER, leitura TEXT DEFAULT '', estado TEXT DEFAULT 'fila', erro TEXT DEFAULT '',
  conferir INTEGER DEFAULT 0, sigiloso INTEGER DEFAULT 0, travado TEXT DEFAULT '[]', ia_pendente INTEGER DEFAULT 0, tentativas INTEGER DEFAULT 0, proxima REAL DEFAULT 0, lixo REAL);
CREATE INDEX IF NOT EXISTS i_docs_cat ON docs (categoria, lixo);
CREATE INDEX IF NOT EXISTS i_docs_estado ON docs (estado, proxima);
CREATE TABLE IF NOT EXISTS vinculos (pedido INTEGER, resultado INTEGER, estado TEXT, exames TEXT DEFAULT '[]', motivo TEXT DEFAULT '', criado REAL, PRIMARY KEY (pedido, resultado));
CREATE VIRTUAL TABLE IF NOT EXISTS busca USING fts5(titulo, nome, etiquetas, resumo, campos, texto, tokenize="unicode61 remove_diacritics 2");
"""

# palavras: separadas por vírgula. "*" na frente = pesa o triplo; ".py" = extensão do arquivo.
INICIAIS = [
    ("receita", "Receitas médicas", "Receita ou prescrição de medicamentos feita por médico ou dentista, com remédio, dose e modo de usar.",
     "*receituário, *receita médica, *receita de controle especial, *prescrição, *uso oral, *uso contínuo, *uso interno, posologia, comprimido, comprimidos, cápsula, gotas, tomar, via oral, de 8 em 8 horas, de 12 em 12 horas, mg, crm, cro, farmacêutico",
     "médico, CRM, medicamentos e doses, validade", 1, "", "#0f8a7e"),
    ("pedido-exame", "Pedidos de exames", "Solicitação ou guia de exames feita por médico: lista o que deve ser feito, ainda sem resultados.",
     "*solicito, *pedido de exame, *pedido de exames, *solicitação de exame, *solicitação de exames, *requisição de exames, *guia de serviço profissional, *guia de sp/sadt, *sadt, *indicação clínica, exames laboratoriais, hipótese diagnóstica, cid, convênio, crm",
     "médico, CRM, indicação clínica, convênio", 1, "pedido", "#c2571a"),
    ("resultado-exame", "Resultados de exames", "Laudo ou resultado de exame de laboratório ou de imagem, com valores medidos, valores de referência ou conclusão.",
     "*valores de referência, *valor de referência, *intervalo de referência, *resultado do exame, *laudo, *data da coleta, *material: sangue, *material: soro, *liberado em, *método:, impressão diagnóstica, conclusão, laboratório, resultado, mg/dl, coleta, biomédico, responsável técnico, crbm",
     "laboratório, médico solicitante, data da coleta, valores alterados", 1, "resultado", "#a3265f"),
    ("protocolo", "Protocolos de comunicação", "Especificação de protocolo, interface ou API: mensagens, campos, bits, comandos, portas, handshake.",
     "*protocolo de comunicação, *protocolo, *iso 8583, *bitmap, *handshake, *modbus, *mqtt, *rs-232, *rs-485, *lorawan, *especificação de interface, *request for comments, mensagem, payload, checksum, crc, byte, bits, header, timeout, tcp, udp, serial, baud, ack, nak, frame, endpoint, protocol, message, field",
     "protocolo, versão, organização", 0, "", "#2563b8"),
    ("norma", "Normas", "Norma técnica, regulamento, resolução ou padrão oficial (ABNT, ISO, IEC, NR, IEEE, resolução de agência).",
     "*abnt, *nbr, *norma técnica, *norma brasileira, *norma regulamentadora, *international standard, *iec, *resolução normativa, *portaria, *instrução normativa, *esta norma, escopo, referências normativas, termos e definições, requisitos, conformidade, vigência, iso, ieee, comitê, shall",
     "número da norma, órgão, ano, situação", 0, "", "#6b4bb8"),
    ("desenvolvimento", "Desenvolvimento", "Documento de projeto de software ou hardware: arquitetura, requisitos, manual técnico, datasheet, esquema, README, plano.",
     "*arquitetura, *requisitos funcionais, *caso de uso, *diagrama, *datasheet, *docker, *changelog, *readme, *firmware, *manual do desenvolvedor, *esquemático, instalação, configuração, versão, servidor, banco de dados, api, deploy, módulo, projeto, sistema, pinout, .md, .drawio, .kicad_sch, .sch",
     "projeto, versão, tecnologia", 0, "", "#3b6b2f"),
    ("codigo", "Exemplos de código", "Código-fonte, script ou trecho de programa para consulta.",
     ".py, .c, .h, .cpp, .hpp, .cc, .ino, .js, .ts, .jsx, .tsx, .java, .kt, .go, .rs, .cs, .php, .rb, .sh, .ps1, .bat, .sql, .asm, .s, .swift, .lua, .pl, .r, .ipynb, .vue, .css, .dockerfile, *#include, *def , *import , *function(, *public class, *#!/bin, *select * from, return, void, const, println, exemplo de código",
     "linguagem, o que faz, bibliotecas", 0, "", "#8a6a00"),
    ("midia", "Áudio e vídeo", "Gravações, músicas e vídeos.", "", "", 0, "", "#b8447e"),
    ("indeterminado", "Indeterminados", "Arquivos binários que não reconheço: podem ser programas ou estar disfarçados. Ficam separados, fora da busca e da lista geral.", "", "", 1, "", "#c0392b"),
    ("outros", "Outros", "Nada do que está acima.", "", "", 0, "", "#64748b"),
]


def con():
    c = getattr(_local, "c", None)
    if c is None:
        c = _local.c = sqlite3.connect(DADOS / "biblioteca.db", timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL"); c.execute("PRAGMA secure_delete=ON")      # o que se apaga vira zero no disco
    return c


def q(sql, a=()):
    return [dict(r) for r in con().execute(sql, a).fetchall()]


def um(sql, a=()):
    r = con().execute(sql, a).fetchone()
    return dict(r) if r else None


def x(sql, a=()):
    with _trava:
        return con().execute(sql, a)


class transacao:
    def __enter__(self):
        _trava.acquire()
        try:
            con().execute("BEGIN IMMEDIATE")
        except BaseException:
            _trava.release(); raise

    def __exit__(self, t, v, tb):
        try:
            con().execute("ROLLBACK" if t else "COMMIT")
        finally:
            _trava.release()


def le(chave, padrao=None):
    r = um("SELECT valor FROM config WHERE chave=?", (chave,))
    return json.loads(r["valor"]) if r else padrao


def grava(chave, valor):
    x("INSERT INTO config VALUES (?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor", (chave, json.dumps(valor, ensure_ascii=False)))


PADRAO = {"max_mb": 2048, "entrada": True, "ocr_idiomas": "por+eng", "ocr_paginas": 150, "lixeira_dias": 30, "fuso": "America/Sao_Paulo", "proxy": False, "propostas": True}


def ajustes():
    """O que se muda na aba Configurações. Vale na hora, sem reiniciar."""
    return {**PADRAO, **(le("ajustes") or {})}


def salva_ajustes(j):
    a = ajustes()
    for k, de, ate, nome in (("max_mb", 1, 20480, "tamanho máximo"), ("ocr_paginas", 1, 2000, "páginas de OCR"), ("lixeira_dias", 1, 3650, "dias na lixeira")):
        if k in j:
            v = int(j[k])
            if not de <= v <= ate:
                raise ValueError(f"{nome}: use de {de} a {ate}")
            a[k] = v
    if j.get("ocr_idiomas") in ("por+eng", "por", "eng"):
        a["ocr_idiomas"] = j["ocr_idiomas"]
    if "fuso" in j:
        if j["fuso"] not in zoneinfo.available_timezones():
            raise ValueError("fuso horário desconhecido")
        a["fuso"] = j["fuso"]
    for k in ("entrada", "proxy", "propostas"):
        if k in j:
            a[k] = bool(j[k])
    grava("ajustes", a); fuso()
    return a


def fuso():
    os.environ["TZ"] = ajustes()["fuso"]
    time.tzset()


def inicia():
    global ARQUIVOS
    DADOS.mkdir(parents=True, exist_ok=True)
    os.chmod(DADOS, 0o700)
    con().executescript(ESQUEMA)
    if "origem" not in [c["name"] for c in q("PRAGMA table_info(docs)")]:      # 1.2.0: a pasta de onde o arquivo veio
        x("ALTER TABLE docs ADD COLUMN origem TEXT DEFAULT ''")
    novo = not um("SELECT 1 FROM categorias")
    for i, (slug, nome, desc, pal, campos, sig, papel, cor) in enumerate(INICIAIS):
        if novo or slug in ("midia", "indeterminado") and not um("SELECT 1 FROM categorias WHERE slug=?", (slug,)):
            x("INSERT INTO categorias (slug,nome,descricao,palavras,campos,sigiloso,papel,cor,ordem) VALUES (?,?,?,?,?,?,?,?,?)",
              (slug, nome, desc, pal, campos, sig, papel, cor, {"outros": 9999, "midia": 9998, "indeterminado": 10000}.get(slug, i)))
    tem = [c["name"] for c in q("PRAGMA table_info(docs)")]        # 1.7.0: API para outros sistemas
    for col, tipo in (("mudou", "REAL DEFAULT 0"), ("pessoal", "INTEGER"), ("liberado", "INTEGER DEFAULT 0"),
                      ("lote", "INTEGER"), ("lixo_antes", "REAL"), ("apagar", "REAL")):      # 1.8.0: exclusão com desfazer
        if col not in tem:
            x(f"ALTER TABLE docs ADD COLUMN {col} {tipo}")
    if "proposta" not in [c["name"] for c in q("PRAGMA table_info(categorias)")]:      # 1.9.0: categoria criada pela K-ia, esperando você aprovar
        x("ALTER TABLE categorias ADD COLUMN proposta INTEGER DEFAULT 0")
    con().executescript("""
CREATE TABLE IF NOT EXISTS cofre (id INTEGER PRIMARY KEY, caminho TEXT, sha TEXT, tamanho INTEGER, criado REAL, cartao BLOB, resto BLOB, apagar REAL);
CREATE TABLE IF NOT EXISTS apps (id INTEGER PRIMARY KEY, nome TEXT, token TEXT UNIQUE, categorias TEXT DEFAULT '[]', restritos INTEGER DEFAULT 0, baixar INTEGER DEFAULT 0, ativo INTEGER DEFAULT 1, criado REAL, mudou REAL DEFAULT 0, visto REAL, usos INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS apagados (id INTEGER, quando REAL);
CREATE INDEX IF NOT EXISTS i_docs_mudou ON docs (mudou, id);
CREATE TRIGGER IF NOT EXISTS t_docs_novo AFTER INSERT ON docs BEGIN UPDATE docs SET mudou=unixepoch('subsec') WHERE id=new.id; END;
CREATE TRIGGER IF NOT EXISTS t_docs_muda AFTER UPDATE OF titulo, resumo, categoria, data_doc, campos, exames, etiquetas, pessoa, sigiloso, pessoal, liberado, lixo, leitura ON docs
  WHEN (old.titulo, old.resumo, old.categoria, old.data_doc, old.campos, old.exames, old.etiquetas, old.pessoa, old.sigiloso, old.pessoal, old.liberado, old.lixo, old.leitura)
   IS NOT (new.titulo, new.resumo, new.categoria, new.data_doc, new.campos, new.exames, new.etiquetas, new.pessoa, new.sigiloso, new.pessoal, new.liberado, new.lixo, new.leitura)
  BEGIN UPDATE docs SET mudou=unixepoch('subsec') WHERE id=new.id; END;
CREATE TRIGGER IF NOT EXISTS t_docs_pronto AFTER UPDATE OF estado ON docs WHEN new.estado='pronto' AND old.estado<>'pronto' BEGIN UPDATE docs SET mudou=unixepoch('subsec') WHERE id=new.id; END;
CREATE TRIGGER IF NOT EXISTS t_docs_fim AFTER DELETE ON docs BEGIN INSERT INTO apagados VALUES (old.id, unixepoch('subsec')); END;
CREATE TRIGGER IF NOT EXISTS t_cat_sigilo AFTER UPDATE OF sigiloso ON categorias WHEN old.sigiloso<>new.sigiloso BEGIN UPDATE docs SET mudou=unixepoch('subsec') WHERE categoria=new.id; END;
UPDATE docs SET mudou=criado WHERE mudou=0;
""")
    x("CREATE INDEX IF NOT EXISTS i_docs_nome ON docs (nome, origem)")
    if not le("tipos"):                                            # 1.3.0: o que já estava guardado passa pela mesma peneira
        x("UPDATE docs SET estado='fila', ia_pendente=0 WHERE lixo IS NULL AND (leitura LIKE 'formato sem texto%' OR leitura LIKE 'lista dos%' OR leitura LIKE 'não consegui ler%')")
        grava("tipos", 1)
    x("UPDATE docs SET estado=CASE WHEN estado='analisando' AND leitura<>'' THEN 'lido' ELSE 'fila' END WHERE estado IN ('lendo','analisando')")          # a máquina caiu no meio
    x("UPDATE docs SET ia_pendente=0 WHERE estado='fila' AND leitura=''"); x("UPDATE docs SET proxima=0 WHERE ia_pendente=1")
    if le("pasta"):                                                # escolhida na aba Configurações
        ARQUIVOS = pathlib.Path(le("pasta"))
    fuso(); marca()


# ------------------------------------------------ a pasta dos documentos está mesmo lá?
def marca():
    """Põe a marca na pasta na primeira vez. Depois, pasta sem a marca = NAS desmontado: não grava nem faz backup de pasta vazia."""
    ident = le("marca")
    f = ARQUIVOS / MARCA
    try:
        if not ident:
            ident = f.read_text().strip() if f.exists() else secrets.token_hex(8)
            if not f.exists():
                f.write_text(ident)
            grava("marca", ident)
    except OSError:
        pass


def arquivos_ok():
    """'' se está tudo bem; senão, o motivo."""
    if mudando:
        return "os documentos estão mudando de pasta; espere terminar"
    try:
        if (ARQUIVOS / MARCA).read_text().strip() != le("marca"):
            return "a pasta dos documentos não é a desta biblioteca (a marca é outra)"
        if not os.access(ARQUIVOS, os.W_OK):
            return "sem permissão de escrita na pasta dos documentos"
        return ""
    except FileNotFoundError:
        if not le("marca"):
            marca()
            return "" if (ARQUIVOS / MARCA).exists() else "não consegui gravar na pasta dos documentos"
        return "a pasta dos documentos está vazia ou desmontada (o NAS está ligado?)"
    except OSError as e:
        return f"a pasta dos documentos não responde ({e.strerror})"



def agora():
    return time.time()
