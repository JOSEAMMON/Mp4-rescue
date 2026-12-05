# MP4 Rescue

**English** · [Español](#español)

Repair damaged MP4/MOV videos, especially files recovered from a USB drive, SD card or disk with data-recovery software that won't play ("file corrupt", `moov atom not found`).
Everything runs **locally**: nothing is uploaded anywhere. The original file is never modified.

## What it does

MP4 Rescue picks a strategy automatically:

| Situation | What happens |
|---|---|
| The index (`moov`) survived but the start of the file was overwritten (typical after undeleting) | Rebuilds the file header and reuses the intact index. Keeps **video and audio**, H.264 and H.265. No FFmpeg needed. |
| The index is lost but raw H.264 video is present | Extracts the video stream and repackages it with FFmpeg (**no audio**). If the stream lacks its SPS/PPS parameters, asks for a short healthy video from the *same device* to borrow them from. |
| The file is already fine | Tells you so. |

### Limits (please read)
- Works on **ISO-BMFF files (MP4/MOV/M4V)**. Not AVI, MKV, etc.
- Fragmented or overwritten data cannot be invented: if parts of the video were overwritten, those parts stay lost.
- The no-index method only supports H.264 and drops audio. Frame rate has to be given (default 25).
- It is **not a medical or forensic tool**: do not rely on recovered footage for diagnosis or evidence without verifying it against the original.
- Related, more specialised projects: [untrunc](https://github.com/anthwlock/untrunc), [recover_mp4](https://github.com/ActiveState/recover_mp4).

## Install & use

Requires Python 3.10+. FFmpeg is only needed for the no-index method.

```bash
git clone https://github.com/<your-user>/mp4rescue.git
cd mp4rescue
pip install -r requirements.txt
python run_mp4rescue.py            # graphical app
python -m mp4rescue.cli damaged.mp4 -o repaired.mp4      # command line
```

Windows `.exe` / macOS / Linux builds are attached to each [release](../../releases) (built by GitHub Actions).
To build yourself: `pip install pyinstaller customtkinter` then
`pyinstaller --onefile --windowed --collect-all customtkinter run_mp4rescue.py`.

### Tips for recovering deleted videos
1. Stop writing to the drive as soon as you notice the deletion.
2. Save recovered files on a *different* disk and work on a copy.
3. If a recovery tool gives several versions of the same file, try them all.

## How it works
An MP4 stores its table of contents (`moov`) separately from the data (`mdat`). Recovery tools often return the data with the first cluster overwritten, so players cannot find the index at the start. MP4 Rescue locates the surviving `moov`, checks frame by frame that the data still sits where the index says, and writes a new `ftyp` + `mdat` header in front of it.

## Contributing
Issues and pull requests are welcome. Run the tests with `pip install pytest && python -m pytest` (needs FFmpeg). **Never attach real videos to issues** — they may contain personal or clinical data.
Ideas: drag & drop, HEVC without index, fragmented MP4 (`moof`), more containers, audio recovery in the no-index mode.

## License
MIT. Not affiliated with any commercial video-repair product.

---

## Español

Repara vídeos MP4/MOV dañados, sobre todo los **recuperados de un pendrive, tarjeta SD o disco** con programas de recuperación y que no se reproducen («archivo dañado», `moov atom not found`).
Todo se procesa **en tu equipo**: no se sube nada. El archivo original no se modifica.

### Qué hace
- **Índice (`moov`) conservado pero principio del archivo pisado** (lo típico al recuperar borrados): reconstruye la cabecera y reutiliza el índice. Conserva **vídeo y audio**, H.264 y H.265. No necesita FFmpeg.
- **Índice perdido pero con vídeo H.264 en bruto**: extrae el vídeo y lo empaqueta con FFmpeg (**sin audio**). Si faltan los parámetros SPS/PPS, pide un vídeo sano corto *del mismo aparato* para copiarlos.
- **Archivo sano**: te avisa.

### Límites
- Solo contenedores MP4/MOV/M4V. Los datos sobrescritos no se pueden inventar.
- El método sin índice solo admite H.264, pierde el audio y necesita indicar los FPS (por defecto 25).
- **No es una herramienta médica ni forense**: no uses imágenes recuperadas para diagnóstico o como prueba sin verificarlas contra el original.

### Uso
```bash
pip install -r requirements.txt
python run_mp4rescue.py                                   # aplicación gráfica
python -m mp4rescue.cli danado.mp4 -o reparado.mp4        # línea de comandos
```
En cada *release* hay ejecutables para Windows, macOS y Linux. Consejos: deja de escribir en el disco en cuanto borres algo, guarda lo recuperado en **otro** disco y trabaja siempre con una copia.

**No subas nunca vídeos reales a los *issues*:** pueden contener datos personales o clínicos.

Licencia MIT.
