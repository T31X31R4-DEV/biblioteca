#!/bin/sh
# Começa como root só para acertar o dono das pastas; o programa roda como PUID:PGID, sem privilégios.
set -e
# O dono é o da pasta dos documentos; pasta nova (do root) vira 1000. PUID/PGID só se precisar forçar outro.
U="${PUID:-$(stat -c %u /arquivos)}"; G="${PGID:-$(stat -c %g /arquivos)}"
[ "$U" != 0 ] || { U=1000; G=1000; }
[ "$(stat -c %u /dados)" = "$U" ] || chown -R "$U:$G" /dados
for p in /arquivos /entrada; do                  # pasta com coisas dentro (ex.: do NAS) não muda de dono
  [ -n "$(ls -A "$p" 2>/dev/null)" ] || chown "$U:$G" "$p" 2>/dev/null || true
done
exec setpriv --reuid "$U" --regid "$G" --clear-groups -- "$@"
