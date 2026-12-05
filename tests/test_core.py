import os
import shutil
import struct
import subprocess

import pytest

from mp4rescue.core import Motor

FF, FP = shutil.which("ffmpeg"), shutil.which("ffprobe")
pytestmark = pytest.mark.skipif(not (FF and FP), reason="ffmpeg/ffprobe no disponibles")


def frames(path):
    out = subprocess.run([FP, "-v", "error", "-count_frames", "-select_streams", "v:0",
                          "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else 0


def atoms(data):
    pos, res = 0, []
    while pos < len(data):
        sz = struct.unpack(">I", data[pos:pos + 4])[0]
        res.append((data[pos + 4:pos + 8], data[pos:pos + sz]))
        pos += sz
    return res


@pytest.fixture(scope="session")
def base(tmp_path_factory):
    d = tmp_path_factory.mktemp("videos")
    src = d / "src.mp4"
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=5:size=320x240:rate=25",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
    at = dict(atoms(src.read_bytes()))
    order = [t for t, _ in atoms(src.read_bytes())]
    ftyp, mdat = at[b"ftyp"], at[b"mdat"]
    free = at.get(b"free", b"")
    moov = bytearray(at[b"moov"])
    if order.index(b"moov") < order.index(b"mdat"):          # mover moov al final y corregir offsets
        i = moov.find(b"stco")
        n = struct.unpack(">I", moov[i + 8:i + 12])[0]
        for k in range(n):
            o = i + 12 + 4 * k
            moov[o:o + 4] = struct.pack(">I", struct.unpack(">I", moov[o:o + 4])[0] - len(moov))
        data = ftyp + free + mdat + bytes(moov)
    else:
        data = src.read_bytes()
    good = d / "moov_final.mp4"
    good.write_bytes(data)
    mdat_start = len(ftyp) + len(free)
    bad = bytearray(data)
    junk = b"basura de otro archivo borrado " * 10
    bad[:mdat_start + 8] = junk[:mdat_start + 8]
    (d / "principio_roto.mp4").write_bytes(bytes(bad))
    (d / "sin_indice.mp4").write_bytes(ftyp + free + mdat)
    return d, src


def test_indice_conservado(base, tmp_path):
    d, _ = base
    st, msg = Motor(lang="es").reparar(str(d / "principio_roto.mp4"), str(tmp_path / "o.mp4"))
    assert st == "ok", msg
    assert frames(tmp_path / "o.mp4") == 125


def test_archivo_sano(base, tmp_path):
    d, _ = base
    st, _ = Motor(lang="en").reparar(str(d / "moov_final.mp4"), str(tmp_path / "o.mp4"))
    assert st == "sano"


def test_sin_indice_necesita_referencia(base, tmp_path):
    d, _ = base
    st, _ = Motor(lang="en").reparar(str(d / "sin_indice.mp4"), str(tmp_path / "o.mp4"))
    assert st == "necesita_ref"


def test_sin_indice_con_referencia(base, tmp_path):
    d, src = base
    st, msg = Motor(lang="en").reparar(str(d / "sin_indice.mp4"), str(tmp_path / "o.mp4"), 25, str(src))
    assert st == "ok", msg
    assert frames(tmp_path / "o.mp4") >= 120


@pytest.fixture(scope="session")
def hevc(tmp_path_factory):
    d = tmp_path_factory.mktemp("hevc")
    src = d / "src_hevc.mp4"
    r = subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=duration=3:size=320x240:rate=25", "-c:v", "libx265",
                        "-pix_fmt", "yuv420p", "-x265-params", "log-level=error", str(src)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("libx265 no disponible")
    at = dict(atoms(src.read_bytes()))
    (d / "sin_indice_hevc.mp4").write_bytes(at[b"ftyp"] + at.get(b"free", b"") + at[b"mdat"])
    return d, src


def test_sin_indice_hevc_con_referencia(hevc, tmp_path):
    d, src = hevc
    st, msg = Motor(lang="en").reparar(str(d / "sin_indice_hevc.mp4"), str(tmp_path / "o.mp4"), 25, str(src))
    assert st == "ok", msg
    assert frames(tmp_path / "o.mp4") >= 70


def test_analizar_moov_cortado(base):
    d, _ = base
    data = (d / "moov_final.mp4").read_bytes()
    p = d / "moov_cortado.mp4"
    p.write_bytes(data[:-8])
    info = Motor(lang="en").analizar(str(p))
    assert not info["moov_complete"]
    assert info["recommendation"] == "rebuild_index"
    st, _ = Motor(lang="en").reparar(str(p), str(d / "o_cortado.mp4"))
    assert st != "sano"


def test_archivo_pequeno(tmp_path):
    p = tmp_path / "x.mp4"
    p.write_bytes(b"0" * 100)
    st, _ = Motor(lang="en").reparar(str(p), str(tmp_path / "o.mp4"))
    assert st == "error"


def test_analizar_indice_conservado(base):
    d, _ = base
    info = Motor(lang="en").analizar(str(d / "principio_roto.mp4"))
    assert info["moov_offset"] is not None and info["moov_complete"]
    assert any(t["handler"] == "vide" and t["samples"] > 0 for t in info["tracks"])
    assert info["recommendation"] == "repair_header"


def test_analizar_sin_indice(base):
    d, _ = base
    info = Motor(lang="en").analizar(str(d / "sin_indice.mp4"))
    assert info["moov_offset"] is None
    assert info["raw_codec"] == "h264"
    assert info["recommendation"] == "raw_h264"
