"""Núcleo de MP4 Rescue. Solo usa la biblioteca estándar; FFmpeg es opcional (método alternativo)."""
import mmap
import os
import shutil
import subprocess
import tempfile

from .i18n import detect_lang, tr

VALID_H264 = {1, 5, 6, 7, 8, 9}
MAX_NAL = 8 * 1024 * 1024
START = b"\x00\x00\x00\x01"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ----------------------------------------------------------------------------- utilidades MP4
def boxes(m, start, end):
    """Recorre las 'cajas' (atoms) de un MP4 entre start y end."""
    pos = start
    while pos + 8 <= end:
        size = int.from_bytes(m[pos:pos + 4], "big")
        typ = bytes(m[pos + 4:pos + 8])
        hdr = 8
        if size == 1:
            if pos + 16 > end:
                return
            size = int.from_bytes(m[pos + 8:pos + 16], "big")
            hdr = 16
        elif size == 0:
            size = end - pos
        if size < hdr:
            return
        yield typ, pos + hdr, min(pos + size, end)
        pos += size


def child(m, start, end, name):
    for t, s, e in boxes(m, start, end):
        if t == name:
            return s, e
    return None


def int_list(m, p, end, count, width):
    n = max(0, min(count, (end - p) // width))
    return [int.from_bytes(m[p + i * width:p + (i + 1) * width], "big") for i in range(n)]


def read_trak(m, s, e):
    mdia = child(m, s, e, b"mdia")
    if not mdia:
        return None
    hdlr = child(m, *mdia, b"hdlr")
    handler = bytes(m[hdlr[0] + 8:hdlr[0] + 12]) if hdlr else b"????"
    minf = child(m, *mdia, b"minf")
    stbl = child(m, *minf, b"stbl") if minf else None
    if not stbl:
        return None
    r = {"handler": handler, "codec": b"????", "sizes": [], "offs": [], "stsc": [], "stts": [],
         "timescale": None, "stsd_box": b""}
    mdhd = child(m, *mdia, b"mdhd")
    if mdhd and mdhd[0] < mdhd[1]:
        ver = m[mdhd[0]]
        off = mdhd[0] + (20 if ver == 1 else 12)
        if off + 4 <= mdhd[1]:
            r["timescale"] = int.from_bytes(m[off:off + 4], "big")
    x = child(m, *stbl, b"stsd")
    if x:
        r["codec"] = bytes(m[x[0] + 12:x[0] + 16])
        r["stsd_box"] = bytes(m[x[0] - 8:x[1]])
    x = child(m, *stbl, b"stsz")
    if x:
        const = int.from_bytes(m[x[0] + 4:x[0] + 8], "big")
        cnt = int.from_bytes(m[x[0] + 8:x[0] + 12], "big")
        r["sizes"] = [const] * cnt if const else int_list(m, x[0] + 12, x[1], cnt, 4)
    x = child(m, *stbl, b"stco")
    width = 4
    if not x:
        x = child(m, *stbl, b"co64")
        width = 8
    if x:
        r["offs"] = int_list(m, x[0] + 8, x[1], int.from_bytes(m[x[0] + 4:x[0] + 8], "big"), width)
    x = child(m, *stbl, b"stsc")
    if x:
        n = int.from_bytes(m[x[0] + 4:x[0] + 8], "big")
        p = x[0] + 8
        for i in range(min(n, (x[1] - p) // 12)):
            r["stsc"].append((int.from_bytes(m[p + i * 12:p + i * 12 + 4], "big"),
                              int.from_bytes(m[p + i * 12 + 4:p + i * 12 + 8], "big")))
    x = child(m, *stbl, b"stts")
    if x:
        n = int.from_bytes(m[x[0] + 4:x[0] + 8], "big")
        p = x[0] + 8
        for i in range(min(n, (x[1] - p) // 8)):
            r["stts"].append((int.from_bytes(m[p + i * 8:p + i * 8 + 4], "big"),
                              int.from_bytes(m[p + i * 8 + 4:p + i * 8 + 8], "big")))
    return r


def samples(t):
    """Lista (posición, tamaño) de cada muestra de una pista."""
    res, s, k = [], 0, 0
    for ci, off in enumerate(t["offs"], start=1):
        while k + 1 < len(t["stsc"]) and t["stsc"][k + 1][0] <= ci:
            k += 1
        spc = t["stsc"][k][1] if t["stsc"] else 1
        for _ in range(spc):
            if s >= len(t["sizes"]):
                break
            res.append((off, t["sizes"][s]))
            off += t["sizes"][s]
            s += 1
    return res


def sample_ok(m, size, off, sz, codec):
    """¿Parece haber datos reales de ese códec en esa posición?"""
    if off < 0 or sz < 5 or off + sz > size:
        return False
    if codec in (b"avc1", b"avc3"):
        L = int.from_bytes(m[off:off + 4], "big")
        h = m[off + 4]
        return 1 <= L <= sz - 4 and not (h & 0x80) and 1 <= (h & 0x1F) <= 12
    if codec in (b"hvc1", b"hev1"):
        L = int.from_bytes(m[off:off + 4], "big")
        h = m[off + 4]
        return 1 <= L <= sz - 4 and not (h & 0x80) and ((h >> 1) & 0x3F) <= 40
    return True   # códec desconocido: solo se comprueba que la muestra cabe en el archivo


def h264_plausible(mm, pos, size):
    if pos + 5 > size:
        return 0
    ln = int.from_bytes(mm[pos:pos + 4], "big")
    if ln < 2 or ln > MAX_NAL or pos + 4 + ln > size:
        return 0
    h = mm[pos + 4]
    if h & 0x80 or (h & 0x1F) not in VALID_H264:
        return 0
    return ln


def h264_chain(mm, pos, size, n=3):
    for _ in range(n):
        ln = h264_plausible(mm, pos, size)
        if not ln:
            return False
        pos += 4 + ln
        if pos >= size - 5:
            return True
    return True


# ----------------------------------------------------------------------------- muestras NAL genéricas
def nal_h264(mm, pos, size):
    """Devuelve (longitud, tipo) del NAL H.264 con prefijo de longitud en pos, o None."""
    ln = h264_plausible(mm, pos, size)
    return (ln, mm[pos + 4] & 0x1F) if ln else None


def nal_hevc(mm, pos, size):
    """Devuelve (longitud, tipo) del NAL HEVC con prefijo de longitud en pos, o None."""
    if pos + 6 > size:
        return None
    ln = int.from_bytes(mm[pos:pos + 4], "big")
    if ln < 2 or ln > MAX_NAL or pos + 4 + ln > size:
        return None
    b0, b1 = mm[pos + 4], mm[pos + 5]
    if b0 & 0x80:                       # forbidden_zero_bit
        return None
    ntype = (b0 >> 1) & 0x3F
    if ntype > 40:                      # 41-47 reservados, 48-63 sin uso
        return None
    if (b0 & 0x01) or (b1 >> 3):        # nuh_layer_id distinto de 0 (una sola capa)
        return None
    if (b1 & 0x07) == 0:                # temporal_id_plus1 no puede ser 0
        return None
    return ln, ntype


def nal_chain(mm, pos, size, fn, n=3):
    for _ in range(n):
        r = fn(mm, pos, size)
        if not r:
            return False
        pos += 4 + r[0]
        if pos >= size - 5:
            return True
    return True


def find_nal_chain(mm, start, end, fn, n=3):
    pos = start
    while pos < end - 5:
        if nal_chain(mm, pos, end, fn, n):
            return pos
        pos += 1
    return None


def scan_samples(mm, start, end, fn, is_vcl, is_sync):
    """Agrupa NALs en muestras (una muestra ≈ un fotograma). Devuelve [(offset, tamaño, key)]."""
    res = []
    au = None                            # [inicio, tamaño, tiene_vcl, key]
    pos = start
    while pos < end - 5:
        r = fn(mm, pos, end)
        if not r:
            pos += 1
            continue
        ln, ntype = r
        if au is not None and au[2]:
            res.append((au[0], au[1], au[3]))
            au = None
        if au is None:
            au = [pos, 0, False, False]
        au[1] += 4 + ln
        if is_vcl(ntype):
            au[2] = True
            if is_sync(ntype):
                au[3] = True
        pos += 4 + ln
    if au is not None and au[2]:
        res.append((au[0], au[1], au[3]))
    return res


def _chain_at(mm, start, stop, fn):
    if nal_chain(mm, start, stop, fn, 3):
        return start
    return find_nal_chain(mm, start, stop, fn, 3)


def _param_score(mm, pos, stop, fn, types, n=64):
    score, i = 0, pos
    for _ in range(n):
        r = fn(mm, i, stop)
        if not r:
            break
        ln, t = r
        if t in types:
            score += 1
        i += 4 + ln
    return score


def detect_stream(mm, start, end, window=4 * 1024 * 1024):
    """Detecta si la zona parece H.264 o HEVC. Devuelve 'h264', 'hevc' o None."""
    stop = min(end, start + window)
    p = _chain_at(mm, start, stop, nal_h264)
    q = _chain_at(mm, start, stop, nal_hevc)
    if p is None and q is None:
        return None
    if p is None:
        return "hevc"
    if q is None:
        return "h264"
    if p != q:                                  # el flujo real empieza antes
        return "h264" if p < q else "hevc"
    hs = _param_score(mm, p, stop, nal_h264, (7, 8))
    es = _param_score(mm, q, stop, nal_hevc, (32, 33, 34))
    return "hevc" if es > hs else "h264"


# ----------------------------------------------------------------------------- ADTS (audio AAC)
def adts_frame_len(m, pos, end):
    if pos + 7 > end or m[pos] != 0xFF or (m[pos + 1] & 0xF6) != 0xF0:
        return 0
    ln = ((m[pos + 3] & 0x03) << 11) | (m[pos + 4] << 3) | (m[pos + 5] >> 5)
    return ln if 7 <= ln and pos + ln <= end else 0


def adts_chain(m, pos, end, n=3):
    for _ in range(n):
        ln = adts_frame_len(m, pos, end)
        if not ln:
            return False
        pos += ln
    return True


def extract_adts(m, start, end, path):
    """Extrae un flujo AAC ADTS si existe. Devuelve (n_fotogramas, bytes)."""
    frames = total = 0
    expected = -1
    pos = m.find(b"\xff", start)
    with open(path, "wb") as out:
        while pos != -1 and pos + 7 <= end:
            ln = adts_frame_len(m, pos, end)
            # tras el primer fotograma solo se acepta el que sigue sin hueco
            # o una cadena clara, para no confundir bytes de vídeo con audio
            if ln and (frames == 0 or pos == expected or adts_chain(m, pos, end)):
                out.write(m[pos:pos + ln])
                frames += 1
                total += ln
                expected = pos + ln
                pos += ln
                continue
            pos = m.find(b"\xff", pos + 1)
    return frames, total


# ----------------------------------------------------------------------------- cajas para reconstruir el índice
def make_box(typ, payload):
    return (len(payload) + 8).to_bytes(4, "big") + typ + payload


def make_fullbox(typ, payload, version=0, flags=0):
    return make_box(typ, bytes([version]) + flags.to_bytes(3, "big") + payload)


def patch_fields(payload, fields):
    b = bytearray(payload)
    for off, val, width in fields:
        b[off:off + width] = int(val).to_bytes(width, "big")
    return bytes(b)


def build_stbl(stsd, sizes, timescale, fps, sync=None, audio=False, offset=0):
    """Construye un stbl con una única 'chunk' contigua (los datos se copian seguidos)."""
    n = len(sizes)
    if n == 0:
        return b""
    delta = 1024 if audio else max(1, int(round((timescale or 25000) / max(fps, 0.001))))
    stts = make_fullbox(b"stts", (1).to_bytes(4, "big") + n.to_bytes(4, "big") + delta.to_bytes(4, "big"))
    stsc = make_fullbox(b"stsc", (1).to_bytes(4, "big") + (1).to_bytes(4, "big") +
                        n.to_bytes(4, "big") + (1).to_bytes(4, "big"))
    stsz = make_fullbox(b"stsz", (0).to_bytes(4, "big") + n.to_bytes(4, "big") +
                        b"".join(s.to_bytes(4, "big") for s in sizes))
    co64 = make_fullbox(b"co64", (1).to_bytes(4, "big") + offset.to_bytes(8, "big"))
    out = stsd + stts + stsc + stsz + co64
    if not audio and sync:
        idx = [i for i, s in enumerate(sync, 1) if s]
        if 0 < len(idx) < n:
            out += make_fullbox(b"stss", len(idx).to_bytes(4, "big") +
                                b"".join(i.to_bytes(4, "big") for i in idx))
    return out


def rebuild_minf(m, s, e, new_stbl):
    out = b""
    for t, cs, ce in boxes(m, s, e):
        out += new_stbl if t == b"stbl" else make_box(t, bytes(m[cs:ce]))
    return out


def rebuild_mdia(m, s, e, new_stbl, timescale, duration):
    out = b""
    for t, cs, ce in boxes(m, s, e):
        payload = bytes(m[cs:ce])
        if t == b"mdhd":
            ver = payload[0] if payload else 0
            fields = []
            if timescale is not None:
                fields.append((20 if ver == 1 else 12, timescale, 4))
            if duration is not None:
                fields.append((24 if ver == 1 else 16, duration, 8 if ver == 1 else 4))
            payload = patch_fields(payload, fields)
        elif t == b"minf":
            payload = rebuild_minf(m, cs, ce, new_stbl)
        out += make_box(t, payload)
    return out


def rebuild_trak(m, s, e, new_stbl, timescale, duration_track, duration_movie, track_id):
    out = b""
    for t, cs, ce in boxes(m, s, e):
        if t == b"edts":
            continue
        payload = bytes(m[cs:ce])
        if t == b"tkhd":
            ver = payload[0] if payload else 0
            payload = patch_fields(payload, [
                (20 if ver == 1 else 12, track_id, 4),
                (28 if ver == 1 else 20, duration_movie, 8 if ver == 1 else 4),
            ])
        elif t == b"mdia":
            payload = rebuild_mdia(m, cs, ce, new_stbl, timescale, duration_track)
        out += make_box(t, payload)
    return make_box(b"trak", out)


def rebuild_moov(m, s, e, traks, movie_duration, movie_timescale, next_track_id=None):
    mvhd, others = None, []
    for t, cs, ce in boxes(m, s, e):
        if t == b"trak":
            continue
        payload = bytes(m[cs:ce])
        if t == b"mvhd":
            ver = payload[0] if payload else 0
            fields = [
                (20 if ver == 1 else 12, movie_timescale, 4),
                (24 if ver == 1 else 16, movie_duration, 8 if ver == 1 else 4),
            ]
            if next_track_id:
                fields.append((108 if ver == 1 else 96, next_track_id, 4))
            payload = patch_fields(payload, fields)
            mvhd = make_box(t, payload)
        else:
            others.append(make_box(t, payload))
    return make_box(b"moov", (mvhd or b"") + b"".join(traks) + b"".join(others))


def find_child(m, start, end, name):
    i = m.find(name, start, end)
    while i != -1:
        if i >= 4:
            sz = int.from_bytes(m[i - 4:i], "big")
            if 8 <= sz and i - 4 + sz <= end:
                return i - 4, i + 4, i - 4 + sz
        i = m.find(name, i + 1, end)
    return None


def parse_avcc(data):
    if len(data) < 7:
        return b""
    p, out = 5, b""
    nsps = data[p] & 0x1F
    p += 1
    for _ in range(nsps):
        if p + 2 > len(data):
            break
        ln = int.from_bytes(data[p:p + 2], "big")
        out += START + data[p + 2:p + 2 + ln]
        p += 2 + ln
    if p >= len(data):
        return out
    npps = data[p]
    p += 1
    for _ in range(npps):
        if p + 2 > len(data):
            break
        ln = int.from_bytes(data[p:p + 2], "big")
        out += START + data[p + 2:p + 2 + ln]
        p += 2 + ln
    return out


def parse_hvcc(data):
    if len(data) < 23:
        return b""
    p, out = 22, b""
    n = data[p]
    p += 1
    for _ in range(n):
        if p + 3 > len(data):
            break
        ntype = data[p] & 0x3F
        count = int.from_bytes(data[p + 1:p + 3], "big")
        p += 3
        for _ in range(count):
            if p + 2 > len(data):
                break
            ln = int.from_bytes(data[p:p + 2], "big")
            if ntype in (32, 33, 34):
                out += START + data[p + 2:p + 2 + ln]
            p += 2 + ln
    return out


def param_sets(m, start, end, codec):
    name = b"avcC" if codec in (b"avc1", b"avc3") else b"hvcC"
    box = find_child(m, start, end, name)
    if not box:
        return b""
    _, payload, box_end = box
    data = bytes(m[payload:box_end])
    return parse_avcc(data) if name == b"avcC" else parse_hvcc(data)


# ----------------------------------------------------------------------------- motor
class Motor:
    """log(texto) y prog(fracción_0_a_1, texto) son funciones de retorno para informar del avance."""

    def __init__(self, log=print, prog=lambda f, t: None, lang=None):
        self.log, self.prog = log, prog
        self.lang = lang or detect_lang()

    def t(self, key, **kw):
        return tr(self.lang, key, **kw)

    def reparar(self, entrada, salida, fps=25.0, ref=None):
        """Devuelve (estado, mensaje). Estados: ok | sano | necesita_ref | error."""
        try:
            return self._reparar(entrada, salida, fps, ref)
        except Exception as e:  # noqa: BLE001
            return "error", self.t("unexpected", err=e)

    def _reparar(self, entrada, salida, fps, ref):
        size = os.path.getsize(entrada)
        if size < 4096:
            return "error", self.t("too_small")
        with open(entrada, "rb") as f:
            m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                self.prog(0.02, self.t("analyzing"))
                if bytes(m[4:8]) == b"ftyp":
                    tipos = {t for t, _, _ in boxes(m, 0, size)}
                    if b"moov" in tipos and b"mdat" in tipos:
                        hi = self._find_moov(m)
                        if hi is not None:
                            hmsz = int.from_bytes(m[hi:hi + 4], "big")
                            if 8 <= hmsz and hi + hmsz <= size:
                                return "sano", self.t("intact")
                self.log(self.t("searching_moov"))
                last = None
                ini = self._find_moov(m)
                if ini is not None:
                    self.log(self.t("moov_found", pos=ini))
                    r = self._index_method(m, ini, size, salida)
                    if r and r[0] == "ok":
                        return r
                    last = r
                else:
                    self.log(self.t("no_index"))
                if ref:
                    r = self._rebuild_from_reference(m, size, salida, fps, ref, ini)
                    if r:
                        return r
                r = self._raw_method(m, size, salida, fps, ref)
                if r and r[0] == "error" and last:
                    return last
                return r
            finally:
                m.close()

    # --- método 1: el índice (moov) se conserva y se reconstruye el principio del archivo
    @staticmethod
    def _find_moov(m):
        ini, p = None, 0
        while True:
            i = m.find(b"moov", p)
            if i == -1:
                break
            if i >= 4 and bytes(m[i + 8:i + 12]) == b"mvhd":
                ini = i - 4
            p = i + 1
        return ini

    def _index_method(self, m, ini, size, salida):
        msz = int.from_bytes(m[ini:ini + 4], "big")
        complete = 8 <= msz and ini + msz <= size
        fin = ini + msz if complete else size
        if not complete:
            self.log(self.t("moov_truncated"))
        traks = []
        for t, s, e in boxes(m, ini + 8, fin):
            if t == b"trak":
                r = read_trak(m, s, e)
                if r:
                    traks.append(r)
        vid = next((r for r in traks if r["handler"] == b"vide" and r["offs"] and r["sizes"]), None)
        if not vid:
            self.log(self.t("no_video_track"))
            return None
        sm = samples(vid)
        n = len(sm)
        self.log(self.t("index_describes", n=n))
        bad = 0
        for idx, (off, sz) in enumerate(sm):
            if not sample_ok(m, size, off, sz, vid["codec"]):
                bad += 1
            if idx % 2000 == 0:
                self.prog(0.05 + 0.25 * idx / max(n, 1), self.t("checking"))
        good = n - bad
        self.log(self.t("frames_ok", good=good, n=n, pct=100 * good / max(n, 1)))
        if good < 0.5 * n:
            self.log(self.t("data_mismatch"))
            return None
        minoff = min(min(r["offs"]) for r in traks if r["offs"])
        if ini <= minoff:
            self.log(self.t("structure_mismatch"))
            return None
        pos_mdat = minoff - 8
        if pos_mdat < 16:
            return "error", self.t("no_space")
        ftyp = free = None
        for blob in (b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41",
                     b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomavc1",
                     b"\x00\x00\x00\x10ftypisom\x00\x00\x00\x00"):
            rest = pos_mdat - len(blob)
            if rest >= 0 and (rest == 0 or rest >= 8):
                ftyp = blob
                free = b"" if rest == 0 else rest.to_bytes(4, "big") + b"free" + bytes(rest - 8)
                break
        if ftyp is None:
            return "error", self.t("header_adjust")
        mdat_size = ini - pos_mdat
        if mdat_size >= 2 ** 32:
            return "error", self.t("too_big")
        header = ftyp + free + mdat_size.to_bytes(4, "big") + b"mdat"
        self.log(self.t("rebuilding"))
        total = fin - minoff
        with open(salida, "wb") as out:
            out.write(header)
            p = minoff
            while p < fin:
                q = min(p + 32 * 1024 * 1024, fin)
                out.write(m[p:q])
                p = q
                self.prog(0.35 + 0.63 * (p - minoff) / max(total, 1), self.t("saving"))
        msg = self.t("repaired", good=good, n=n)
        if bad:
            msg += self.t("repaired_bad", bad=bad)
        return "ok", msg

    # --- método 2: índice perdido o cortado + un vídeo sano de referencia
    def _rebuild_from_reference(self, m, size, salida, fps, ref, ini):
        try:
            return self._rebuild_from_reference_inner(m, size, salida, fps, ref, ini)
        except Exception as e:  # noqa: BLE001
            self.log(self.t("ref_error", err=e))
            return None

    @staticmethod
    def _mdat_payload(m, size):
        for t, s, e in boxes(m, 0, size):
            if t == b"mdat":
                return s, e
        idx = m.find(b"mdat")
        while idx != -1:
            if idx >= 4:
                sz = int.from_bytes(m[idx - 4:idx], "big")
                if 8 <= sz and idx - 4 + sz <= size:
                    return idx + 4, idx - 4 + sz
            idx = m.find(b"mdat", idx + 1)
        return None, None

    @staticmethod
    def _mvhd_timescale(m, ini, fin):
        for t, s, e in boxes(m, ini + 8, fin):
            if t == b"mvhd":
                v = m[s] if s < e else 0
                off = s + (20 if v == 1 else 12)
                if off + 4 <= e:
                    return int.from_bytes(m[off:off + 4], "big")
        return None

    @staticmethod
    def _ref_ftyp(m, size):
        for t, s, e in boxes(m, 0, size):
            if t == b"ftyp":
                return make_box(t, bytes(m[s:e]))
        return b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isom"

    @staticmethod
    def _damaged_audio(m, ini, size, ref_audio, mdat_start, mdat_end):
        if ini is None or not ref_audio or not ref_audio.get("timescale") or not ref_audio.get("stsd_box"):
            return []
        if ref_audio.get("codec") != b"mp4a":      # solo AAC (stts de 1024 muestras)
            return []
        msz = int.from_bytes(m[ini:ini + 4], "big")
        fin = ini + msz if 8 <= msz and ini + msz <= size else size
        for t, s, e in boxes(m, ini + 8, fin):
            if t != b"trak":
                continue
            r = read_trak(m, s, e)
            if not r or r["handler"] != b"soun" or not r["sizes"] or not r["offs"]:
                continue
            if r.get("timescale") != ref_audio["timescale"] or r.get("codec") != b"mp4a":
                continue
            a = samples(r)
            if len(a) >= 2 and all(mdat_start <= o and sz > 0 and o + sz <= mdat_end
                                   for o, sz in a):
                return a
        return []

    def _rebuild_from_reference_inner(self, m, size, salida, fps, ref, ini):
        if not os.path.isfile(ref):
            return None
        ref_size = os.path.getsize(ref)
        with open(ref, "rb") as f:
            rm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                rini = self._find_moov(rm)
                if rini is None:
                    self.log(self.t("ref_unreadable"))
                    return None
                rmsz = int.from_bytes(rm[rini:rini + 4], "big")
                rfin = rini + rmsz if 8 <= rmsz and rini + rmsz <= ref_size else ref_size
                rtraks = []
                for t, s, e in boxes(rm, rini + 8, rfin):
                    if t == b"trak":
                        r = read_trak(rm, s, e)
                        if r:
                            r["_range"] = (s, e)
                            rtraks.append(r)
                rv = next((r for r in rtraks if r["handler"] == b"vide" and r.get("stsd_box")), None)
                if not rv:
                    self.log(self.t("ref_no_video"))
                    return None
                if rv["codec"] in (b"avc1", b"avc3"):
                    kind = "h264"
                elif rv["codec"] in (b"hvc1", b"hev1"):
                    kind = "hevc"
                else:
                    self.log(self.t("ref_codec", codec=rv["codec"].decode("ascii", "replace")))
                    return None
                start, end = self._mdat_payload(m, size)
                if start is None:
                    start, end = 0, size
                fn = nal_h264 if kind == "h264" else nal_hevc
                if kind == "h264":
                    is_vcl = lambda t: t in (1, 5)
                    is_sync = lambda t: t == 5
                else:
                    is_vcl = lambda t: t <= 31
                    is_sync = lambda t: 16 <= t <= 21
                pos = start if nal_chain(m, start, end, fn, 3) else find_nal_chain(m, start, end, fn)
                if pos is None:
                    self.log(self.t("ref_no_stream"))
                    return None
                vids = scan_samples(m, pos, end, fn, is_vcl, is_sync)
                if len(vids) < 2:
                    self.log(self.t("ref_no_stream"))
                    return None
                self.log(self.t("ref_scan", n=len(vids)))
                ra = next((r for r in rtraks if r["handler"] == b"soun"), None)
                auds = self._damaged_audio(m, ini, size, ra, start, end)
                mvhd_ts = self._mvhd_timescale(rm, rini, rfin) or 1000
                vt = rv.get("timescale") or 1000
                vdelta = max(1, int(round(vt / max(fps, 0.001))))
                if rv.get("stts"):
                    ticks = sum(c * d for c, d in rv["stts"])
                    count = sum(c for c, _ in rv["stts"])
                    if count and ticks:
                        vdelta = max(1, int(round(ticks / count)))
                vfps = vt / vdelta
                vdur = len(vids) * vdelta
                vdur_movie = max(1, int(round(vdur * mvhd_ts / vt)))
                ftyp = self._ref_ftyp(rm, ref_size)

                def video_stbl(off):
                    return build_stbl(rv["stsd_box"], [s for _, s, _ in vids], vt, vfps,
                                      [k for _, _, k in vids], offset=off)

                def audio_stbl(off):
                    if not auds or not ra or not ra.get("stsd_box"):
                        return None
                    at = ra.get("timescale") or 44100
                    return (build_stbl(ra["stsd_box"], [s for _, s in auds], at, fps,
                                       audio=True, offset=off), at, len(auds) * 1024)

                def make_traks(voff, aoff):
                    traks = [rebuild_trak(rm, *rv["_range"], video_stbl(voff), vt, vdur, vdur_movie, 1)]
                    a = audio_stbl(aoff)
                    if a:
                        stbl, at, adur = a
                        adur_movie = max(1, int(round(adur * mvhd_ts / at)))
                        traks.append(rebuild_trak(rm, *ra["_range"], stbl, at, adur, adur_movie, 2))
                    return traks

                a = audio_stbl(0)
                has_audio = a is not None
                movie_duration = vdur_movie
                if a:
                    movie_duration = max(movie_duration, max(1, int(round(a[2] * mvhd_ts / a[1]))))
                ntracks = 3 if has_audio else 2
                proto = rebuild_moov(rm, rini + 8, rfin, make_traks(0, 0), movie_duration,
                                     mvhd_ts, ntracks)
                vstart = len(ftyp) + len(proto) + 8
                vtotal = sum(s for _, s, _ in vids)
                moov = rebuild_moov(rm, rini + 8, rfin, make_traks(vstart, vstart + vtotal),
                                    movie_duration, mvhd_ts, ntracks)
                atotal = sum(s for _, s in auds) if has_audio else 0
                total = vtotal + atotal
                if total + 8 >= 2 ** 32:
                    return "error", self.t("too_big")
                self.prog(0.1, self.t("ref_building"))
                done = 0
                with open(salida, "wb") as out:
                    out.write(ftyp)
                    out.write(moov)
                    out.write((total + 8).to_bytes(4, "big") + b"mdat")
                    for off, s, _ in vids:
                        out.write(m[off:off + s])
                        done += s
                        self.prog(0.15 + 0.8 * done / max(total, 1), self.t("saving"))
                    for off, s in (auds if has_audio else []):
                        out.write(m[off:off + s])
                        done += s
                        self.prog(0.15 + 0.8 * done / max(total, 1), self.t("saving"))
                key = "ref_repaired_av" if has_audio else "ref_repaired"
                return "ok", self.t(key, n=len(vids))
            finally:
                rm.close()

    @staticmethod
    def _ref_params(ref, kind):
        try:
            rsize = os.path.getsize(ref)
            with open(ref, "rb") as f:
                rm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
                try:
                    ini = Motor._find_moov(rm)
                    if ini is None:
                        return b""
                    msz = int.from_bytes(rm[ini:ini + 4], "big")
                    fin = ini + msz if 8 <= msz and ini + msz <= rsize else rsize
                    for t, s, e in boxes(rm, ini + 8, fin):
                        if t == b"trak":
                            r = read_trak(rm, s, e)
                            if not r or r["handler"] != b"vide":
                                continue
                            c = r["codec"]
                            if (kind == "h264" and c in (b"avc1", b"avc3")) or \
                               (kind == "hevc" and c in (b"hvc1", b"hev1")):
                                return param_sets(rm, s, e, c)
                    return b""
                finally:
                    rm.close()
        except Exception:  # noqa: BLE001
            return b""

    # --- método 3: sin índice ni referencia; flujo en bruto (H.264/H.265) + FFmpeg
    def _raw_method(self, m, size, salida, fps, ref):
        ff = shutil.which("ffmpeg")
        if not ff:
            return "error", self.t("no_ffmpeg")
        start, end = self._mdat_payload(m, size)
        if start is None:
            start, end = 0, size
        kind = detect_stream(m, start, end)
        if kind is None:
            pos = start
            while kind is None and pos < end - 5:
                pos += 4096
                kind = detect_stream(m, pos, end)
            if kind is not None:
                start = pos
        if kind is None:
            return "error", self.t("no_video_raw")
        fn = nal_h264 if kind == "h264" else nal_hevc
        if kind == "h264":
            is_vcl = lambda t: t in (1, 5)
            fmt, ext, sps_t, pps_t = "h264", "h264", 7, 8
        else:
            is_vcl = lambda t: t <= 31
            fmt, ext, sps_t, pps_t = "hevc", "h265", 33, 34
        pos = start if nal_chain(m, start, end, fn, 3) else find_nal_chain(m, start, end, fn)
        if pos is None:
            return "error", self.t("no_video_raw")
        tmp = tempfile.mkdtemp(prefix="mp4rescue_")
        try:
            raw = os.path.join(tmp, "raw." + ext)
            st = {"frames": 0, "sps": 0, "pps": 0}
            self.log(self.t("searching_raw", codec="H.264" if kind == "h264" else "H.265"))
            with open(raw, "wb") as out:
                i = pos
                while i < end - 5:
                    r = fn(m, i, end)
                    if not r:
                        i += 1
                        continue
                    ln, t = r
                    out.write(START)
                    out.write(m[i + 4:i + 4 + ln])
                    if t == sps_t:
                        st["sps"] += 1
                    elif t == pps_t:
                        st["pps"] += 1
                    elif is_vcl(t):
                        st["frames"] += 1
                    i += 4 + ln
                    if i % (8 * 1024 * 1024) < ln:
                        self.prog(0.05 + 0.6 * i / max(end, 1), self.t("searching"))
            self.log(self.t("raw_stats", **st))
            if st["frames"] < 2:
                return "error", self.t("no_video_raw")
            if st["sps"] == 0 or st["pps"] == 0:
                if not ref:
                    return "necesita_ref", self.t("needs_ref")
                params = self._ref_params(ref, kind)
                if not params:
                    return "error", self.t("ref_unreadable")
                comb = os.path.join(tmp, "comb." + ext)
                with open(comb, "wb") as c:
                    c.write(params)
                    with open(raw, "rb") as b:
                        shutil.copyfileobj(b, c)
                raw = comb
            audio = None
            apath = os.path.join(tmp, "audio.aac")
            aframes, abytes = extract_adts(m, start, end, apath)
            if aframes >= 5 and abytes >= 1000:
                audio = apath
                self.log(self.t("raw_audio", n=aframes))
            self.prog(0.85, self.t("packing"))
            cmd = [ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-f", fmt, "-i", raw]
            if audio:
                cmd += ["-f", "aac", "-i", audio, "-c", "copy", "-bsf:a", "aac_adtstoasc"]
            else:
                cmd += ["-c", "copy"]
            cmd.append(salida)
            r = subprocess.run(cmd, creationflags=NOWIN)
            if r.returncode != 0 or not os.path.isfile(salida) or os.path.getsize(salida) < 1024:
                if audio:
                    audio = None
                    r = subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(fps),
                                        "-f", fmt, "-i", raw, "-c", "copy", salida], creationflags=NOWIN)
                if r.returncode != 0 or not os.path.isfile(salida) or os.path.getsize(salida) < 1024:
                    return "error", self.t("ffmpeg_fail")
            key = "raw_done_audio" if audio else "raw_done"
            return "ok", self.t(key, frames=st["frames"], fps=fps)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def analizar(self, entrada):
        """Inspecciona el archivo y devuelve un diagnóstico (dict) sin modificar nada."""
        info = {"path": entrada, "size": 0, "ok_structure": False, "moov": False,
                "mdat": False, "ftyp": False, "moov_offset": None, "moov_complete": False,
                "tracks": [], "raw_codec": None, "adts_audio": False, "recommendation": ""}
        try:
            return self._analizar(entrada, info)
        except Exception as e:  # noqa: BLE001
            info["error"] = str(e)
            info["recommendation"] = "error"
            return info

    def _analizar(self, entrada, info):
        size = os.path.getsize(entrada)
        info["size"] = size
        if size < 4096:
            info["recommendation"] = "too_small"
            return info
        with open(entrada, "rb") as f:
            m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                if bytes(m[4:8]) == b"ftyp":
                    info["ftyp"] = True
                tipos = {t for t, _, _ in boxes(m, 0, size)}
                info["moov"] = b"moov" in tipos
                info["mdat"] = b"mdat" in tipos
                info["ok_structure"] = info["ftyp"] and info["moov"] and info["mdat"]
                ini = self._find_moov(m)
                info["moov_offset"] = ini
                if ini is not None:
                    msz = int.from_bytes(m[ini:ini + 4], "big")
                    info["moov_complete"] = 8 <= msz and ini + msz <= size
                    fin = ini + msz if info["moov_complete"] else size
                    for t, s, e in boxes(m, ini + 8, fin):
                        if t == b"trak":
                            r = read_trak(m, s, e)
                            if r:
                                sm = samples(r)
                                info["tracks"].append({
                                    "handler": r["handler"].decode("ascii", errors="replace"),
                                    "codec": r["codec"].decode("ascii", errors="replace"),
                                    "samples": len(sm),
                                })
                if info["ok_structure"] and info["moov_complete"]:
                    info["recommendation"] = "intact"
                elif ini is not None and info["moov_complete"]:
                    info["recommendation"] = "repair_header"
                elif ini is not None:
                    info["recommendation"] = "rebuild_index"
                else:
                    start, end = self._mdat_payload(m, size)
                    if start is None:
                        start, end = 0, size
                    info["raw_codec"] = detect_stream(m, start, end)
                    info["recommendation"] = "raw_" + info["raw_codec"] if info["raw_codec"] else "no_video"
                    fd, apath = tempfile.mkstemp(prefix="mp4rescue_probe_", suffix=".aac")
                    os.close(fd)
                    try:
                        n, _ = extract_adts(m, start, min(end, start + 32 * 1024 * 1024), apath)
                        info["adts_audio"] = n >= 5
                    finally:
                        try:
                            os.remove(apath)
                        except OSError:
                            pass
                return info
            finally:
                m.close()
