"""Conversa com a K-ia (POST /api/analisar, da 6.7.74 em diante)."""
import json, time, urllib.error, urllib.request
import banco

ESPERA = 8


class Fora(RuntimeError):
    """Não deu agora; tenta de novo mais tarde."""


class Devagar(Fora):
    """Passou do limite de pedidos por minuto da K-ia."""


def config():
    return {"url": "", "token": "", "modo": "misto", **(banco.le("kia") or {})}


def _pede(metodo, corpo=None, tempo=600, c=None):
    c = c or config()
    if not c["url"] or not c["token"]:
        raise Fora("a K-ia ainda não foi ligada (Configurações → K-ia)")
    req = urllib.request.Request(c["url"].rstrip("/") + "/api/analisar", method=metodo, data=json.dumps(corpo).encode() if corpo else None,
                                 headers={"Authorization": f"Bearer {c['token']}", "Content-Type": "application/json", "User-Agent": f"Biblioteca/{banco.VERSAO}"})
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r:
            return json.loads(r.read(4_000_000))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read(4000)).get("erro") or ""
        except (ValueError, AttributeError):
            msg = ""
        if e.code == 429:
            raise Devagar(msg or "a K-ia pediu para ir mais devagar")
        if e.code == 401:
            msg = "a K-ia não aceitou o token"
        if e.code == 404:
            msg = "esta K-ia é anterior à 6.7.74: atualize"
        raise Fora(msg or f"a K-ia respondeu HTTP {e.code}")
    except (OSError, ValueError) as e:
        raise Fora(f"a K-ia não respondeu ({getattr(e, 'reason', None) or e})")


def estado(c=None):
    return _pede("GET", tempo=20, c=c)


def analisa(instrucao, texto, so_local):
    for vez in range(16):
        try:
            return _pede("POST", {"instrucao": instrucao, "texto": texto, "so_local": so_local, "json": True})
        except Devagar:
            if vez == 15:
                raise
            time.sleep(ESPERA)                                    # espera a vez aqui mesmo, em vez de mandar o documento para o fim da fila
