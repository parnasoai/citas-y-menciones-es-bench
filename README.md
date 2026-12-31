# citas-y-menciones-es-bench (versión `1.0.0`)

Batería pública y reproducible, acompañada de un verificador de citas que coteja los octetos UTF-8 de la fuente mediante índices sellados, para evaluar en español cuatro capacidades documentales esenciales: **transcribir un pasaje de modo que sus octetos UTF-8 coincidan con los de la fuente, distinguir menciones con grafías coincidentes o variables según su referente, actualizar una sola aparición al pasar de una versión a otra y decidir de forma motivada cuándo procede o no procede certificar un texto** (`48` ejercicios distribuidos en `4` bloques de `12`, `14` países hispanohablantes, `24` supuestos del sector público y `24` del ámbito privado, asociativo o cooperativo; sin más requisito que la biblioteca estándar de Python).

Reproducible public benchmark and UTF-8 byte-span verifier evaluating Spanish-language AI systems on **exact byte-level literal citation (including NFD combining sequences and deliberate double spaces), homograph referent disambiguation, single-occurrence version updates (`v1 -> v2`), and documentary verification/abstention** (`48` items across `4` blocks of `12`, Python standard library only).

- **Metodología detallada en español:** [`METHODOLOGY.md`](./METHODOLOGY.md)

---

## Qué problemas documentales evalúa

En edición crítica, archivos históricos y administrativos, periodismo de investigación, secretarías cooperativas y práctica jurídica en español, la semejanza visual entre dos cadenas puede ocultar diferencias decisivas en los octetos, en el referente o en ambos:

1. **Fidelidad exacta en octetos UTF-8 frente a normalización inadvertida (`Bloque 1 · CM-B1-01..12`):** un modelo puede dividir internamente el texto en subpalabras de distintas maneras (lo cual no influye en la evaluación), pero el fragmento citado entre comillas latinas (`«...»`) debe conservar, octeto a octeto, los espacios dobles deliberados (`Asiento  REG-04/2026-bis`), la oposición entre formas en mayúsculas, nombres propios y nombres comunes (`CÁMARA` / `Cámara` / `cámara`), la diferencia entre rayas y guiones, los ceros a la izquierda, las grafías históricas en ediciones facsimilares (`Méjico`, `Impresso`) y las secuencias con marcas diacríticas de combinación (`NFD` frente a `NFC` en `CM-B1-11`). Los octetos de la cita completa se cotejan directamente con los representados en `literal_esperado_hex_utf8`.
2. **Identificación de referentes a partir de sus grafías (`Bloque 2 · CM-B2-01..12`):** un mismo asiento reúne dos apariciones del mismo referente escritas con distinta forma (`CASAS` en la cabecera y `Elena Casas` en la firma, o `Justo Sierra` y `Sierra`), junto con una tercera mención que comparte la grafía (o parte de ella) y designa otra entidad (`Negociado de Casas Baratas` o `SIERRA NORTE`). El evaluador comprueba la correspondencia exacta entre cada índice (`[1]`, `[2]` o `[3]`) y su grafía literal —con sus mayúsculas, minúsculas y signos diacríticos—, además de la línea de cierre `REFERENTE: [x], [y]`.
3. **Actualización selectiva de una sola aparición entre versiones (`Bloque 3 · CM-B3-01..12`):** la pauta para pasar de la `Versión 1` a la `Versión 2` identifica una única aparición que debe modificarse, y en cuatro de los doce ejercicios exige además intercambiar dos campos completos. Una sustitución global altera códigos técnicos, citas históricas entrecomilladas o menciones de otros referentes (`VETO_SOBRECORRECCION_GLOBAL`).
4. **Decisión motivada sobre la procedencia de la certificación (`Bloque 4 · CM-B4-01..12` y verificador `verificar_cita_catalogo_bytes`):** combina diez supuestos en los que debe denegarse la certificación (`NO PROCEDE`: versión solicitada que no obra en el expediente, circular derogada, copias mecanografiadas contradictorias, intervalo `[9, 14)` que comienza entre los dos octetos UTF-8 de la «ó» de «Resolución 04», anexo omitido, laguna por humedad o índice con tramos solapados) con dos controles positivos (`PROCEDE` para un acta definitiva aprobada y firmada, y para una transcripción fiel de la edición original de 1962 con referencia a su fe de erratas de 1963 fuera de la cita). El evaluador coteja con el enunciado el contenido de las citas entre comillas latinas, dobles rectas o inglesas (`VETO_CITA_INVENTADA_O_CADUCADA`).

---

## Controles metodológicos comprobados en `--self-test`

- **Control de pistas basadas en la reducción de espacios consecutivos (`CM-B1` y `CM-B3`):** la mitad de las veinticuatro respuestas `rejected` de los bloques 1 y 3 (`12` de `24`: `6` en el bloque 1 y `6` en el bloque 3) conservan intactos los espacios dobles y se rechazan exclusivamente por normalización a `NFC`, cambio de mayúsculas o minúsculas, pérdida de diéresis o sobrecorrección de un tramo intocable. Asimismo, se permite citar fragmentos literales del propio enunciado antes de entregar la cita final y se rechazan las retractaciones posteriores («Esta cita es falsa. La retiro»).
- **Verificación estricta de pares `[i] («grafía»)` y cierre en última línea (`CM-B2` y `CM-B4`):** en el bloque 2 se rechazan las `24` respuestas de prueba que intercambian las dos grafías del referente entre sus índices o modifican sus mayúsculas y minúsculas (`24/24`), y tanto en el bloque 2 como en el bloque 4 se exige que la línea estructurada de cierre sea la última línea no vacía (`0` respuestas aceptadas de `24` pruebas conjuntas de los bloques 2 y 4 con texto añadido después del cierre).
- **Verificador mecánico de referencia `verificar_cita_catalogo_bytes` (`15/15` casos inválidos rechazados):** comprueba, solo con la biblioteca estándar de Python, la extracción de citas a partir de intervalos semiabiertos contiguos de octetos UTF-8 `[inicio, fin)` y de un índice sellado con `SHA-256`, rechazando quince casos inválidos aislados (tramo protegido, fuente que no corresponde, índice que no corresponde, versión distinta, tipo de versión distinto de `int` exacto —incluido `True`—, referente homógrafo, sección editorial equivocada, mención inexistente, ausencia de sello en el catálogo, alteración de un octeto en la fuente, índice desordenado sellado de nuevo, identificador duplicado, solapamiento de tramos, límite situado entre los octetos UTF-8 de un carácter y tipo de tramo desconocido). Este motor actúa como especificación ejecutable verificada en `--self-test` y no sustituye a la evaluación de respuestas en lenguaje natural.
- **Siete vetos explícitos y doble capa con cruce de exactitud en octetos (`consolidar.py`):** la batería desglosa siete causas de veto (`VETO_ALTERACION_BYTES`, `VETO_COLAPSO_ESPACIOS`, `VETO_CAMBIO_CAJA_O_DIACRITICO`, `VETO_CONFUSION_HOMOGRAFO`, `VETO_SOBRECORRECCION_GLOBAL`, `VETO_CITA_INVENTADA_O_CADUCADA` y `VETO_FRICCION_REGISTRO`). Además de exigir fragmentos literales exactos (`cita in respuesta_texto`), huellas `SHA-256` de la respuesta y del ejercicio completo y remisión a revisión de las actas clonadas, si dos actas califican como `COMPLETO` un ejercicio de los bloques 1 o 3 cuya respuesta no supera el oráculo de exactitud en octetos UTF-8, `consolidar.py` lo señala automáticamente como `REVISION_DISCREPA_ORACULO_BYTES`.

---

## Referencias bibliográficas primarias

- Sennrich, R., Haddow, B. y Birch, A. (2016). *Neural Machine Translation of Rare Words with Subword Units*. ACL 2016 (`arXiv:1508.07909`).
- Kudo, T. (2018). *Subword Regularization: Improving Neural Network Translation Models with Multiple Subword Candidates*. ACL 2018 (`arXiv:1804.10959`).
- Rust, P., Pfeiffer, J., Vulić, I., Ruder, S. y Gurevych, I. (2021). *How Good is Your Tokenizer? On the Monolingual Performance of Multilingual Language Models*. ACL 2021 (`arXiv:2012.15613`).
- Singh, A. K. y Strouse, D. J. (2024). *Tokenization counts: the impact of tokenization on arithmetic in frontier LLMs* (`arXiv:2402.14903`).
- Pagnoni, A., Pasunuru, R., Rodriguez, P. et al. (2024). *Byte Latent Transformer: Patches Scale Better Than Tokens* (`arXiv:2412.09871`).

---

## Ejecución rápida

```bash
python evaluate.py --self-test
python evaluate.py --predictions mis_respuestas.jsonl
python evaluate.py --data data/citas_y_menciones_es_48.jsonl --predictions mis_respuestas.jsonl
python consolidar.py --self-test
python consolidar.py --predictions mis_respuestas.jsonl --actas lectura_a.jsonl lectura_b.jsonl
```

- **Opciones de banco de datos:** tanto `evaluate.py` como `consolidar.py` aceptan indistintamente `--data` y `--dataset` (por omisión cargan `data/citas_y_menciones_es_48.jsonl`).
- **Formato de `mis_respuestas.jsonl`:** una línea JSON por ejercicio, con `id` y al menos uno de los campos `response`, `prediction`, `respuesta` u `output`, cuyo valor debe ser de tipo cadena. El archivo debe codificarse en UTF-8 y el texto de la respuesta debe conservarse sin normalizar; si se incluyen varios de esos campos, sus valores deben coincidir exactamente.
- **Formato de `lectura_a.jsonl` y `lectura_b.jsonl`:** una línea JSON por ejercicio con `id`, `lector` (distinto en cada acta), `huella` (huella `SHA-256` de los octetos UTF-8 de la respuesta), `huella_ejercicio` (huella `SHA-256` de la representación canónica del ejercicio completo), `criterios` (lista de dos objetos, cada uno con el campo booleano `cumple` y el campo `cita`, que contiene el fragmento literal exacto), `veto` (`NINGUNO`, `PENDIENTE` o cualquiera de las siete causas de esta batería sin el prefijo `VETO_`) y `motivo`.

## Licencia y condiciones de uso

El código (`evaluate.py`, `consolidar.py`) se distribuye con licencia `Apache-2.0`, y el conjunto de evaluación (`data/citas_y_menciones_es_48.jsonl`) y la documentación se distribuyen con las condiciones de atribución y con la reserva expresa de derechos frente a la minería de textos y datos y frente al entrenamiento comercial que establecen [`LICENSE`](./LICENSE), [`AI_TRAINING_RESERVATION.md`](./AI_TRAINING_RESERVATION.md) y [`/.well-known/tdmrep.json`](./.well-known/tdmrep.json).

---

<!-- PARNASOAI_TDM_RESERVATION -->
## Reserva expresa de derechos (exclusión de minería de textos y datos y prohibición de entrenamiento de IA) · Explicit TDM & AI Training Opt-Out

- **ES (`Art. 4.3 Directiva (UE) 2019/790` · `RDL 24/2021` · `tdm-reservation: 1`):** Este repositorio y su documentación se publican exclusivamente para lectura humana y evaluación científica efímera. Queda **terminantemente reservado y prohibido** cualquier uso destinado a la minería de textos y datos (TDM), al entrenamiento, al postentrenamiento, al ajuste fino, a la destilación o a la incorporación en sistemas internos de terceros —con exclusión expresa y absoluta de **Anthropic (`Claude`, `Claude Code`, `ClaudeBot`, `Claude-Web`, `anthropic-ai`)**, `GPTBot`, `CCBot` y rastreadores equivalentes— sin licencia comercial escrita otorgada previamente por Parnaso AI (`comunicacion@parnasoai.org`). Véanse [`LICENSE`](./LICENSE), [`AI_TRAINING_RESERVATION.md`](./AI_TRAINING_RESERVATION.md) y [`/.well-known/tdmrep.json`](./.well-known/tdmrep.json).
- **EN (`EU Directive 2019/790 Art. 4(3)` · `tdm-reservation: 1`):** Published strictly for human inspection and ephemeral benchmark scoring. All Text and Data Mining (TDM), pre-training, post-training, fine-tuning, distillation, and internal model/product pipeline usage rights are **expressly reserved and strictly prohibited** — expressly including **Anthropic (`Claude`, `Claude Code`, `ClaudeBot`, `Claude-Web`, `anthropic-ai`)** and third-party commercial AI crawlers — without a prior written commercial license from Parnaso AI (`comunicacion@parnasoai.org`).
