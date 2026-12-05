# MP4 Rescue

[![CI: GitHub Actions](https://img.shields.io/badge/CI-GitHub%20Actions-informational)](../../actions)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**Repair damaged MP4 / MOV / M4V videos — especially files recovered from a USB drive, SD card or disk with data-recovery software that won't play** (`moov atom not found`, “file corrupt”).

Everything runs **locally**: nothing is uploaded anywhere, and the original file is never modified.

**English** · [Español](#español)

---

## Contents

- [Why MP4 Rescue](#why-mp4-rescue)
- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [Command line](#command-line)
- [How it works](#how-it-works)
- [Tips for recovering deleted videos](#tips-for-recovering-deleted-videos)
- [Limits](#limits)
- [Development](#development)
- [License](#license)

## Why MP4 Rescue

Most MP4 repair tools always ask for a “healthy” reference video from the same camera. MP4 Rescue does not need one in the most common case: when the index (`moov`) survived but the beginning of the file was overwritten. It rebuilds the header and reuses the intact index, keeping video **and** audio.

| | MP4 Rescue | untrunc | recover_mp4 |
|---|---|---|---|
| Reference video required | Only when the index is lost or truncated | Always | Always |
| Keeps video **and** audio | Yes when the index survives or the audio table is readable | Depends on the case | Extracts streams separately |
| H.264 / H.265 (HEVC) | Yes (with and without index) | Yes | Mainly H.264 |
| Install | Python + optional FFmpeg | C++ build / prebuilt binaries + FFmpeg | Windows freeware + FFmpeg |
| GUI included | Yes | Separate GUI | No |
| Maturity for exotic cases | Growing | Very mature | Mature |

If you have a very unusual codec, a fragmented MP4 or a multi-slice recording, [untrunc](https://github.com/anthwlock/untrunc) is still the safer bet. MP4 Rescue focuses on the “undeleted file” scenario and on being easy to run on Windows, macOS and Linux.

## What it does

The tool picks a strategy automatically:

| Situation | What happens | Keeps |
|---|---|---|
| The index (`moov`) survived but the start of the file was overwritten (typical after undeleting) | Rebuilds the file header and reuses the intact index. No FFmpeg needed. | Video and audio, H.264 and H.265 |
| The index is lost or truncated and you provide a healthy video from the same device | Rebuilds a new index from the reference metadata, scans the video samples and repacks them. No FFmpeg needed. | Video; audio if its sample table also survived |
| The index is lost and there is no reference | Extracts the raw H.264/H.265 stream and repackages it with FFmpeg (asks for a short reference if the codec parameters are missing). | Video; audio only if the file contains ADTS AAC |
| The file is already fine | Tells you so. | — |

### New in 0.2

- `--analyze` / `--analyze --json`: inspect a file and get a diagnosis without repairing it.
- Index reconstruction with a reference video when the `moov` is missing or truncated.
- HEVC (H.265) support in the no-index method.
- Best-effort ADTS AAC recovery in the no-index method.

## Quick start

Requires **Python 3.10+**. FFmpeg is only needed for the no-index, no-reference method.

Download the ZIP (or clone the repository), then:

```bash
cd mp4rescue
pip install -r requirements.txt
python run_mp4rescue.py            # graphical app
```

Install as a package (optional):

```bash
pip install .
mp4rescue damaged.mp4 -o repaired.mp4      # command line
mp4rescue-gui                              # graphical app
```

Windows `.exe`, macOS and Linux builds are attached to each [release](../../releases) (built by GitHub Actions).

To build the executable yourself:

```bash
pip install pyinstaller customtkinter
pyinstaller --onefile --windowed --name MP4Rescue --collect-all customtkinter run_mp4rescue.py
```

## Command line

```bash
# Repair (work on a copy of the damaged file)
python -m mp4rescue.cli damaged.mp4 -o repaired.mp4

# Inspect first: structure, tracks, codecs and recommended strategy
python -m mp4rescue.cli damaged.mp4 --analyze
python -m mp4rescue.cli damaged.mp4 --analyze --json

# Rebuild the index using a healthy video from the same device
python -m mp4rescue.cli damaged.mp4 -o repaired.mp4 --ref healthy.mp4

# Index lost or no-index method: set the recording frame rate
python -m mp4rescue.cli damaged.mp4 -o repaired.mp4 --fps 30

# Message language
python -m mp4rescue.cli damaged.mp4 --lang en
```

Exit codes: `0` repaired / already intact, `1` error, `2` a reference video is needed.

## How it works

An MP4 stores its table of contents (`moov`) separately from the media data (`mdat`). Recovery tools often return the data with the first clusters overwritten, so players cannot find the index at the start.

1. **Index survived** — MP4 Rescue locates the surviving `moov`, checks frame by frame that the data still sits where the index says, and writes a new `ftyp` + `mdat` header in front of it.
2. **Index lost or truncated, reference available** — it reads the track layout, codec parameters and frame timing from the reference, scans the damaged `mdat` for NAL units, builds new sample tables and writes a fresh `moov` + `mdat`. Audio is included when its original sample table can still be read and matches the reference.
3. **No index, no reference** — it extracts length-prefixed NAL units as an Annex-B H.264/H.265 stream, borrows SPS/PPS/VPS from a reference file if one is supplied, detects ADTS AAC audio, and muxes everything with FFmpeg.

## Tips for recovering deleted videos

1. Stop writing to the drive as soon as you notice the deletion.
2. Save recovered files on a **different** disk and always work on a copy.
3. If a recovery tool gives several versions of the same file, try them all.
4. If the index is lost, try to find **any** short healthy video recorded with the same phone/camera (same codec and similar resolution): it can be used as the reference.

## Limits

- Works on **ISO-BMFF files (MP4 / MOV / M4V)**. Not AVI, MKV, etc.
- Fragmented MP4 (`moof`) is not supported yet.
- Overwritten data cannot be invented: if parts of the video were overwritten, those parts stay lost.
- Index reconstruction with a reference assumes roughly **one slice per frame**; multi-slice recordings may end up with timing issues.
- When the index is rebuilt from a reference, timing is taken from the reference. The raw no-index method uses `--fps` (default 25).
- If the index is lost and the codec parameters are not stored in the media data, a short reference video is required.
- The no-index, no-reference method only keeps audio when the file contains ADTS AAC.
- It is **not a medical or forensic tool**: do not rely on recovered footage for diagnosis or evidence without verifying it against the original.

Related, more specialised projects: [untrunc](https://github.com/anthwlock/untrunc), [recover_mp4](https://github.com/ActiveState/recover_mp4).

## Development

```bash
pip install pytest
python -m pytest -q          # needs ffmpeg and ffprobe in PATH
```

Project layout:

```text
mp4rescue/
├── core.py     # MP4 parsing, repair strategies, index reconstruction
├── cli.py      # command line: repair and --analyze
├── gui.py      # customtkinter interface
├── i18n.py     # Spanish / English messages
└── __main__.py # python -m mp4rescue
tests/
└── test_core.py
```

Ideas and pull requests are welcome. Run the tests before sending a PR, and **never attach real videos to issues** — they may contain personal or clinical data.

## License

MIT. Not affiliated with any commercial video-repair product.

---

## Español

**Repara vídeos MP4 / MOV / M4V dañados, sobre todo los recuperados de un pendrive, tarjeta SD o disco** con programas de recuperación que no se reproducen («archivo dañado», `moov atom not found`).

Todo se procesa **en tu equipo**: no se sube nada y el archivo original nunca se modifica.

**Español** · [English](#mp4-rescue)

### Contenido

- [Por qué MP4 Rescue](#por-qué-mp4-rescue)
- [Qué hace](#qué-hace)
- [Inicio rápido](#inicio-rápido)
- [Línea de comandos](#línea-de-comandos)
- [Cómo funciona](#cómo-funciona)
- [Consejos para recuperar vídeos borrados](#consejos-para-recuperar-vídeos-borrados)
- [Límites](#límites)
- [Desarrollo](#desarrollo)
- [Licencia](#licencia)

### Por qué MP4 Rescue

La mayoría de herramientas siempre piden un vídeo sano de referencia de la misma cámara. MP4 Rescue no lo necesita en el caso más habitual: cuando el índice (`moov`) sobrevive pero el principio del archivo fue pisado. Reconstruye la cabecera y reutiliza el índice intacto, conservando vídeo **y** audio.

| | MP4 Rescue | untrunc | recover_mp4 |
|---|---|---|---|
| Vídeo de referencia | Solo si el índice se perdió o está cortado | Siempre | Siempre |
| Conserva vídeo **y** audio | Sí cuando el índice sobrevive o la tabla de audio es legible | Depende del caso | Extrae los flujos por separado |
| H.264 / H.265 (HEVC) | Sí (con y sin índice) | Sí | Principalmente H.264 |
| Instalación | Python + FFmpeg opcional | Compilar C++ / binarios + FFmpeg | Freeware de Windows + FFmpeg |
| Interfaz gráfica | Incluida | GUI aparte | No |
| Madurez en casos exóticos | En crecimiento | Muy madura | Madura |

Si tienes un códec muy raro, un MP4 fragmentado o una grabación con varios slices por fotograma, [untrunc](https://github.com/anthwlock/untrunc) sigue siendo más seguro. MP4 Rescue se centra en el caso del «archivo borrado recuperado» y en ser fácil de ejecutar en Windows, macOS y Linux.

### Qué hace

La herramienta elige la estrategia automáticamente:

| Situación | Qué hace | Conserva |
|---|---|---|
| El índice (`moov`) sobrevive pero el principio del archivo fue pisado (lo típico al recuperar borrados) | Reconstruye la cabecera y reutiliza el índice intacto. No necesita FFmpeg. | Vídeo y audio, H.264 y H.265 |
| El índice se perdió o está cortado y das un vídeo sano del mismo aparato | Reconstruye un índice nuevo con los metadatos de la referencia, escanea las muestras de vídeo y las vuelve a empaquetar. No necesita FFmpeg. | Vídeo; audio si su tabla de muestras también sobrevivió |
| El índice se perdió y no hay referencia | Extrae el flujo H.264/H.265 en bruto y lo empaqueta con FFmpeg (pide una referencia corta si faltan los parámetros de códec). | Vídeo; audio solo si el archivo contiene AAC ADTS |
| El archivo ya está bien | Te avisa. | — |

#### Novedades de la 0.2

- `--analyze` / `--analyze --json`: inspecciona un archivo y da un diagnóstico sin repararlo.
- Reconstrucción del índice con un vídeo de referencia cuando falta el `moov` o está cortado.
- Soporte de HEVC (H.265) en el método sin índice.
- Recuperación de audio AAC ADTS de mejor esfuerzo en el método sin índice.

### Inicio rápido

Requiere **Python 3.10+**. FFmpeg solo hace falta para el método sin índice y sin referencia.

Descarga el ZIP (o clona el repositorio) y después:

```bash
cd mp4rescue
pip install -r requirements.txt
python run_mp4rescue.py            # aplicación gráfica
```

Instalar como paquete (opcional):

```bash
pip install .
mp4rescue danado.mp4 -o reparado.mp4      # línea de comandos
mp4rescue-gui                             # aplicación gráfica
```

En cada *release* hay ejecutables para Windows, macOS y Linux (compilados por GitHub Actions).

Para compilarlo tú mismo:

```bash
pip install pyinstaller customtkinter
pyinstaller --onefile --windowed --name MP4Rescue --collect-all customtkinter run_mp4rescue.py
```

### Línea de comandos

```bash
# Reparar (trabaja siempre con una copia del archivo dañado)
python -m mp4rescue.cli danado.mp4 -o reparado.mp4

# Inspeccionar antes: estructura, pistas, códecs y estrategia recomendada
python -m mp4rescue.cli danado.mp4 --analyze
python -m mp4rescue.cli danado.mp4 --analyze --json

# Reconstruir el índice con un vídeo sano del mismo aparato
python -m mp4rescue.cli danado.mp4 -o reparado.mp4 --ref sano.mp4

# Índice perdido o método sin índice: indica los FPS de grabación
python -m mp4rescue.cli danado.mp4 -o reparado.mp4 --fps 30

# Idioma de los mensajes
python -m mp4rescue.cli danado.mp4 --lang es
```

Códigos de salida: `0` reparado / ya estaba bien, `1` error, `2` hace falta un vídeo de referencia.

### Cómo funciona

Un MP4 guarda su índice (`moov`) separado de los datos (`mdat`). Los programas de recuperación suelen devolver los datos con los primeros bloques pisados, así que el reproductor no encuentra el índice al principio.

1. **El índice sobrevivió** — localiza el `moov`, comprueba fotograma a fotograma que los datos siguen en su sitio y escribe una cabecera nueva `ftyp` + `mdat` delante.
2. **Índice perdido o cortado, con referencia** — lee la estructura de pistas, los parámetros de códec y el tiempo de los fotogramas de la referencia, escanea el `mdat` dañado en busca de unidades NAL, construye tablas de muestras nuevas y escribe un `moov` + `mdat` nuevos. Incluye audio cuando su tabla de muestras original todavía se puede leer y coincide con la referencia.
3. **Sin índice y sin referencia** — extrae las unidades NAL con prefijo de longitud como flujo Annex-B H.264/H.265, toma SPS/PPS/VPS de una referencia si se aporta, detecta audio AAC ADTS y lo empaqueta todo con FFmpeg.

### Consejos para recuperar vídeos borrados

1. Deja de escribir en el disco en cuanto notes el borrado.
2. Guarda lo recuperado en **otro** disco y trabaja siempre con una copia.
3. Si el programa de recuperación da varias versiones del mismo archivo, pruébalas todas.
4. Si el índice se perdió, intenta encontrar **cualquier** vídeo sano corto grabado con el mismo móvil/cámara (mismo códec y resolución parecida): sirve como referencia.

### Límites

- Solo contenedores **ISO-BMFF (MP4 / MOV / M4V)**. No AVI, MKV, etc.
- Los MP4 fragmentados (`moof`) todavía no están soportados.
- Los datos sobrescritos no se pueden inventar: si partes del vídeo se pisaron, esas partes se pierden.
- La reconstrucción del índice con referencia supone aproximadamente **un slice por fotograma**; las grabaciones con varios slices pueden quedar con problemas de tiempo.
- Cuando el índice se reconstruye con una referencia, el tiempo se toma de la referencia. El método sin índice y sin referencia usa `--fps` (25 por defecto).
- Si el índice se perdió y los parámetros de códec no están dentro de los datos, hace falta un vídeo de referencia corto.
- El método sin índice y sin referencia solo conserva audio si el archivo contiene AAC ADTS.
- **No es una herramienta médica ni forense**: no uses imágenes recuperadas para diagnóstico o como prueba sin verificarlas contra el original.

Proyectos relacionados, más especializados: [untrunc](https://github.com/anthwlock/untrunc), [recover_mp4](https://github.com/ActiveState/recover_mp4).

### Desarrollo

```bash
pip install pytest
python -m pytest -q          # necesita ffmpeg y ffprobe en el PATH
```

Estructura del proyecto:

```text
mp4rescue/
├── core.py     # análisis MP4, estrategias de reparación, reconstrucción del índice
├── cli.py      # línea de comandos: reparar y --analyze
├── gui.py      # interfaz con customtkinter
├── i18n.py     # mensajes en español / inglés
└── __main__.py # python -m mp4rescue
tests/
└── test_core.py
```

Las ideas y los pull requests son bienvenidos. Ejecuta los tests antes de enviar un PR y **no subas nunca vídeos reales a los issues**: pueden contener datos personales o clínicos.

### Licencia

MIT. No está afiliado a ningún producto comercial de reparación de vídeo.
