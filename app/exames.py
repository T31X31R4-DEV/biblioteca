"""Nomes de exames (o mesmo exame tem vários nomes) e o vínculo entre pedido e resultado."""
import datetime as dt, json, re, unicodedata
import banco

NOMES = {
    "Hemograma": "hemograma, eritrograma, leucograma", "Plaquetas": "contagem de plaquetas", "Glicose": "glicose, glicemia, glicemia de jejum", "Hemoglobina glicada": "hemoglobina glicada, hemoglobina glicosilada, hba1c, a1c",
    "Colesterol e frações": "colesterol, colesterol total, colesterol total e fracoes, hdl, ldl, vldl, lipidograma, perfil lipidico", "Triglicerídeos": "triglicerideos, triglicerides, lipidograma, perfil lipidico",
    "Ureia": "ureia", "Creatinina": "creatinina", "Ácido úrico": "acido urico", "Sódio": "sodio", "Potássio": "potassio", "Cálcio": "calcio, calcio ionico", "Magnésio": "magnesio", "Fósforo": "fosforo",
    "TGO (AST)": "tgo, ast, transaminase oxalacetica, aspartato aminotransferase", "TGP (ALT)": "tgp, alt, transaminase piruvica, alanina aminotransferase", "Gama GT": "gama gt, gama-gt, ggt, gamaglutamil transferase, gama glutamil transferase",
    "Fosfatase alcalina": "fosfatase alcalina", "Bilirrubinas": "bilirrubina, bilirrubinas", "Proteínas totais": "proteinas totais, proteinas totais e fracoes", "Albumina": "albumina", "Amilase": "amilase", "Lipase": "lipase",
    "TSH": "tsh, hormonio tireoestimulante, hormonio estimulante da tireoide", "T4 livre": "t4 livre, tiroxina livre", "T3": "t3, triiodotironina", "Vitamina D": "vitamina d, 25-hidroxivitamina d, 25 hidroxivitamina d, 25-oh vitamina d, 25 oh vitamina d",
    "Vitamina B12": "vitamina b12, cobalamina", "Ácido fólico": "acido folico, folato", "Ferritina": "ferritina", "Ferro sérico": "ferro serico, dosagem de ferro", "Transferrina": "transferrina, saturacao da transferrina",
    "PSA": "psa, psa total, psa livre, antigeno prostatico especifico", "Proteína C reativa": "proteina c reativa, pcr, pcr ultrassensivel", "VHS": "vhs, velocidade de hemossedimentacao",
    "Coagulograma": "coagulograma, tempo de protrombina, ttpa, tempo de tromboplastina", "Insulina": "insulina, homa, homa-ir", "Testosterona": "testosterona, testosterona total, testosterona livre", "Estradiol": "estradiol", "FSH": "fsh, hormonio foliculo estimulante",
    "LH": "lh, hormonio luteinizante", "Prolactina": "prolactina", "Cortisol": "cortisol", "Beta-HCG": "beta hcg, beta-hcg, bhcg", "Urina tipo 1": "urina tipo 1, urina tipo i, urina i, eas, sumario de urina, rotina de urina, urina rotina", "Urocultura": "urocultura, cultura de urina",
    "Parasitológico de fezes": "parasitologico de fezes, exame parasitologico, protoparasitologico, epf", "Sangue oculto nas fezes": "sangue oculto", "Anti-HIV": "anti hiv, anti-hiv, hiv 1 e 2, hiv", "Hepatite B": "hbsag, anti-hbs, anti hbs, anti-hbc", "Hepatite C": "anti-hcv, anti hcv, hcv", "VDRL": "vdrl",
    "Toxoplasmose": "toxoplasmose", "Rubéola": "rubeola", "Tipagem sanguínea": "tipagem sanguinea, grupo sanguineo, abo-rh, fator rh", "CPK": "cpk, creatinofosfoquinase", "Troponina": "troponina", "D-dímero": "d-dimero, d dimero", "Homocisteína": "homocisteina",
    "Eletrocardiograma": "eletrocardiograma, ecg", "Ecocardiograma": "ecocardiograma, ecodopplercardiograma", "Teste ergométrico": "teste ergometrico, teste de esforco, ergometria", "Holter": "holter", "MAPA": "mapa 24, mapa de 24, monitorizacao ambulatorial",
    "Endoscopia": "endoscopia, endoscopia digestiva alta", "Colonoscopia": "colonoscopia", "Mamografia": "mamografia", "Densitometria óssea": "densitometria", "Espirometria": "espirometria, prova de funcao pulmonar", "Eletroencefalograma": "eletroencefalograma, eeg",
    "Papanicolau": "papanicolau, colpocitologia, citologia oncotica", "Audiometria": "audiometria",
}
IMAGEM = {"Ultrassonografia": "ultrassonografia, ultrassom, ultra-som, ultrasonografia, usg, us", "Tomografia": "tomografia, tomografia computadorizada, tc", "Ressonância": "ressonancia, ressonancia magnetica, rm, rnm",
          "Raio X": "raio x, raio-x, raios x, raios-x, radiografia, rx", "Doppler": "doppler, eco doppler, ecodoppler", "Cintilografia": "cintilografia"}
PARTES = {"abdome": "abdome, abdomen, abdominal, abdome total, abdome superior", "tórax": "torax", "crânio": "cranio, encefalo, cerebral", "coluna": "coluna, lombar, cervical, lombossacra, dorsal", "joelho": "joelho, joelhos", "ombro": "ombro, ombros",
          "pelve": "pelve, pelvica, pelvico, transvaginal, endovaginal", "tireoide": "tireoide", "mamas": "mama, mamas", "próstata": "prostata", "rins e vias urinárias": "rins, renal, vias urinarias, aparelho urinario", "quadril": "quadril, bacia", "pé": "pe, pes, tornozelo", "mão": "mao, maos, punho",
          "seios da face": "seios da face, seios paranasais", "carótidas": "carotidas, carotida, vertebrais", "membros inferiores": "membros inferiores, mmii, venoso"}


def sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(c) != "Mn")


_re = lambda s: re.compile(r"(?<![a-z0-9])(?:" + "|".join(sorted((re.escape(x.strip()) for x in s.split(",")), key=len, reverse=True)) + r")(?![a-z0-9])")
_N, _I, _P = ({k: _re(v) for k, v in d.items()} for d in (NOMES, IMAGEM, PARTES))


def acha(texto):
    """Exames citados num texto (um pedido, um laudo ou só o nome de um exame)."""
    t = re.sub(r"[ \t]+", " ", sem_acento(texto))
    achados = [n for n, r in _N.items() if r.search(t)]
    for n, r in _I.items():
        for m in r.finditer(t):
            linha = t[m.start():m.end() + 70].split("\n")[0]
            p = [(x.start(), k) for k, e in _P.items() if (x := e.search(linha))]
            nome = f"{n} de {min(p)[1]}" if p else n
            if nome not in achados and (p or m[0] not in ("us", "tc", "rm", "rx")):
                achados.append(nome)
    return [a for a in achados if a not in _I or not any(b.startswith(a + " de") for b in achados)]


def canoniza(lista):
    """Junta os nomes que a IA escreveu com os conhecidos; o que não conheço fica como veio."""
    out = []
    for n in lista or []:
        n = re.sub(r"\s+", " ", str(n)).strip(" .;-")[:80]
        for k in acha(n) or ([n[:1].upper() + n[1:]] if len(n) > 2 else []):
            if sem_acento(k) not in map(sem_acento, out):
                out.append(k)
    return out[:60]


def mesma_pessoa(a, b):
    """True, False ou None (falta o nome em um dos dois)."""
    lig = {"de", "da", "do", "das", "dos", "e", "sr", "sra", "dona"}
    A, B = ([p for p in re.findall(r"[a-z]+", sem_acento(x)) if p not in lig] for x in (a, b))
    if not A or not B:
        return None
    if A[0] != B[0]:
        return False
    curto, longo = sorted((A[1:], B[1:]), key=len)
    if not curto:
        return None                                              # só o primeiro nome: não dá para afirmar
    casa = lambda p: any(p == y or (len(p) == 1 and y[0] == p) or (len(y) == 1 and p[0] == y) for y in longo)
    return all(casa(p) for p in curto)


def _data(d):
    try:
        return dt.date.fromisoformat(d or "")
    except ValueError:
        return None


def compara(p, r):
    """None (não combina) ou {certo, exames, motivo}. Só vincula sozinho com pessoa, data e exame batendo."""
    comuns = [e for e in json.loads(p["exames"]) if sem_acento(e) in {sem_acento(x) for x in json.loads(r["exames"])}]
    pessoa = mesma_pessoa(p["pessoa"], r["pessoa"])
    if not comuns or pessoa is False:
        return None
    dp, dr = _data(p["data_doc"]), _data(r["data_doc"])
    dias = (dr - dp).days if dp and dr else None
    if dias is not None and not -1 <= dias <= 365:
        return None
    falta = ["não achei o nome do paciente nos dois" if pessoa is None else "", "falta a data em um deles" if dias is None else "",
             f"{dias} dias depois do pedido" if dias is not None and dias > 180 else ""]
    falta = [f for f in falta if f]
    return {"certo": not falta, "exames": comuns, "dias": dias, "motivo": "; ".join(falta) or f"mesma pessoa, {len(comuns)} exame(s) em comum, {max(dias, 0)} dia(s) depois"}


_SQL = ("SELECT d.id, d.pessoa, d.data_doc, d.exames, d.criado FROM docs d JOIN categorias c ON c.id=d.categoria WHERE c.papel=? AND d.lixo IS NULL AND d.estado='pronto'")


def vincula():
    """Refaz os vínculos automáticos. O que você ligou ou recusou à mão não muda."""
    pedidos, resultados = banco.q(_SQL, ("pedido",)), banco.q(_SQL, ("resultado",))
    fixos = {(v["pedido"], v["resultado"]) for v in banco.q("SELECT pedido, resultado FROM vinculos WHERE estado IN ('manual','recusado')")}
    novos = []
    for r in resultados:
        cand = [(p, c) for p in pedidos if (p["id"], r["id"]) not in fixos and (c := compara(p, r))]
        certos = sorted((x for x in cand if x[1]["certo"]), key=lambda x: x[1]["dias"])
        cobertos = set()
        for p, c in certos:                                      # dois pedidos do mesmo exame: vale o mais recente antes do resultado
            livres = [e for e in c["exames"] if e not in cobertos]
            cobertos |= set(c["exames"])
            novos.append((p["id"], r["id"], "auto" if livres else "sugerido", livres or c["exames"], c["motivo"] if livres else "um pedido mais recente já cobre estes exames"))
        novos += [(p["id"], r["id"], "sugerido", c["exames"], c["motivo"]) for p, c in cand if not c["certo"]]
    with banco.transacao():
        banco.x("DELETE FROM vinculos WHERE estado IN ('auto','sugerido')")
        for p, r, e, ex, m in novos:
            banco.x("INSERT OR IGNORE INTO vinculos VALUES (?,?,?,?,?,?)", (p, r, e, json.dumps(ex, ensure_ascii=False), m, banco.agora()))


def situacao(pedido):
    """Cada exame do pedido, com o resultado que já chegou (ou não)."""
    p = banco.um("SELECT id, exames FROM docs WHERE id=?", (pedido,))
    vs = banco.q("SELECT v.resultado, v.exames ve, v.estado, d.exames, d.titulo, d.nome, d.data_doc FROM vinculos v JOIN docs d ON d.id=v.resultado "
                 "WHERE v.pedido=? AND v.estado IN ('auto','manual') AND d.lixo IS NULL ORDER BY d.data_doc", (pedido,))
    out = []
    for e in json.loads(p["exames"]):
        v = next((v for v in vs if sem_acento(e) in map(sem_acento, json.loads(v["ve"] if v["estado"] == "auto" else v["exames"]))), None)
        out.append({"exame": e, "resultado": v and {"id": v["resultado"], "titulo": v["titulo"] or v["nome"], "data_doc": v["data_doc"]}})
    return out
