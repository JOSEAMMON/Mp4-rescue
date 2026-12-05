"""Textos en español e inglés."""
import locale
import os

MSG = {
    "es": {
        "analyzing": "Analizando el archivo…",
        "intact": "Este archivo parece estar íntegro: tiene cabecera, datos e índice. Prueba a abrirlo con VLC.",
        "searching_moov": "Buscando el índice (moov) dentro del archivo…",
        "moov_found": "Índice encontrado en la posición {pos:,}.",
        "no_index": "No hay índice utilizable. Se intentará recuperar el vídeo en bruto.",
        "moov_truncated": "Aviso: el índice está cortado; se aprovechará lo que haya.",
        "no_video_track": "El índice no describe ninguna pista de vídeo utilizable.",
        "index_describes": "El índice describe {n:,} fotogramas. Comprobando que sus datos siguen en su sitio…",
        "checking": "Comprobando fotogramas…",
        "frames_ok": "Fotogramas intactos: {good:,} de {n:,} ({pct:.1f}%).",
        "data_mismatch": "Los datos no coinciden con el índice; se probará otro método.",
        "structure_mismatch": "La estructura del archivo no encaja con este método.",
        "no_space": "No hay espacio suficiente para reconstruir la cabecera.",
        "header_adjust": "No se pudo ajustar la cabecera.",
        "too_big": "El vídeo es demasiado grande para este método.",
        "rebuilding": "Reconstruyendo la cabecera y guardando el vídeo…",
        "saving": "Guardando…",
        "repaired": "Vídeo reparado: {good:,} de {n:,} fotogramas recuperados.",
        "repaired_bad": " Los primeros segundos ({bad} fotogramas dañados) pueden verse mal; el resto debería estar bien.",
        "no_ffmpeg": "No se pudo usar el índice y para el método alternativo hace falta FFmpeg, que no está instalado. Instálalo (en Windows: winget install Gyan.FFmpeg) y vuelve a intentarlo.",
        "searching_raw": "Buscando fotogramas de vídeo {codec} (puede tardar varios minutos)…",
        "searching": "Buscando vídeo…",
        "raw_stats": "Fotogramas: {frames:,}   SPS: {sps}   PPS: {pps}",
        "no_h264": "No se ha encontrado vídeo H.264 recuperable en este archivo.",
        "no_video_raw": "No se ha encontrado vídeo H.264/H.265 recuperable en este archivo.",
        "needs_ref": "Hay vídeo, pero faltan sus parámetros de configuración. Selecciona un vídeo sano grabado con el mismo aparato (vale uno corto).",
        "ref_unreadable": "No se pudo leer el vídeo de referencia.",
        "ref_no_video": "El vídeo de referencia no tiene una pista de vídeo utilizable.",
        "ref_no_stream": "No se han encontrado muestras de vídeo que coincidan con la referencia.",
        "ref_codec": "El códec de la referencia ({codec}) no está soportado.",
        "ref_error": "No se pudo reconstruir el índice con la referencia: {err}",
        "ref_scan": "Referencia válida: {n:,} muestras de vídeo localizadas. Reconstruyendo el índice…",
        "ref_building": "Creando un MP4 nuevo con el índice reconstruido…",
        "ref_repaired": "Índice reconstruido con la referencia: {n:,} fotogramas de vídeo recuperados.",
        "ref_repaired_av": "Índice reconstruido con la referencia: {n:,} fotogramas de vídeo y audio recuperados.",
        "raw_audio": "Audio AAC (ADTS) detectado ({n:,} tramas); se intentará conservarlo.",
        "packing": "Empaquetando en MP4…",
        "ffmpeg_fail": "FFmpeg no pudo crear el MP4.",
        "raw_done": "Vídeo recuperado en bruto ({frames:,} fotogramas, sin audio, a {fps:g} fps). Si va demasiado rápido o lento, repite con otro valor de FPS.",
        "raw_done_audio": "Vídeo y audio recuperados ({frames:,} fotogramas, a {fps:g} fps). Si va demasiado rápido o lento, repite con otro valor de FPS.",
        "too_small": "El archivo es demasiado pequeño para contener un vídeo.",
        "unexpected": "Error inesperado: {err}",
        # interfaz
        "g_title": "MP4 Rescue", "g_sub": "Recupera vídeos dañados o rescatados de un pendrive. Todo se procesa en tu equipo.",
        "g_step1": "1 · Vídeo dañado", "g_none": "Ningún archivo seleccionado", "g_select": "Seleccionar…",
        "g_repair": "Reparar vídeo", "g_working": "Reparando…", "g_fps": "FPS (solo si el vídeo no tiene índice):",
        "g_ready": "Listo.", "g_foot": "El original no se modifica. Guarda el resultado en el disco del PC, no en el pendrive.",
        "g_open": "Abrir carpeta", "g_pick_title": "Vídeo dañado", "g_save_title": "Guardar vídeo reparado",
        "g_same": "El archivo de salida no puede ser el mismo que el original.",
        "g_ok": "✔ Vídeo reparado", "g_state_ref": "Hace falta un vídeo de referencia",
        "g_state_intact": "El archivo parece íntegro", "g_state_err": "✖ No se pudo reparar",
        "g_done": "Listo", "g_notice": "Aviso", "g_error": "Error", "g_ref_title": "Vídeo de referencia",
        "g_ref_pick": "Vídeo sano del mismo aparato", "g_missing": "Falta customtkinter. Instálalo con:  pip install customtkinter",
    },
    "en": {
        "analyzing": "Analyzing the file…",
        "intact": "This file looks intact: it has header, data and index. Try opening it with VLC.",
        "searching_moov": "Looking for the index (moov) inside the file…",
        "moov_found": "Index found at position {pos:,}.",
        "no_index": "No usable index. Trying to recover the raw video stream.",
        "moov_truncated": "Warning: the index is cut off; whatever is there will be used.",
        "no_video_track": "The index does not describe any usable video track.",
        "index_describes": "The index describes {n:,} frames. Checking that their data is still in place…",
        "checking": "Checking frames…",
        "frames_ok": "Intact frames: {good:,} of {n:,} ({pct:.1f}%).",
        "data_mismatch": "The data does not match the index; another method will be tried.",
        "structure_mismatch": "The file structure does not fit this method.",
        "no_space": "Not enough room to rebuild the header.",
        "header_adjust": "The header could not be adjusted.",
        "too_big": "The video is too large for this method.",
        "rebuilding": "Rebuilding the header and saving the video…",
        "saving": "Saving…",
        "repaired": "Video repaired: {good:,} of {n:,} frames recovered.",
        "repaired_bad": " The first seconds ({bad} damaged frames) may look wrong; the rest should be fine.",
        "no_ffmpeg": "The index could not be used and the fallback method needs FFmpeg, which is not installed. Install it (on Windows: winget install Gyan.FFmpeg) and try again.",
        "searching_raw": "Searching for {codec} video frames (may take several minutes)…",
        "searching": "Searching for video…",
        "raw_stats": "Frames: {frames:,}   SPS: {sps}   PPS: {pps}",
        "no_h264": "No recoverable H.264 video was found in this file.",
        "no_video_raw": "No recoverable H.264/H.265 video was found in this file.",
        "needs_ref": "There is video, but its configuration parameters are missing. Pick a healthy video recorded with the same device (a short one is enough).",
        "ref_unreadable": "The reference video could not be read.",
        "ref_no_video": "The reference video has no usable video track.",
        "ref_no_stream": "No video samples matching the reference were found.",
        "ref_codec": "The reference codec ({codec}) is not supported.",
        "ref_error": "The index could not be rebuilt from the reference: {err}",
        "ref_scan": "Valid reference: {n:,} video samples found. Rebuilding the index…",
        "ref_building": "Creating a new MP4 with the rebuilt index…",
        "ref_repaired": "Index rebuilt from the reference: {n:,} video frames recovered.",
        "ref_repaired_av": "Index rebuilt from the reference: {n:,} video frames and audio recovered.",
        "raw_audio": "AAC (ADTS) audio detected ({n:,} frames); trying to keep it.",
        "packing": "Packing into MP4…",
        "ffmpeg_fail": "FFmpeg could not create the MP4.",
        "raw_done": "Raw video recovered ({frames:,} frames, no audio, at {fps:g} fps). If it plays too fast or slow, run again with another FPS value.",
        "raw_done_audio": "Video and audio recovered ({frames:,} frames, at {fps:g} fps). If it plays too fast or slow, run again with another FPS value.",
        "too_small": "The file is too small to contain a video.",
        "unexpected": "Unexpected error: {err}",
        "g_title": "MP4 Rescue", "g_sub": "Recover damaged videos or videos rescued from a USB drive. Everything is processed on your computer.",
        "g_step1": "1 · Damaged video", "g_none": "No file selected", "g_select": "Select…",
        "g_repair": "Repair video", "g_working": "Repairing…", "g_fps": "FPS (only if the video has no index):",
        "g_ready": "Ready.", "g_foot": "The original is never modified. Save the result on your PC's disk, not on the USB drive.",
        "g_open": "Open folder", "g_pick_title": "Damaged video", "g_save_title": "Save repaired video",
        "g_same": "The output file cannot be the same as the original.",
        "g_ok": "✔ Video repaired", "g_state_ref": "A reference video is needed",
        "g_state_intact": "The file looks intact", "g_state_err": "✖ Could not repair",
        "g_done": "Done", "g_notice": "Notice", "g_error": "Error", "g_ref_title": "Reference video",
        "g_ref_pick": "Healthy video from the same device", "g_missing": "customtkinter is missing. Install it with:  pip install customtkinter",
    },
}


def detect_lang():
    for var in ("MP4RESCUE_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var)
        if v:
            return "es" if v.lower().startswith("es") else "en"
    try:
        import ctypes
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "es" if (lid & 0xFF) == 0x0A else "en"
    except Exception:
        pass
    try:
        l = locale.getlocale()[0] or ""
        return "es" if l.lower().startswith(("es", "spanish")) else "en"
    except Exception:
        return "en"


def tr(lang, key, **kw):
    text = MSG.get(lang, MSG["en"]).get(key) or MSG["en"][key]
    return text.format(**kw) if kw else text
