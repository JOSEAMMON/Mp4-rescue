"""Línea de comandos:  python -m mp4rescue.cli video_danado.mp4 -o reparado.mp4"""
import argparse
import os
import sys

from .core import Motor


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mp4rescue", description="Repair damaged MP4/MOV videos / Repara vídeos MP4/MOV dañados.")
    ap.add_argument("input", help="damaged video (work on a COPY) / vídeo dañado (usa una COPIA)")
    ap.add_argument("-o", "--output", help="output file (default: <name>_repaired.mp4)")
    ap.add_argument("--fps", type=float, default=25.0, help="frames per second, only used when the video has no index")
    ap.add_argument("--ref", help="healthy video from the same device, only used if SPS/PPS are missing")
    ap.add_argument("--lang", choices=["es", "en"], help="message language")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.input):
        print("File not found:", a.input)
        return 1
    out = a.output or os.path.splitext(a.input)[0] + "_repaired.mp4"
    if os.path.abspath(out) == os.path.abspath(a.input):
        print("Output must differ from input.")
        return 1
    motor = Motor(log=print, prog=lambda f, t: None, lang=a.lang)
    estado, msg = motor.reparar(a.input, out, a.fps, a.ref)
    print("\n" + msg)
    if estado in ("ok", "sano"):
        if estado == "ok":
            print("->", out)
        return 0
    return 2 if estado == "necesita_ref" else 1


if __name__ == "__main__":
    sys.exit(main())
