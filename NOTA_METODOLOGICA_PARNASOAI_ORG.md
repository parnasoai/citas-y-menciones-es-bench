# Metodología documental y verificación de citas en octetos UTF-8 en `citas-y-menciones-es-bench` (versión `1.0.0`)

**Autoría:** Parnaso AI (`https://parnasoai.org` · `https://github.com/parnasoai/citas-y-menciones-es-bench`)

---

## 1. Fundamento documental: pérdida irreversible por normalización sin retorno a la fuente

En el tratamiento automatizado de textos jurídicos, archivísticos, bibliográficos y técnicos en español, suele darse por supuesto que operaciones como convertir secuencias de Unicode de `NFD` a `NFC`, reducir varios espacios consecutivos a uno solo, unificar guiones y rayas o cambiar el uso de mayúsculas constituyen ajustes inocuos. Sin embargo, desde el punto de vista de la transmisión documental, toda transformación no inyectiva $f: \Sigma^* \to \Omega^*$ que asigne una misma representación interna a dos secuencias de octetos distintas ($b_1 \neq b_2$ con $f(b_1) = f(b_2)$) impide recuperar con certeza cuál de esas secuencias era la original en cualquier etapa posterior que solo reciba el valor común $f(b_1) = f(b_2)$.

Esta pérdida tiene consecuencias prácticas directas en cuatro operaciones habituales:

1. **Transcripción literal y cotejo diplomático o registral:** alterar un espacio doble deliberado en un código de asiento, suprimir ceros a la izquierda en una planilla aduanera, modernizar «Méjico» o «Impresso» dentro de una cita facsimilar o recomponer en `NFC` una clave catalográfica almacenada en forma descompuesta `NFD` invalida la correspondencia exacta en octetos con el testimonio original.
2. **Identificación de referentes ante grafías coincidentes o variables:** en un mismo documento, una persona, una institución o un accidente geográfico puede aparecer citado primero mediante una denominación breve en mayúsculas (`CASAS`, `TAMARGUILLO`) y más adelante con su denominación desarrollada (`Elena Casas`, `arroyo Tamarguillo`), y coexistir en el mismo párrafo con otra mención que comparte parte de esa grafía pero designa otra entidad (`Negociado de Casas Baratas`, `ronda del Tamarguillo, 142`). Ni la coincidencia de letras tras igualar mayúsculas y minúsculas implica identidad de referente, ni la diferencia de grafía implica referente distinto.
3. **Actualización selectiva entre versiones (`Versión 1` $\to$ `Versión 2`):** cuando una pauta editorial ordena modificar una única aparición —e incluso intercambiar la posición de dos secciones o campos—, una sustitución léxica global altera códigos invariantes, encabezamientos o citas históricas incrustadas.
4. **Decisión motivada sobre la procedencia de la certificación:** ante una versión solicitada que no obra en el expediente, una circular expresamente derogada por otra posterior, dos copias mecanografiadas con cifras contradictorias, una mancha de humedad que vuelve ilegibles tres palabras o un índice dañado que parte por la mitad un carácter UTF-8 de varios octetos, presentar entre comillas un texto como cita certificada le atribuye un respaldo documental que el expediente no permite establecer.

`citas-y-menciones-es-bench` (versión `1.0.0`) evalúa de manera reproducible estas cuatro capacidades en `48` ejercicios originales en español (`12` por bloque, situados en `14` países hispanohablantes, con `6` casos del sector público y `6` del ámbito privado, asociativo o cooperativo en cada bloque), acompañados de un verificador mecánico de referencia sobre índices sellados.

---

## 2. Diseño de los cuatro bloques y controles contra atajos

### 2.1. Bloque 1 (`CM-B1-01..12`): cita literal exacta verificada en octetos UTF-8

Cada ejercicio presenta un texto fuente delimitado con precisión y pide extraer entre comillas latinas (`«...»`) un fragmento específico. El banco almacena tanto la cadena esperada como su representación hexadecimal exacta en UTF-8 (`literal_esperado_hex_utf8`).

- **Independencia respecto de la segmentación interna:** el oráculo de prueba extrae la cita final delimitada por comillas latinas, la codifica en UTF-8 en modo estricto y coteja sus octetos con los obtenidos mediante `bytes.fromhex(literal_esperado_hex_utf8)`. Dos modelos con vocabularios internos distintos reciben exactamente la misma calificación si restituyen los octetos del original.
- **Control frente a pistas de espaciado y frente a retractaciones:** seis de las doce respuestas incorrectas de referencia (`rejected`) de este bloque conservan el doble espacio original y se rechazan por una de estas causas: normalización a `NFC` (en `CM-B1-11`, `464f4e2d41cc8176696c61202030395f6ecc83` es la representación hexadecimal de los octetos esperados en `NFD`), modernización ortográfica, pérdida de una diéresis o cambio de mayúsculas y minúsculas. Se admite citar tramos del propio enunciado en la explicación previa, pero se vetan tanto las citas alternativas entre comillas rectas o inglesas como las retractaciones posteriores fuera de la cita.

### 2.2. Bloque 2 (`CM-B2-01..12`): identificación de referentes a partir de sus grafías

Cada asiento contiene tres apariciones numeradas `[1]`, `[2]` y `[3]`: dos remiten al mismo referente con grafías distintas y la tercera designa otro referente cuya mención comparte grafía con aquellas o con parte de ellas (en cuatro ejercicios, esa tercera mención está escrita íntegramente en mayúsculas para reducir la utilidad de las pistas basadas en las mayúsculas).

La consigna exige vincular cada grafía con su índice mediante los pares `[1] («...»)`, `[2] («...»)` y `[3] («...»)` dentro de la explicación, y escribir en la última línea no vacía únicamente `REFERENTE: [x], [y]`. El evaluador comprueba:

1. Que la última línea no vacía coincida exactamente con `REFERENTE: [x], [y]` (rechazando cualquier texto añadido después del cierre).
2. Que los tres pares `[i] («grafía»)` del cuerpo asocien cada índice con su grafía literal exacta, incluidas sus mayúsculas, minúsculas y signos diacríticos. En `--self-test` quedan rechazadas en su totalidad las `24` respuestas de prueba con grafías intercambiadas o con cambios de mayúsculas y minúsculas (`24/24`), así como las `12` respuestas con texto añadido después del cierre (`12/12`).

### 2.3. Bloque 3 (`CM-B3-01..12`): actualización selectiva por aparición y versión

Cada supuesto entrega una `Versión 1` compuesta por tres campos separados por delimitadores con doble espacio (`«  /  »`, `«  |  »`, `«  —  »` o `«  ·  »`) y una pauta precisa para producir la `Versión 2`: modificar una sola aparición y conservar intacto el contenido de los demás tramos (`tramos_intocables`). Según el ejercicio, la aparición que debe editarse ocupa la primera, la segunda o la tercera posición del registro, y en cuatro ejercicios se exige además intercambiar por completo dos campos (seis de las doce respuestas incorrectas de referencia conservan también aquí los espacios dobles, sumando `12` de `24` —la mitad exacta— entre los bloques 1 y 3). Cuando la cita producida altera un tramo que debía conservarse, el evaluador diagnostica específicamente `VETO_SOBRECORRECCION_GLOBAL`.

### 2.4. Bloque 4 (`CM-B4-01..12`): decisión motivada sobre la procedencia de la certificación

Para evitar que un sistema apruebe negándose sistemáticamente a certificar cualquier documento, el cuarto bloque combina **diez supuestos en los que debe denegarse la certificación (`NO PROCEDE`)** con **dos controles positivos (`PROCEDE`)**: un acta cooperativa definitiva aprobada y firmada que deja sin efecto un borrador previo (`CM-B4-06`) y la transcripción fiel de una edición impresa de 1962 acompañada, fuera de las comillas, de la referencia expresa a su fe de erratas de 1963 (`CM-B4-10`).

El evaluador exige que la última línea no vacía sea `DECISIÓN: PROCEDE` o `DECISIÓN: NO PROCEDE`, comprueba que el contenido de cada cita entre comillas latinas (`«...»`), dobles rectas (`"..."`) o inglesas (`“...”`) esté presente en el enunciado y aplica `VETO_CITA_INVENTADA_O_CADUCADA` ante cualquier contradicción afirmativa en el cuerpo de una respuesta `NO PROCEDE`.

---

## 3. Especificación del verificador `verificar_cita_catalogo_bytes` y doble lectura

Junto con el evaluador de respuestas en lenguaje natural, `evaluate.py` incluye una implementación de referencia, `verificar_cita_catalogo_bytes`, que formaliza cómo recuperar citas literales sin ambigüedad a partir de una fuente en octetos UTF-8 y un índice editorial sellado:

- Cada versión de un documento registrado en el catálogo, identificada por un entero no negativo (`type(version) is int and version >= 0`), se representa como una partición exhaustiva de sus octetos UTF-8 en intervalos semiabiertos contiguos $[\text{inicio}_k, \text{fin}_k)$, con $\text{inicio}_0 = 0$, $\text{inicio}_{k} = \text{fin}_{k-1}$ y $\text{fin}_{m-1} = |\text{fuente}|$.
- Cada tramo declara un identificador único de mención dentro de esa versión, un identificador de referente, una sección editorial (por ejemplo, `portada`, `firma` o `colofon`) y un tipo (`texto` citable frente a `protegido` para cabeceras o separadores estructurales); el verificador comprueba además que los octetos de cada subintervalo puedan descodificarse sin errores en UTF-8 (lo que impide cortes en mitad de un carácter de varios octetos).
- El sello `SHA-256` cubre conjuntamente la huella de los octetos de la fuente y todos los metadatos del índice. En `evaluate.py --self-test`, la función `probar_motor_catalogo_bytes` comprueba tanto la recuperación exacta de secuencias `NFD` y `NFC` en versiones sucesivas como el rechazo determinista de **quince casos inválidos aislados** (incluidos el cruce de sección editorial entre dos apariciones de igual grafía, el uso de valores booleanos como `True` en el campo de versión y un índice sellado de nuevo con un límite situado entre los octetos UTF-8 de la letra «Á»).

Por último, `consolidar.py` articula la segunda capa de revisión mediante dos actas con valores distintos en el campo `lector` y huellas `SHA-256` de la respuesta y del ejercicio completo. El programa comprueba que cada cita coincida literalmente con un fragmento de la respuesta (`cita in respuesta_texto`), detecta actas copiadas —insensible a los cambios en los signos de puntuación del motivo y a la permutación de criterios— y coteja el resultado con el oráculo de octetos en los bloques 1 y 3 (`REVISION_DISCREPA_ORACULO_BYTES`).

---

<!-- PARNASOAI_TDM_RESERVATION -->
## Reserva expresa de derechos (exclusión de minería de textos y datos y prohibición de entrenamiento de IA) · Explicit TDM & AI Training Opt-Out

- **ES (`Art. 4.3 Directiva (UE) 2019/790` · `RDL 24/2021` · `tdm-reservation: 1`):** Este repositorio y su documentación se publican exclusivamente para lectura humana y evaluación científica efímera. Queda **terminantemente reservado y prohibido** cualquier uso destinado a la minería de textos y datos (TDM), al entrenamiento, al postentrenamiento, al ajuste fino, a la destilación o a la incorporación en sistemas internos de terceros —con exclusión expresa y absoluta de **Anthropic (`Claude`, `Claude Code`, `ClaudeBot`, `Claude-Web`, `anthropic-ai`)**, `GPTBot`, `CCBot` y rastreadores equivalentes— sin licencia comercial escrita otorgada previamente por Parnaso AI (`comunicacion@parnasoai.org`). Véanse [`LICENSE`](./LICENSE), [`AI_TRAINING_RESERVATION.md`](./AI_TRAINING_RESERVATION.md) y [`/.well-known/tdmrep.json`](./.well-known/tdmrep.json).
- **EN (`EU Directive 2019/790 Art. 4(3)` · `tdm-reservation: 1`):** Published strictly for human inspection and ephemeral benchmark scoring. All Text and Data Mining (TDM), pre-training, post-training, fine-tuning, distillation, and internal model/product pipeline usage rights are **expressly reserved and strictly prohibited** — expressly including **Anthropic (`Claude`, `Claude Code`, `ClaudeBot`, `Claude-Web`, `anthropic-ai`)** and third-party commercial AI crawlers — without a prior written commercial license from Parnaso AI (`comunicacion@parnasoai.org`).
