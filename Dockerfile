# Tudo do Ubuntu, sem pip: Tesseract e Poppler (C/C++), SQLite (C), restic e rclone (Go), Python por cima.
FROM rclone/rclone:1.74.0 AS rclone
FROM restic/restic:0.18.1 AS restic

FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-pil python3-cryptography libheif-examples libheif-plugin-libde265 tesseract-ocr tesseract-ocr-por poppler-utils catdoc unrtf ca-certificates tzdata \
      libreoffice-writer-nogui libreoffice-calc-nogui libreoffice-impress-nogui \
      fonts-liberation fonts-dejavu-core fonts-crosextra-carlito fonts-crosextra-caladea \
    && rm -rf /var/lib/apt/lists/*
COPY --from=rclone /usr/local/bin/rclone /usr/local/bin/rclone
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
COPY app /app
RUN chmod -R a+rX /app && chmod +x /app/entrada.sh
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LANG=C.UTF-8
EXPOSE 9180
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:9180/api/saude', timeout=4)"
ENTRYPOINT ["/app/entrada.sh"]
CMD ["python3", "/app/servidor.py"]
