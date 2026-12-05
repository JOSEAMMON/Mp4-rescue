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
    r = {"handler": handler, "codec": b"????", "sizes": [], "offs": [], "stsc": []}
    x = child(m, *stbl, b"stsd")
    if x:
        r["codec"] = bytes(m[x[0] + 12:x[0] + 16])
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
                        return "sano", self.t("intact")
                self.log(self.t("searching_moov"))
                ini = self._find_moov(m)
                if ini is not None:
                    self.log(self.t("moov_found", pos=ini))
                    r = self._index_method(m, ini, size, salida)
                    if r:
                        return r
                else:
                    self.log(self.t("no_index"))
                return self._raw_method(m, size, salida, fps, ref)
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
        if pos_mdat < 24:
            return "error", self.t("no_space")
        ftyp = (b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" if pos_mdat >= 32
                else b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomavc1")
        rest = pos_mdat - len(ftyp)
        if rest == 0:
            free = b""
        elif rest >= 8:
            free = rest.to_bytes(4, "big") + b"free" + bytes(rest - 8)
        else:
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

    # --- método 2: sin índice; se extrae el flujo H.264 en bruto y se empaqueta con FFmpeg
    def _raw_method(self, m, size, salida, fps, ref):
        ff = shutil.which("ffmpeg")
        if not ff:
            return "error", self.t("no_ffmpeg")
        tmp = tempfile.mkdtemp(prefix="mp4rescue_")
        try:
            h264 = os.path.join(tmp, "raw.h264")
            st = {"sps": 0, "pps": 0, "frames": 0}
            idx = m.find(b"mdat")
            pos = idx + 4 if idx != -1 else 0
            self.log(self.t("searching_raw"))
            with open(h264, "wb") as out:
                while pos < size - 5:
                    if h264_chain(m, pos, size):
                        ln = h264_plausible(m, pos, size)
                        nal = m[pos + 4:pos + 4 + ln]
                        t = nal[0] & 0x1F
                        out.write(START)
                        out.write(nal)
                        if t == 7:
                            st["sps"] += 1
                        elif t == 8:
                            st["pps"] += 1
                        elif t in (1, 5):
                            st["frames"] += 1
                        pos += 4 + ln
                    else:
                        pos += 1
                    if pos % (8 * 1024 * 1024) < 4:
                        self.prog(0.05 + 0.75 * pos / size, self.t("searching"))
            self.log(self.t("raw_stats", **st))
            if st["frames"] < 2:
                return "error", self.t("no_h264")
            if st["sps"] == 0 or st["pps"] == 0:
                if not ref:
                    return "necesita_ref", self.t("needs_ref")
                params = os.path.join(tmp, "params.h264")
                r = subprocess.run([ff, "-y", "-loglevel", "error", "-i", ref, "-map", "0:v:0", "-c", "copy",
                                    "-bsf:v", "h264_mp4toannexb", "-frames:v", "1", "-f", "h264", params],
                                   creationflags=NOWIN)
                if r.returncode != 0 or not os.path.isfile(params):
                    return "error", self.t("ref_unreadable")
                comb = os.path.join(tmp, "comb.h264")
                with open(comb, "wb") as c, open(params, "rb") as a, open(h264, "rb") as b:
                    c.write(a.read())
                    shutil.copyfileobj(b, c)
                h264 = comb
            self.prog(0.9, self.t("packing"))
            r = subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-f", "h264",
                                "-i", h264, "-c", "copy", salida], creationflags=NOWIN)
            if r.returncode != 0 or not os.path.isfile(salida) or os.path.getsize(salida) < 1024:
                return "error", self.t("ffmpeg_fail")
            return "ok", self.t("raw_done", frames=st["frames"], fps=fps)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
