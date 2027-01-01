"""Traz a Biblioteca de volta numa máquina nova:  docker compose run --rm biblioteca python3 /app/restaurar.py"""
import getpass, os, sqlite3, sys, time
import backup, banco

banco.inicia()
if banco.um("SELECT 1 FROM docs UNION ALL SELECT 1 FROM cofre"):
    sys.exit("Esta biblioteca já tem documentos. Para não apagar nada, restaure com a pasta dados vazia.")
if any(f.name not in (banco.MARCA, ".tmp") for f in banco.ARQUIVOS.iterdir()):
    print("Aviso: a pasta dos documentos não está vazia. O que tiver o mesmo nome será trocado pelo do backup.")
    if input("Continuar? (s/n) ").strip().lower() != "s":
        sys.exit(1)
if not os.environ.get("BACKUP_DESTINO"):
    cid = input("ID do cliente Google: ").strip()
    g = backup.google_inicia(cid, getpass.getpass("Chave do cliente (não aparece): ").strip())
    print(f"\nAbra {g['endereco']} e digite o código:  {g['codigo']}\nEsperando...")
    while backup.agora["google"] is g and not g["erro"]:
        time.sleep(1)
    if g["erro"]:
        sys.exit("Não deu: " + g["erro"])
    print("Google Drive conectado.")
backup.muda(senha=os.environ.get("BACKUP_SENHA") or getpass.getpass("Senha do backup (não aparece): ").strip())
try:
    backup.restic("snapshots", "latest", "--host", "biblioteca")
    novo = banco.DADOS / "restaurado.db"
    print("Trazendo o catálogo...")
    with open(novo, "wb") as f:
        backup.restic("dump", "--host", "biblioteca", "latest", str(banco.DADOS / "copia" / "biblioteca.db"), saida=f)
    c = sqlite3.connect(novo)
    if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        sys.exit("O catálogo do backup está com defeito.")
    n, pasta = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0] + (c.execute("SELECT COUNT(*) FROM cofre").fetchone()[0] if c.execute("SELECT 1 FROM sqlite_master WHERE name='cofre'").fetchone() else 0), backup.pasta_da_copia(c)
    c.execute("DELETE FROM config WHERE chave='pasta'"); c.commit()      # aqui eles voltam para a pasta padrão; depois você muda na tela
    c.close()
    print(f"Trazendo {n} documento(s)... (pode demorar)")
    backup.restic("restore", f"latest:{pasta}", "--host", "biblioteca", "--target", str(banco.ARQUIVOS))
except backup.Falha as e:
    sys.exit(f"Não deu: {e}")
cfg = backup.config()
banco.con().close(); banco._local.c = None
for s in ("", "-wal", "-shm"):
    (banco.DADOS / f"biblioteca.db{s}").unlink(missing_ok=True)
os.replace(novo, banco.DADOS / "biblioteca.db")
if cfg["client_id"]:
    backup.muda(client_id=cfg["client_id"], client_secret=cfg["client_secret"], conectado=True)
faltam = [d["nome"] for d in banco.q("SELECT nome, caminho FROM docs UNION ALL SELECT 'livro de Azkaban', caminho FROM cofre") if not (banco.ARQUIVOS / d["caminho"]).exists()]
print(f"Pronto: {n - len(faltam)} de {n} documento(s) no lugar." + (f" Faltaram: {', '.join(faltam[:10])}" if faltam else ""))
print("Agora: docker compose up -d. A senha de entrar é a mesma de antes.")
