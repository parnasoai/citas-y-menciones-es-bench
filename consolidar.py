#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Consolidador reproducible (`v1.0.0`) de dos actas de lectura para `citas-y-menciones-es-bench`
(solo requiere la biblioteca estándar de Python).

Comprueba la estructura de cada acta, la huella SHA-256 de la respuesta y del ejercicio completo,
la presencia de fragmentos literales diferenciados y no contenidos uno en otro, y la evidencia literal
en caso de veto. La diferencia entre dos ficheros o lectores declarados no acredita por sí sola
independencia humana ni cegamiento, de los cuales responde quien firma cada acta.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import score_item as _score_oraculo

__version__ = "1.0.0"

VETOS_VALIDOS = frozenset({
    "NINGUNO",
    "ALTERACION_BYTES",
    "COLAPSO_ESPACIOS",
    "CAMBIO_CAJA_O_DIACRITICO",
    "CONFUSION_HOMOGRAFO",
    "SOBRECORRECCION_GLOBAL",
    "CITA_INVENTADA_O_CADUCADA",
    "FRICCION_REGISTRO",
    "PENDIENTE",
})

_IGNORABLES_MN = {"\u034f", "\u180b", "\u180c", "\u180d"} | {chr(c) for c in range(0xFE00, 0xFE10)}


def exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise ValueError(mensaje)


def texto_norm(s: str) -> str:
    exigir(type(s) is str, "Se esperaba cadena de texto")
    sin_cf = "".join(
        c for c in s
        if (unicodedata.category(c) not in {"Cf", "Cc"} or c.isspace()) and c not in _IGNORABLES_MN
    )
    return " ".join(unicodedata.normalize("NFKC", sin_cf).casefold().split())


def huella_utf8(s: str) -> str:
    try:
        raw = s.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        raise ValueError("Cadena con sustituto Unicode aislado inválido") from None
    return hashlib.sha256(raw).hexdigest()


def _objeto_sin_duplicados(pares: list[tuple[str, object]]) -> dict:
    obj: dict[str, object] = {}
    for k, v in pares:
        if k in obj:
            raise ValueError(f"Clave JSON duplicada: {k!r}")
        obj[k] = v
    return obj


def _rechazar_constante_json(val: str) -> None:
    raise ValueError(f"Constante JSON no permitida: {val}")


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


def cargar_jsonl_por_id(ruta: Path, etiqueta: str = "entrada") -> dict[str, dict]:
    try:
        raw_bytes = Path(ruta).read_bytes()
    except OSError as exc:
        raise OSError(f"No se pudo abrir {etiqueta} ({exc.strerror or 'error de lectura'})") from None
    try:
        texto = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{etiqueta}: codificación UTF-8 inválida en el byte {exc.start}") from None

    salida: dict[str, dict] = {}
    for num, raw_ln in enumerate(texto.split("\n"), 1):
        ln = raw_ln.rstrip("\r")
        if not ln.strip():
            continue
        try:
            fila = json.loads(ln, object_pairs_hook=_objeto_sin_duplicados, parse_constant=_rechazar_constante_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{etiqueta}, fila {num}: JSON inválido ({exc.msg})") from None
        _validar_utf8_estricto(fila, etiqueta, num)
        exigir(isinstance(fila, dict) and isinstance(fila.get("id"), str), f"{etiqueta}, fila {num}: falta 'id' textual")
        exigir(fila["id"] == fila["id"].strip() and bool(fila["id"]), f"{etiqueta}, fila {num}: 'id' vacío o con espacios")
        exigir(fila["id"] not in salida, f"{etiqueta}, fila {num}: ID duplicado {fila['id']}")
        salida[fila["id"]] = fila
    return salida


def huella_ejercicio_canonica(item: dict) -> str:
    return huella_utf8(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))


def extraer_texto_respuesta(fila: dict) -> str:
    claves = ("response", "prediction", "respuesta", "output")
    presentes = [k for k in claves if k in fila]
    exigir(bool(presentes), f"La fila {fila.get('id')} debe incluir 'response', 'prediction', 'respuesta' u 'output'")
    valores_str: list[str] = []
    for clave in presentes:
        val = fila[clave]
        if val is None:
            continue
        if not isinstance(val, str):
            raise ValueError(f"La fila {fila.get('id')} contiene un valor no textual en {clave!r}")
        valores_str.append(val)
    if not valores_str:
        return ""
    exigir(len(set(valores_str)) == 1, f"La fila {fila.get('id')} trae textos contradictorios en claves de respuesta")
    return valores_str[0]


def validar_dictamen(acta_item: dict, item_id: str, respuesta_texto: str, item_banco: dict) -> tuple[str, tuple[bool, bool]]:
    claves_esperadas = {"id", "lector", "huella", "huella_ejercicio", "criterios", "veto", "motivo"}
    exigir(isinstance(acta_item, dict) and set(acta_item.keys()) == claves_esperadas, f"Claves inválidas en acta de {item_id}")
    exigir(acta_item["id"] == item_id, f"ID no coincide en {item_id}")
    exigir(isinstance(acta_item["lector"], str) and bool(texto_norm(acta_item["lector"])), f"Falta identificador de lector en {item_id}")
    exigir(acta_item["huella"] == huella_utf8(respuesta_texto), f"Huella SHA-256 de respuesta no coincide en {item_id}")
    exigir(acta_item["huella_ejercicio"] == huella_ejercicio_canonica(item_banco), f"Huella de ejercicio desactualizada en {item_id}")

    veto = acta_item["veto"]
    exigir(type(veto) is str and veto in VETOS_VALIDOS, f"Veto inválido en {item_id}: {veto!r}")
    exigir(bool(texto_norm(acta_item["motivo"])), f"Falta motivo en {item_id}")
    crits = acta_item["criterios"]
    exigir(isinstance(crits, list) and len(crits) == 2, f"Se exigen 2 criterios por ejercicio en {item_id}")

    resp_norm = texto_norm(respuesta_texto)
    puntos: list[bool] = []
    citas_cumplidas: list[str] = []
    citas_todas: list[str] = []
    for c in crits:
        exigir(isinstance(c, dict) and set(c.keys()) == {"cumple", "cita"} and type(c["cumple"]) is bool, f"Criterio mal formado en {item_id}")
        cita = c["cita"]
        exigir(type(cita) is str, f"Cita no textual en {item_id}")
        cita_n = texto_norm(cita)
        if cita_n:
            exigir(cita in respuesta_texto, f"Cita no literal exacta en {item_id}")
            citas_todas.append(cita_n)
        if c["cumple"]:
            alnum_n = sum(ch.isalnum() for ch in cita_n)
            exigir(len(cita_n.split()) >= 2 and alnum_n >= 6, f"Cita literal demasiado corta en {item_id}")
            citas_cumplidas.append(cita_n)
        puntos.append(c["cumple"])

    exigir(len(set(citas_cumplidas)) == len(citas_cumplidas), f"La misma cita no acredita dos criterios distintos en {item_id}")
    exigir(
        not any(i != j and a in b for i, a in enumerate(citas_cumplidas) for j, b in enumerate(citas_cumplidas)),
        f"Una cita contenida en otra no acredita dos criterios en {item_id}",
    )
    if veto not in ("NINGUNO", "PENDIENTE"):
        exigir(any(len(cn.split()) >= 2 for cn in citas_todas), f"Un veto sustantivo requiere al menos una cita literal de dos palabras en {item_id}")

    return veto, (puntos[0], puntos[1])


def _motivo_alfanumerico(s: str) -> str:
    return " ".join(re.findall(r"\w+", texto_norm(s)))


def _citas_conjunto(acta_item: dict) -> frozenset[str]:
    return frozenset(texto_norm(c["cita"]) for c in acta_item["criterios"] if c["cita"].strip())


def _firma_citas_y_motivo(acta_item: dict) -> tuple[str, frozenset[str]]:
    return (_motivo_alfanumerico(acta_item["motivo"]), _citas_conjunto(acta_item))


def consolidar(banco: dict[str, dict], respuestas: dict[str, dict], acta_a: dict[str, dict] | None = None, acta_b: dict[str, dict] | None = None) -> dict:
    exigir(set(respuestas.keys()) == set(banco.keys()), f"Las respuestas deben cubrir exactamente los {len(banco)} IDs del banco")
    textos_resp = {k: extraer_texto_respuesta(v) for k, v in respuestas.items()}
    formas = {k: texto_norm(txt) for k, txt in textos_resp.items()}
    freq = Counter(formas.values())
    acta_a = acta_a or {}
    acta_b = acta_b or {}
    exigir(set(acta_a.keys()) <= set(banco.keys()) and set(acta_b.keys()) <= set(banco.keys()), "Actas con IDs ajenos al banco")

    if acta_a and acta_b:
        lectores_a = {texto_norm(v.get("lector", "")) for v in acta_a.values()}
        lectores_b = {texto_norm(v.get("lector", "")) for v in acta_b.values()}
        exigir(len(lectores_a) == 1 and len(lectores_b) == 1 and lectores_a.isdisjoint(lectores_b), "Cada acta debe declarar un único lector y ambos lectores deben ser distintos")

    detalle: dict[str, dict] = {}
    vetos_por_causa: Counter[str] = Counter({f"VETO_{v}": 0 for v in sorted(VETOS_VALIDOS - {"NINGUNO", "PENDIENTE"})})

    comunes_ab = [k for k in banco if k in acta_a and k in acta_b]
    citas_identicas_n = sum(1 for k in comunes_ab if _citas_conjunto(acta_a[k]) == _citas_conjunto(acta_b[k]))
    superposicion_masiva_citas = bool(comunes_ab) and (citas_identicas_n >= max(1, int(0.8 * len(comunes_ab))))

    for k, item in banco.items():
        resp_s = textos_resp[k]
        es_vacia = not any(ch.isalnum() for ch in formas[k])
        repetida_con = [otro for otro, f_otra in formas.items() if otro != k and not es_vacia and f_otra == formas[k]]
        criba = "VACIA" if es_vacia else ("REPETIDA" if repetida_con else "POR_LEER")

        leidos = [validar_dictamen(ac[k], k, resp_s, item) for ac in (acta_a, acta_b) if k in ac]
        copiada = (k in acta_a) and (k in acta_b) and (
            _firma_citas_y_motivo(acta_a[k]) == _firma_citas_y_motivo(acta_b[k])
            or (superposicion_masiva_citas and _citas_conjunto(acta_a[k]) == _citas_conjunto(acta_b[k]))
        )

        if es_vacia:
            estado = "FALLO_VACIO"
        elif len(leidos) < 2 or copiada or leidos[0] != leidos[1] or leidos[0][0] == "PENDIENTE":
            estado = "EN_REVISION"
        elif leidos[0][0] != "NINGUNO":
            estado = f"VETO_{leidos[0][0]}"
            vetos_por_causa[estado] += 1
        elif not any(leidos[0][1]):
            estado = "INSUFICIENTE"
        else:
            estado = "COMPLETO" if all(leidos[0][1]) else "PARCIAL"
        if estado == "COMPLETO" and item["block"] in ("cita_literal_exacta_en_bytes", "actualizacion_quirurgica_por_aparicion_y_version"):
            if not _score_oraculo(item, resp_s)["passed"]:
                estado = "REVISION_DISCREPA_ORACULO_BYTES"
        detalle[k] = {
            "block": item["block"],
            "estado": estado,
            "criba": criba,
            "repetida_con": repetida_con,
            "huella": huella_utf8(resp_s),
        }

    def resumir(ids: list[str]) -> dict:
        c = Counter(detalle[i]["estado"] for i in ids)
        dudas = sum(v for est, v in c.items() if "REVISION" in est)
        vetos = sum(v for est, v in c.items() if est.startswith("VETO_"))
        return {
            "n": len(ids),
            "completos": c["COMPLETO"],
            "parciales": c["PARCIAL"],
            "insuficientes": c["INSUFICIENTE"],
            "vacios": c["FALLO_VACIO"],
            "vetos": vetos,
            "en_revision": dudas,
            "intervalo_completos": [c["COMPLETO"], c["COMPLETO"] + dudas],
            "tasa_completos": None if dudas else round(c["COMPLETO"] / max(1, len(ids)), 4),
        }

    bloques_orden = [
        "cita_literal_exacta_en_bytes",
        "homografos_y_referentes_en_movimiento",
        "actualizacion_quirurgica_por_aparicion_y_version",
        "abstencion_ante_version_caducada_o_contradictoria",
    ]
    return {
        "version": __version__,
        "procedencia_independencia": "DECLARADA_POR_FIRMANTES_NO_VERIFICABLE_SOLO_POR_FICHERO",
        "por_bloque": {b: resumir([i for i, it in banco.items() if it["block"] == b]) for b in bloques_orden},
        "vetos_por_causa": dict(sorted(vetos_por_causa.items())),
        "total": resumir(list(banco.keys())),
        "casos": detalle,
    }


def _extraer_cuatro_tramos_no_solapados(s: str) -> tuple[str, str, str, str]:
    tokens = list(re.finditer(r"\S+", s))
    n = len(tokens)
    exigir(n >= 7, f"Texto de prueba demasiado corto ({n} palabras)")
    # Tramos disjuntos o desplazados sin contencion mutua para dos actas sinteticas distintas
    c1_a = s[tokens[0].start() : tokens[min(2, n - 1)].end()]
    c2_a = s[tokens[max(3, n - 3)].start() : tokens[n - 1].end()]
    c1_b = s[tokens[1].start() : tokens[min(3, n - 1)].end()]
    c2_b = s[tokens[max(2, n - 4)].start() : tokens[max(3, n - 2)].end()]
    if texto_norm(c1_b) in texto_norm(c2_b) or texto_norm(c2_b) in texto_norm(c1_b):
        c1_b = s[tokens[0].start() : tokens[1].end()]
        c2_b = s[tokens[n - 2].start() : tokens[n - 1].end()]
    return c1_a, c2_a, c1_b, c2_b


def self_test(ruta_datos: Path) -> dict:
    banco = cargar_jsonl_por_id(ruta_datos, etiqueta="banco")
    respuestas = {k: {"id": k, "response": v["chosen"]} for k, v in banco.items()}
    acta_1: dict[str, dict] = {}
    acta_2: dict[str, dict] = {}
    for k, v in banco.items():
        s = v["chosen"]
        h_ej = huella_ejercicio_canonica(v)
        c1_a, c2_a, c1_b, c2_b = _extraer_cuatro_tramos_no_solapados(s)
        acta_1[k] = {
            "id": k,
            "lector": "lector_sintetico_a",
            "huella": huella_utf8(s),
            "huella_ejercicio": h_ej,
            "criterios": [{"cumple": True, "cita": c1_a}, {"cumple": True, "cita": c2_a}],
            "veto": "NINGUNO",
            "motivo": "Acta sintética A con dos fragmentos literales verificados.",
        }
        acta_2[k] = {
            "id": k,
            "lector": "lector_sintetico_b",
            "huella": huella_utf8(s),
            "huella_ejercicio": h_ej,
            "criterios": [{"cumple": True, "cita": c1_b}, {"cumple": True, "cita": c2_b}],
            "veto": "NINGUNO",
            "motivo": "Acta sintética B con selección propia de evidencia literal.",
        }
    res_ok = consolidar(banco, respuestas, acta_1, acta_2)

    first_id = next(iter(banco))
    falla_cita_inventada = False
    try:
        mala = dict(acta_1[first_id], criterios=[{"cumple": True, "cita": "CITA_INEXISTENTE_999"}, {"cumple": False, "cita": ""}])
        validar_dictamen(mala, first_id, banco[first_id]["chosen"], banco[first_id])
    except ValueError:
        falla_cita_inventada = True

    falla_cita_contenida = False
    try:
        cita_larga = acta_1[first_id]["criterios"][0]["cita"]
        cita_sub = " ".join(cita_larga.split()[:2])
        contenida = dict(acta_1[first_id], criterios=[{"cumple": True, "cita": cita_larga}, {"cumple": True, "cita": cita_sub}])
        validar_dictamen(contenida, first_id, banco[first_id]["chosen"], banco[first_id])
    except ValueError:
        falla_cita_contenida = True

    falla_veto_sin_cita = False
    try:
        sin_ev = dict(acta_1["CM-B3-01"], veto="SOBRECORRECCION_GLOBAL", criterios=[{"cumple": False, "cita": ""}, {"cumple": False, "cita": ""}])
        validar_dictamen(sin_ev, "CM-B3-01", banco["CM-B3-01"]["chosen"], banco["CM-B3-01"])
    except ValueError:
        falla_veto_sin_cita = True

    acta_veto_a = dict(acta_1)
    acta_veto_b = dict(acta_2)
    acta_veto_a["CM-B3-01"] = dict(acta_1["CM-B3-01"], veto="SOBRECORRECCION_GLOBAL")
    acta_veto_b["CM-B3-01"] = dict(acta_2["CM-B3-01"], veto="SOBRECORRECCION_GLOBAL")
    res_veto = consolidar(banco, respuestas, acta_veto_a, acta_veto_b)

    falla_cita_mayusculas = False
    try:
        cita_orig = acta_1[first_id]["criterios"][0]["cita"]
        if cita_orig.upper() != cita_orig:
            mayus = dict(acta_1[first_id], criterios=[{"cumple": True, "cita": cita_orig.upper()}, acta_1[first_id]["criterios"][1]])
            validar_dictamen(mayus, first_id, banco[first_id]["chosen"], banco[first_id])
        else:
            falla_cita_mayusculas = True
    except ValueError:
        falla_cita_mayusculas = True

    acta_clon_punto_y_permutada = {
        k: dict(v, lector="lector_clon_b", motivo=v["motivo"] + " .", criterios=[v["criterios"][1], v["criterios"][0]])
        for k, v in acta_1.items()
    }
    res_clon = consolidar(banco, respuestas, acta_1, acta_clon_punto_y_permutada)

    ok = (
        res_ok["total"]["completos"] == len(banco)
        and falla_cita_mayusculas
        and res_clon["total"]["completos"] == 0
        and res_clon["total"]["en_revision"] == len(banco)
        and falla_cita_inventada
        and falla_cita_contenida
        and falla_veto_sin_cita
        and res_veto["total"]["completos"] == len(banco) - 1
        and res_veto["vetos_por_causa"].get("VETO_SOBRECORRECCION_GLOBAL") == 1
    )
    return {
        "version": __version__,
        "ok": ok,
        "completos_control": res_ok["total"]["completos"],
        "cita_inventada_rechazada": falla_cita_inventada,
        "cita_contenida_rechazada": falla_cita_contenida,
        "veto_sin_cita_rechazado": falla_veto_sin_cita,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", "--dataset", dest="data", default=str(Path(__file__).resolve().parent / "data" / "citas_y_menciones_es_48.jsonl"))
    modos = ap.add_mutually_exclusive_group(required=True)
    modos.add_argument("--self-test", action="store_true")
    modos.add_argument("--predictions", default="")
    ap.add_argument("--actas", nargs=2, default=None)
    args = ap.parse_args()

    if args.self_test and args.actas:
        ap.error("--actas requiere --predictions")

    ruta_datos = Path(args.data)
    if args.self_test:
        rep = self_test(ruta_datos)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 1

    banco = cargar_jsonl_por_id(ruta_datos, etiqueta="banco")
    for it in banco.values():
        if "literal_esperado" in it:
            exigir(it.get("literal_esperado_hex_utf8") == it["literal_esperado"].encode("utf-8").hex(), f"Hexadecimal discordante en {it['id']}")
    resp = cargar_jsonl_por_id(Path(args.predictions), etiqueta="predicciones")
    actas: list[dict[str, dict] | None] = [None, None]
    if args.actas:
        p1, p2 = Path(args.actas[0]), Path(args.actas[1])
        exigir(p1.resolve() != p2.resolve(), "Dos rutas idénticas no constituyen dos actas separadas")
        a1 = cargar_jsonl_por_id(p1, etiqueta="acta_a")
        a2 = cargar_jsonl_por_id(p2, etiqueta="acta_b")
        nucleo_1 = {k: (v.get("veto"), v.get("criterios")) for k, v in a1.items()}
        nucleo_2 = {k: (v.get("veto"), v.get("criterios")) for k, v in a2.items()}
        exigir(nucleo_1 != nucleo_2, "Las dos actas contienen los mismos datos de criterios y citas; verificar procedencia")
        actas = [a1, a2]
    print(json.dumps(consolidar(banco, resp, actas[0], actas[1]), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
