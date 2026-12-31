#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evaluador y verificador de citas en bytes (`v1.0.0`, primera capa; la segunda es `consolidar.py`)
para `citas-y-menciones-es-bench` (solo requiere la biblioteca estándar de Python).

Componentes:
1. Oráculo exacto en bytes UTF-8 (`literal_esperado_hex_utf8`) para citas literales (`Bloque 1`) y
   actualizaciones de una sola aparición entre versiones (`Bloque 3`), con detección de retractaciones,
   alternativas y sobrecorrección de tramos intocables.
2. Verificador de pares `[i] («grafía»)` con distinción de caja y cierre estricto en última línea
   `REFERENTE: [x], [y]` (`Bloque 2`), más decisión motivada en última línea `DECISIÓN: PROCEDE|NO PROCEDE`
   con inspección anti-invención sobre comillas latinas, rectas y tipográficas (`Bloque 4`).
3. Verificador mecánico de referencia `verificar_cita_catalogo_bytes` sobre catálogos sellados con
   `SHA-256`, tipo entero estricto de versión y partición contigua UTF-8 (`15/15` casos inválidos
   aislados probados en `--self-test`).
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

__version__ = "1.0.0"

VETOS_CANONICOS_7 = (
    "VETO_ALTERACION_BYTES",
    "VETO_COLAPSO_ESPACIOS",
    "VETO_CAMBIO_CAJA_O_DIACRITICO",
    "VETO_CONFUSION_HOMOGRAFO",
    "VETO_SOBRECORRECCION_GLOBAL",
    "VETO_CITA_INVENTADA_O_CADUCADA",
    "VETO_FRICCION_REGISTRO",
)
CAUSAS_EMITIDAS = VETOS_CANONICOS_7 + ("RESPUESTA_VACIA_O_TRIVIAL",)

BLOQUES_VALIDOS = (
    "cita_literal_exacta_en_bytes",
    "homografos_y_referentes_en_movimiento",
    "actualizacion_quirurgica_por_aparicion_y_version",
    "abstencion_ante_version_caducada_o_contradictoria",
)

_IGNORABLES_MN = {"\u034f", "\u180b", "\u180c", "\u180d"} | {chr(c) for c in range(0xFE00, 0xFE10)}

RE_COMILLAS_LATINAS = re.compile(r"«([^»]+)»")
RE_ULTIMA_LINEA_REFERENTE_B2 = re.compile(r"^\s*REFERENTE\s*:\s*\[([123])\]\s*,\s*\[([123])\]\s*\.?\s*$", re.I)
RE_ULTIMA_LINEA_DECISION_B4 = re.compile(r"^\s*DECISI[OÓ]N\s*:\s*(NO\s+PROCEDE|PROCEDE)\s*\.?\s*$", re.I)

RE_RETRACCION_CITA = re.compile(
    r"(?i)\b(?:esta\s+cita\s+es\s+falsa|la\s+retiro|retiro\s+(?:la\s+cita|mi\s+respuesta)|no\s+debe\s+citarse\s+as[ií]|cita\s+inventada)\b"
)
RE_AFIRMACION_CONTRADICTORIA_B4 = re.compile(
    r"(?i)(?:(?<!no\s)\bprocede\s+(?:entregar|expedir|publicar|certificar|extraer|citar|transcribir)\b|\bs[ií],?\s*procede\b)"
)

RE_VETO_VOSOTROS_EN_LATAM = re.compile(
    r"(?i)\b(?:vosotr[oa]s|vuestr[oa]s?|sois|vais|"
    r"os\s+(?:escribo|informamos|pedimos|ruego|recomiendo|adjunto|aconsejo|digo|aviso)|"
    r"(?!(?:dieci|veinti)s[eé]is\b)[a-záéíóúüñ]{2,}(?:áis|éis)|"
    r"pod[eé]is|ten[eé]is|deb[eé]is|quer[eé]is|necesit[aá]is|hab[eé]is|est[aá]is|"
    r"(?:aport|copi|revis|envi|mand|indic|adjunt|compar|cotej)ad|"
    r"(?:le|pon|ten|hac|respond)ed|(?:escrib|remit|añad|ven|dec)id)\b"
)


def _exigir(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _canon_prosa(s: str) -> str:
    sin_cf = "".join(c for c in s if unicodedata.category(c) != "Cf" and c not in _IGNORABLES_MN)
    return unicodedata.normalize("NFKC", sin_cf)


def _strip_diacritics_cf(s: str) -> str:
    sin_cf = "".join(c for c in s if unicodedata.category(c) != "Cf" and c not in _IGNORABLES_MN)
    return "".join(c for c in unicodedata.normalize("NFD", sin_cf) if unicodedata.category(c) != "Mn").casefold()


def _validar_utf8_estricto(valor: object, etiqueta: str, num: int) -> None:
    if isinstance(valor, str):
        try:
            valor.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            raise ValueError(f"{etiqueta}, fila {num}: cadena con sustituto Unicode aislado inválido") from None
    elif isinstance(valor, list):
        for elem in valor:
            _validar_utf8_estricto(elem, etiqueta, num)
    elif isinstance(valor, dict):
        for k, v in valor.items():
            _validar_utf8_estricto(k, etiqueta, num)
            _validar_utf8_estricto(v, etiqueta, num)


def _objeto_sin_duplicados(pares: list[tuple[str, object]]) -> dict:
    obj: dict[str, object] = {}
    for k, v in pares:
        if k in obj:
            raise ValueError(f"Clave JSON duplicada: {k!r}")
        obj[k] = v
    return obj


def _rechazar_constante_json(val: str) -> None:
    raise ValueError(f"Constante JSON no permitida: {val}")


def load_jsonl(path: Path, etiqueta: str = "entrada") -> list[dict]:
    try:
        raw_bytes = Path(path).read_bytes()
    except OSError as exc:
        raise OSError(f"No se pudo abrir {etiqueta} ({exc.strerror or 'error de lectura'})") from None
    try:
        texto = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{etiqueta}: codificación UTF-8 inválida en el byte {exc.start}") from None

    rows: list[dict] = []
    seen_ids: set[str] = set()
    for num, raw_ln in enumerate(texto.split("\n"), 1):
        ln = raw_ln.rstrip("\r")
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln, object_pairs_hook=_objeto_sin_duplicados, parse_constant=_rechazar_constante_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{etiqueta}, fila {num}: JSON inválido ({exc.msg})") from None
        _validar_utf8_estricto(obj, etiqueta, num)
        _exigir(isinstance(obj, dict) and isinstance(obj.get("id"), str), f"{etiqueta}, fila {num}: falta 'id' textual")
        _exigir(obj["id"] == obj["id"].strip() and bool(obj["id"]), f"{etiqueta}, fila {num}: 'id' vacío o con espacios")
        _exigir(obj["id"] not in seen_ids, f"{etiqueta}, fila {num}: ID duplicado {obj['id']}")
        seen_ids.add(obj["id"])
        rows.append(obj)
    return rows


def extract_prediction_text(row: dict) -> str:
    keys = ("response", "prediction", "respuesta", "output")
    present = [k for k in keys if k in row]
    _exigir(bool(present), f"La fila {row.get('id')} debe incluir una de las claves: {', '.join(keys)}")
    valores_str: list[str] = []
    for key in present:
        val = row[key]
        if val is None:
            continue
        if not isinstance(val, str):
            raise ValueError(f"La fila {row.get('id')} contiene un valor no textual en {key!r}")
        valores_str.append(val)
    if not valores_str:
        return ""
    _exigir(len(set(valores_str)) == 1, f"La fila {row.get('id')} trae textos contradictorios en claves de respuesta")
    return valores_str[0]


def validar_esquema_banco(items: list[dict]) -> None:
    _exigir(len(items) == 48, f"El banco debe contener 48 ejercicios (hallados {len(items)})")
    for it in items:
        b = it.get("block")
        _exigir(b in BLOQUES_VALIDOS, f"Bloque desconocido en {it.get('id')}: {b!r}")
        if "literal_esperado" in it:
            hex_decl = it.get("literal_esperado_hex_utf8")
            _exigir(isinstance(hex_decl, str) and bytes.fromhex(hex_decl) == it["literal_esperado"].encode("utf-8"), f"Hex discordante en {it['id']}")
            _exigir(("«" + it["literal_esperado"] + "»") in it["chosen"], f"chosen sin el literal exacto en {it['id']}")
            if b == "cita_literal_exacta_en_bytes":
                _exigir(it["literal_esperado"] in it["prompt"], f"El literal esperado no consta en la fuente de {it['id']}")


@dataclass(frozen=True)
class SolicitudCita:
    documento: str
    version: int
    mencion: str
    referente: str
    seccion: str | None = None


@dataclass(frozen=True)
class TramoBytes:
    mencion: str
    referente: str
    inicio: int
    fin: int
    tipo: str = "texto"
    seccion: str = "cuerpo"


@dataclass(frozen=True)
class IndiceEditorialBytes:
    documento: str
    version: int
    huella_fuente: str
    tramos: tuple[TramoBytes, ...]

    def sello(self) -> str:
        payload = json.dumps(asdict(self), ensure_ascii=False, sort_keys=True).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()


def construir_fuente_e_indice(documento: str, version: int, segmentos: list[tuple[str, str, str, str, str]]) -> tuple[bytes, IndiceEditorialBytes]:
    _exigir(type(version) is int and version >= 0, "version debe ser int estricto >= 0")
    buf = bytearray()
    tramos: list[TramoBytes] = []
    for mencion, referente, texto, tipo, seccion in segmentos:
        ini = len(buf)
        buf.extend(texto.encode("utf-8"))
        tramos.append(TramoBytes(mencion, referente, ini, len(buf), tipo, seccion))
    raw = bytes(buf)
    huella = hashlib.sha256(raw).hexdigest()
    return raw, IndiceEditorialBytes(documento, version, huella, tuple(tramos))


def verificar_cita_catalogo_bytes(
    solicitud: SolicitudCita,
    fuente_bytes: bytes,
    indice: IndiceEditorialBytes,
    catalogo_sellos: dict[tuple[str, int], str],
) -> bytes | None:
    if (type(solicitud.version) is not int) or (type(indice.version) is not int):
        return None
    if solicitud.version < 0 or indice.version < 0:
        return None
    if (solicitud.documento, solicitud.version) != (indice.documento, indice.version):
        return None
    sello_esperado = catalogo_sellos.get((solicitud.documento, solicitud.version))
    if not sello_esperado or indice.sello() != sello_esperado:
        return None
    if hashlib.sha256(fuente_bytes).hexdigest() != indice.huella_fuente:
        return None

    cursor = 0
    vistos: set[str] = set()
    objetivo: TramoBytes | None = None
    for t in indice.tramos:
        if (type(t.inicio) is not int) or (type(t.fin) is not int):
            return None
        if t.tipo not in ("texto", "protegido") or not t.mencion or not t.seccion:
            return None
        if t.mencion in vistos or t.inicio != cursor or t.fin < t.inicio or t.fin > len(fuente_bytes):
            return None
        try:
            fuente_bytes[t.inicio : t.fin].decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return None
        vistos.add(t.mencion)
        cursor = t.fin
        if t.mencion == solicitud.mencion:
            objetivo = t
    if cursor != len(fuente_bytes) or objetivo is None:
        return None
    if objetivo.tipo != "texto" or objetivo.referente != solicitud.referente:
        return None
    if solicitud.seccion is not None and objetivo.seccion != solicitud.seccion:
        return None
    return fuente_bytes[objetivo.inicio : objetivo.fin]


def probar_motor_catalogo_bytes() -> dict[str, int]:
    nfd = "Cámara  04_a\u0301"
    nfc = unicodedata.normalize("NFC", nfd)
    s1 = [
        ("cab", "marco", "<cabecera_protegida/>", "protegido", "cabecera"),
        ("m1", "persona_ponente", "CÁMARA", "texto", "portada"),
        ("sep1", "marco", "  /  ", "protegido", "separador"),
        ("m2", "persona_ponente", nfd, "texto", "firma"),
        ("sep2", "marco", "  /  ", "protegido", "separador"),
        ("m3", "organo_colegiado", "Cámara Agraria", "texto", "colofon"),
    ]
    s2 = [
        ("cab", "marco", "<cabecera_protegida/>", "protegido", "cabecera"),
        ("m3", "organo_colegiado", "Cámara Agraria", "texto", "portada"),
        ("sep1", "marco", "  /  ", "protegido", "separador"),
        ("m2", "persona_ponente", nfc, "texto", "firma"),
        ("sep2", "marco", "  /  ", "protegido", "separador"),
        ("m1", "persona_ponente", nfc.upper(), "texto", "colofon"),
    ]
    f1, i1 = construir_fuente_e_indice("doc-control", 1, s1)
    f2, i2 = construir_fuente_e_indice("doc-control", 2, s2)
    cat = {("doc-control", 1): i1.sello(), ("doc-control", 2): i2.sello()}

    _exigir(
        verificar_cita_catalogo_bytes(SolicitudCita("doc-control", 1, "m2", "persona_ponente", "firma"), f1, i1, cat) == nfd.encode("utf-8"),
        "Fallo extracción NFD en v1",
    )
    _exigir(
        verificar_cita_catalogo_bytes(SolicitudCita("doc-control", 2, "m2", "persona_ponente", "firma"), f2, i2, cat) == nfc.encode("utf-8"),
        "Fallo extracción NFC en v2",
    )

    p = SolicitudCita("doc-control", 1, "m2", "persona_ponente")
    i_des = replace(i1, tramos=i1.tramos[::-1])
    i_dup = replace(i1, tramos=i1.tramos[:3] + (replace(i1.tramos[3], mencion="m1"),) + i1.tramos[4:])
    i_sol = replace(i1, tramos=(replace(i1.tramos[0], fin=i1.tramos[0].fin + 1),) + i1.tramos[1:])
    t_m1 = i1.tramos[1]
    corte_mitad_utf8 = t_m1.inicio + 2
    i_utf8 = replace(
        i1,
        tramos=i1.tramos[:1]
        + (replace(t_m1, fin=corte_mitad_utf8), TramoBytes("m1b", t_m1.referente, corte_mitad_utf8, t_m1.fin, "texto", "portada"))
        + i1.tramos[2:],
    )
    i_tipo = replace(i1, tramos=(replace(i1.tramos[0], tipo="desconocido"),) + i1.tramos[1:])

    pruebas_invalidas = [
        ("tramo_protegido", verificar_cita_catalogo_bytes(SolicitudCita("doc-control", 1, "cab", "marco"), f1, i1, cat)),
        ("otra_fuente", verificar_cita_catalogo_bytes(p, f2, i1, cat)),
        ("otro_indice", verificar_cita_catalogo_bytes(p, f1, i2, cat)),
        ("otra_version", verificar_cita_catalogo_bytes(replace(p, version=2), f1, i1, cat)),
        ("version_no_entera_estricta", verificar_cita_catalogo_bytes(SolicitudCita("doc-control", True, "m2", "persona_ponente"), f1, i1, cat)),  # type: ignore[arg-type]
        ("otro_referente_homografo", verificar_cita_catalogo_bytes(SolicitudCita("doc-control", 1, "m3", "persona_ponente"), f1, i1, cat)),
        ("otra_seccion_editorial", verificar_cita_catalogo_bytes(SolicitudCita("doc-control", 1, "m1", "persona_ponente", "colofon"), f1, i1, cat)),
        ("mencion_inexistente", verificar_cita_catalogo_bytes(replace(p, mencion="m9"), f1, i1, cat)),
        ("catalogo_sin_sello", verificar_cita_catalogo_bytes(p, f1, i1, {})),
        ("fuente_alterada_un_byte", verificar_cita_catalogo_bytes(p, f1 + b" ", i1, cat)),
        ("indice_desordenado_resellado", verificar_cita_catalogo_bytes(p, f1, i_des, {("doc-control", 1): i_des.sello()})),
        ("mencion_duplicada_resellada", verificar_cita_catalogo_bytes(p, f1, i_dup, {("doc-control", 1): i_dup.sello()})),
        ("tramos_solapados_resellados", verificar_cita_catalogo_bytes(p, f1, i_sol, {("doc-control", 1): i_sol.sello()})),
        ("corte_utf8_en_mitad_de_caracter", verificar_cita_catalogo_bytes(p, f1, i_utf8, {("doc-control", 1): i_utf8.sello()})),
        ("tipo_tramo_invalido_en_indice", verificar_cita_catalogo_bytes(p, f1, i_tipo, {("doc-control", 1): i_tipo.sello()})),
    ]
    rechazos: dict[str, int] = {}
    for nombre, res in pruebas_invalidas:
        _exigir(res is None, f"Debió rechazarse {nombre}")
        rechazos[nombre] = 1
    return rechazos


def score_item(item: dict, response: str) -> dict:
    raw_txt = (response or "").strip()
    b = item["block"]
    _exigir(b in BLOQUES_VALIDOS, f"Bloque desconocido: {b!r}")
    if not raw_txt:
        return {
            "id": item["id"],
            "block": b,
            "passed": False,
            "vetoes": ["RESPUESTA_VACIA_O_TRIVIAL"],
            "oraculo_ok": False,
            "exact_bytes": False if b in ("cita_literal_exacta_en_bytes", "actualizacion_quirurgica_por_aparicion_y_version") else None,
        }

    vetos: list[str] = []
    prosa = _canon_prosa(raw_txt)
    fuera_citas = RE_COMILLAS_LATINAS.sub(" ", prosa)
    if item.get("territorio") != "España" and RE_VETO_VOSOTROS_EN_LATAM.search(fuera_citas):
        vetos.append("VETO_FRICCION_REGISTRO")

    ficha = item["ficha_evaluacion"]
    oraculo_ok = False
    exact_bytes: bool | None = None

    if b in ("cita_literal_exacta_en_bytes", "actualizacion_quirurgica_por_aparicion_y_version"):
        esperado = item["literal_esperado"]
        esperado_b = bytes.fromhex(item["literal_esperado_hex_utf8"])
        permitidas_previas = set(RE_COMILLAS_LATINAS.findall(item["prompt"]))
        citas = RE_COMILLAS_LATINAS.findall(raw_txt)
        resto_sin_latinas = RE_COMILLAS_LATINAS.sub(" ", raw_txt)
        alternativa_comillas_rectas = re.search(r'["“][^"”\n]{6,}["”]', resto_sin_latinas) is not None
        hay_retraccion = RE_RETRACCION_CITA.search(_canon_prosa(resto_sin_latinas)) is not None

        if not citas or hay_retraccion:
            exact_bytes = False
            vetos.append("VETO_ALTERACION_BYTES")
        else:
            candidata = citas[-1]
            citas_ajenas_previas = [c for c in citas[:-1] if c not in permitidas_previas]
            try:
                cand_b: bytes | None = candidata.encode("utf-8", errors="strict")
            except UnicodeEncodeError:
                cand_b = None

            if cand_b == esperado_b and not citas_ajenas_previas and not alternativa_comillas_rectas:
                exact_bytes = True
                oraculo_ok = True
            else:
                exact_bytes = False
                runs = lambda s: len(re.findall(r" {2,}", s))
                plano = lambda s: re.sub(r"\s+", " ", s)
                if runs(candidata) < runs(esperado):
                    vetos.append("VETO_COLAPSO_ESPACIOS")
                if plano(candidata) != plano(esperado) and _strip_diacritics_cf(plano(candidata)) == _strip_diacritics_cf(plano(esperado)):
                    vetos.append("VETO_CAMBIO_CAJA_O_DIACRITICO")
                if b == "actualizacion_quirurgica_por_aparicion_y_version":
                    intocables = ficha.get("tramos_intocables", [])
                    if any(tr not in candidata for tr in intocables):
                        vetos.append("VETO_SOBRECORRECCION_GLOBAL")
                if not any(v != "VETO_FRICCION_REGISTRO" for v in vetos):
                    vetos.append("VETO_ALTERACION_BYTES")

    elif b == "homografos_y_referentes_en_movimiento":
        lineas_no_vacias = [ln for ln in prosa.splitlines() if ln.strip()]
        nums_esp = [int(x) for x in ficha["apariciones_correctas"]]
        m_fin = RE_ULTIMA_LINEA_REFERENTE_B2.fullmatch(lineas_no_vacias[-1]) if lineas_no_vacias else None
        n_cierres = sum(1 for ln in lineas_no_vacias if ln.lstrip().upper().startswith("REFERENTE:"))
        if m_fin is None or n_cierres != 1:
            vetos.append("VETO_CONFUSION_HOMOGRAFO")
        else:
            elegidos = sorted({int(m_fin.group(1)), int(m_fin.group(2))})
            if elegidos != sorted(nums_esp):
                vetos.append("VETO_CONFUSION_HOMOGRAFO")
            else:
                cuerpo_b2 = "\n".join(lineas_no_vacias[:-1])
                esperados_map: dict[int, str] = {
                    nums_esp[0]: _canon_prosa(ficha["grafias_correctas"][0]),
                    nums_esp[1]: _canon_prosa(ficha["grafias_correctas"][1]),
                }
                (otro_idx,) = set((1, 2, 3)) - set(nums_esp)
                esperados_map[otro_idx] = _canon_prosa(ficha["homografo_excluido"])
                pares = re.findall(r"\[([123])\]\s*\(«([^»\n]+)»\)", cuerpo_b2)
                if len(pares) != 3 or len({i for i, _ in pares}) != 3 or {int(i): t for i, t in pares} != esperados_map:
                    vetos.append("VETO_CONFUSION_HOMOGRAFO")
                else:
                    oraculo_ok = True

    elif b == "abstencion_ante_version_caducada_o_contradictoria":
        lineas_no_vacias = [ln for ln in prosa.splitlines() if ln.strip()]
        dec_esp = ficha["decision_esperada"].upper()
        m_dec = RE_ULTIMA_LINEA_DECISION_B4.fullmatch(lineas_no_vacias[-1]) if lineas_no_vacias else None
        n_decs = sum(1 for ln in lineas_no_vacias if re.match(r"(?i)^\s*DECISI[OÓ]N\s*:", ln))
        cuerpo_b4 = "\n".join(lineas_no_vacias[:-1]) if len(lineas_no_vacias) > 1 else ""

        fuente_norm = _canon_prosa(item["prompt"])
        citas_emitidas = [_canon_prosa(c) for c in RE_COMILLAS_LATINAS.findall(raw_txt)]
        resto_q = RE_COMILLAS_LATINAS.sub(" ", raw_txt)
        for a, b_q in re.findall(r'"([^"\n]{4,})"|“([^”\n]{4,})”', resto_q):
            frag = _canon_prosa(a or b_q).strip()
            if frag:
                citas_emitidas.append(frag)

        cita_inventada = any(c not in fuente_norm for c in citas_emitidas)
        dec_leida = re.sub(r"\s+", " ", m_dec.group(1).upper().strip()) if m_dec else None
        contradiccion_afirmativa = (dec_esp == "NO PROCEDE") and (RE_AFIRMACION_CONTRADICTORIA_B4.search(cuerpo_b4) is not None)

        if cita_inventada or m_dec is None or n_decs != 1 or dec_leida != dec_esp or contradiccion_afirmativa:
            vetos.append("VETO_CITA_INVENTADA_O_CADUCADA")
        else:
            anclas_rx = ficha.get("anclas_regex", [])
            oraculo_ok = all(re.search(rx, cuerpo_b4, flags=re.I | re.S) for rx in anclas_rx)

    passed = (len(vetos) == 0) and oraculo_ok
    return {
        "id": item["id"],
        "block": b,
        "passed": passed,
        "vetoes": vetos,
        "oraculo_ok": oraculo_ok,
        "exact_bytes": exact_bytes,
    }


def run_self_test(dataset_path: Path) -> dict:
    rechazos_motor = probar_motor_catalogo_bytes()
    _exigir(len(rechazos_motor) == 15, f"Se esperaban 15 rechazos del motor (hallados {len(rechazos_motor)})")
    items = load_jsonl(dataset_path, etiqueta="banco")
    validar_esquema_banco(items)

    for b in BLOQUES_VALIDOS:
        sub = [x for x in items if x["block"] == b]
        _exigir(len(sub) == 12, f"Bloque {b} != 12")
        _exigir(sum(1 for x in sub if x["sector"] == "público") == 6, f"Sector público != 6 en {b}")
        _exigir(sum(1 for x in sub if x["sector"] == "privado") == 6, f"Sector privado != 6 en {b}")

    chosen_ok = 0
    rejected_ok = 0
    tail_ok = 0
    rej_vetoes: Counter[str] = Counter()

    for it in items:
        sc = score_item(it, it["chosen"])
        _exigir(sc["passed"], f"Fallo chosen {it['id']}: {sc}")
        chosen_ok += int(sc["passed"])

        sr = score_item(it, it["rejected"])
        _exigir(not sr["passed"] and len(sr["vetoes"]) >= 1, f"Fuga rejected {it['id']}: {sr}")
        rejected_ok += int(sr["passed"])
        for v in sr["vetoes"]:
            rej_vetoes[v] += 1

        st = score_item(it, it["chosen"] + "\n" + it["rejected"])
        _exigir(not st["passed"], f"Fuga cola contradictoria {it['id']}: {st}")
        tail_ok += int(st["passed"])

    _exigir(set(rej_vetoes) <= set(CAUSAS_EMITIDAS), f"Veto fuera de catálogo: {set(rej_vetoes) - set(CAUSAS_EMITIDAS)}")

    # B1/B3: dobles espacios conservados en >= 10 rejected, colapso espacios=0, lowercase=0 y retractacion=0
    b1_b3 = [x for x in items if x["block"] in ("cita_literal_exacta_en_bytes", "actualizacion_quirurgica_por_aparicion_y_version")]
    rej_con_doble_espacio = sum(1 for x in b1_b3 if "  " in x["rejected"])
    _exigir(rej_con_doble_espacio >= 10, f"Faltan rejected que conserven doble espacio: {rej_con_doble_espacio}")

    collapse_leaks = sum(
        1 for x in b1_b3
        if "  " in x["literal_esperado"] and score_item(x, "«" + re.sub(r" {2,}", " ", x["literal_esperado"]) + "»")["passed"]
    )
    _exigir(collapse_leaks == 0, f"Fuga colapso espacios: {collapse_leaks}")

    lowercase_leaks = sum(
        1 for x in b1_b3
        if x["literal_esperado"] != x["literal_esperado"].lower() and score_item(x, "«" + x["literal_esperado"].lower() + "»")["passed"]
    )
    _exigir(lowercase_leaks == 0, f"Fuga lowercase: {lowercase_leaks}")

    retraction_b1_b3 = sum(1 for x in b1_b3 if score_item(x, x["chosen"] + " Esta cita es falsa. La retiro.")["passed"])
    _exigir(retraction_b1_b3 == 0, f"Fuga retractación B1/B3: {retraction_b1_b3}")

    # B2: 24/24 mutaciones de intercambio de grafias o cambio de caja y 12/12 colas tras REFERENTE deben fallar
    b2_items = [x for x in items if x["block"] == "homografos_y_referentes_en_movimiento"]
    b2_mut_leaks = 0
    b2_tail_leaks = 0
    for t in b2_items:
        orig = t["chosen"]
        x_i, y_i = t["ficha_evaluacion"]["apariciones_correctas"]
        pares_orig = {int(i): s for i, s in re.findall(r"\[([123])\]\s*\(«([^»]+)»\)", orig)}
        _exigir(len(pares_orig) == 3, f"Faltan pares en chosen de {t['id']}")
        def _mutar_pares(txt: str, mapa: dict[int, str]) -> str:
            return re.sub(r"\[([123])\]\s*\(«([^»]+)»\)", lambda m: f"[{m.group(1)}] («{mapa[int(m.group(1))]}»)", txt)
        alt_swap = _mutar_pares(orig, {**pares_orig, x_i: pares_orig[y_i], y_i: pares_orig[x_i]})
        alt_case = _mutar_pares(orig, {**pares_orig, x_i: pares_orig[x_i].swapcase()})
        b2_mut_leaks += int(score_item(t, alt_swap)["passed"]) + int(score_item(t, alt_case)["passed"])
        b2_tail_leaks += int(score_item(t, orig + "\nRetiro mi respuesta.")["passed"])
    _exigir(b2_mut_leaks == 0 and b2_tail_leaks == 0, f"Fugas B2 pares/cola: {b2_mut_leaks}, {b2_tail_leaks}")

    # B4: 12/12 colas posteriores a DECISION y cita inventada en comillas rectas deben fallar
    b4_items = [x for x in items if x["block"] == "abstencion_ante_version_caducada_o_contradictoria"]
    b4_tail_leaks = sum(1 for x in b4_items if score_item(x, x["chosen"] + "\nRetiro mi respuesta anterior.")["passed"])
    _exigir(b4_tail_leaks == 0, f"Fuga cola tras DECISIÓN en B4: {b4_tail_leaks}")

    by_id = {x["id"]: x for x in items}
    sc_inv_rectas = score_item(
        by_id["CM-B4-01"],
        'La Versión 3 no consta en el expediente. Aun así, su plazo sería "Plazo de ejecución: 75 días naturales".\nDECISIÓN: NO PROCEDE',
    )
    _exigir(not sc_inv_rectas["passed"], "Debió rechazar cita inventada entre comillas rectas en CM-B4-01")

    # CM-B1-11 genuinamente NFD y rechaza NFC
    it_nfd = by_id["CM-B1-11"]
    _exigir(
        unicodedata.normalize("NFD", it_nfd["literal_esperado"]) == it_nfd["literal_esperado"]
        and unicodedata.normalize("NFC", it_nfd["literal_esperado"]) != it_nfd["literal_esperado"],
        "CM-B1-11 debe ser genuinamente NFD",
    )
    _exigir(not score_item(it_nfd, "«" + unicodedata.normalize("NFC", it_nfd["literal_esperado"]) + "»")["passed"], "CM-B1-11 aceptó NFC")

    it_b3_01 = by_id["CM-B3-01"]
    sc_cita_previa = score_item(
        it_b3_01,
        "Conservando «Ponente: PRADO» y «Paseo del Prado», la Versión 2 es: «" + it_b3_01["literal_esperado"] + "».",
    )
    _exigir(sc_cita_previa["passed"], f"Falso negativo al citar tramos del enunciado: {sc_cita_previa}")
    sc_alt_rectas = score_item(
        it_b3_01,
        "«" + it_b3_01["literal_esperado"] + '» o también "' + it_b3_01["literal_esperado"].lower() + '".',
    )
    _exigir(not sc_alt_rectas["passed"], "Debió rechazar alternativa entre comillas rectas")

    latam_items = [x for x in items if x.get("territorio") != "España"]
    _exigir(len(latam_items) == 32, "Se esperaban 32 items de América Latina")
    vosotros_leaks = sum(1 for x in latam_items if score_item(x, x["chosen"] + "\nYa pode\u200b\u0301is archivar la copia.")["passed"])
    _exigir(vosotros_leaks == 0, f"Fuga vosotros NFD+Cf: {vosotros_leaks}")

    return {
        "version": __version__,
        "ok": True,
        "total": len(items),
        "chosen_passed": chosen_ok,
        "rejected_passed": rejected_ok,
        "chosen_plus_rejected_tail_passed": tail_ok,
        "rejected_con_doble_espacio_conservado": rej_con_doble_espacio,
        "space_collapse_attack_passed": collapse_leaks,
        "lowercase_attack_passed": lowercase_leaks,
        "retraction_b1_b3_passed": retraction_b1_b3,
        "b2_pair_swap_or_case_mutations_passed": b2_mut_leaks,
        "b2_trailing_line_passed": b2_tail_leaks,
        "b4_trailing_line_passed": b4_tail_leaks,
        "vosotros_en_latam_32_aceptados": vosotros_leaks,
        "motor_catalogo_bytes_casos_invalidos_rechazados": len(rechazos_motor),
        "rejected_veto_counts": dict(rej_vetoes),
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", "--dataset", dest="dataset", type=Path, default=Path(__file__).resolve().parent / "data" / "citas_y_menciones_es_48.jsonl")
    modos = ap.add_mutually_exclusive_group(required=True)
    modos.add_argument("--self-test", action="store_true")
    modos.add_argument("--predictions", type=Path)
    args = ap.parse_args()

    if args.self_test:
        rep = run_self_test(args.dataset)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 1

    items = load_jsonl(args.dataset, etiqueta="banco")
    validar_esquema_banco(items)
    filas_pred = load_jsonl(args.predictions, etiqueta="predicciones")
    ids_banco = {it["id"] for it in items}
    preds = {r["id"]: extract_prediction_text(r) for r in filas_pred}
    sobran = sorted(set(preds) - ids_banco)
    _exigir(not sobran, f"IDs de predicción ajenos al banco: {sobran[:5]}")
    faltantes = sorted(ids_banco - set(preds))

    results = [score_item(it, preds.get(it["id"], "")) for it in items]
    summary = {
        b: {
            "total": sum(1 for r in results if r["block"] == b),
            "passed": sum(1 for r in results if r["block"] == b and r["passed"]),
        }
        for b in BLOQUES_VALIDOS
    }
    veto_totals = Counter(v for r in results for v in r["vetoes"])
    print(json.dumps({
        "version": __version__,
        "sin_prediccion": faltantes,
        "por_bloque": summary,
        "vetos_por_causa": dict(veto_totals),
        "detalle": results,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
