"""Línea de comandos:  python -m mp4rescue.cli video_danado.mp4 -o reparado.mp4"""
import argparse
import json
import os
import sys

from .core import Motor


def _analyze(args):
    motor = Motor(log=lambda _: None, prog=lambda f, t: None, lang=args.lang)
    info = motor.analizar(args.input)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(f"File: {info['path']}")
        print(f"Size: {info['size']} bytes")
        print(f"ftyp: {info['ftyp']}  moov: {info['moov']}  mdat: {info['mdat']}")
        if info["moov_offset"] is not None:
            print(f"moov offset: {info['moov_offset']}  complete: {info['moov_complete']}")
        for t in info["tracks"]:
            print(f"track: {t['handler']} codec={t['codec']} samples={t['samples']}")
        if info.get("raw_codec"):
            print(f"raw video: {info['raw_codec']}  adts audio: {info['adts_audio']}")
        print(f"recommendation: {info['recommendation']}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mp4rescue", description="Repair damaged MP4/MOV videos / Repara vídeos MP4/MOV dañados.")
    ap.add_argument("input", help="damaged video (work on a COPY) / vídeo dañado (usa una COPIA)")
    ap.add_argument("-o", "--output", help="output file (default: <name>_repaired.mp4)")
    ap.add_argument("--fps", type=float, default=25.0,
                    help="recording frame rate for indexless recovery (taken from --ref when possible)")
    ap.add_argument("--ref", help="healthy video from the same device, used to rebuild a lost/truncated index\n"
                                  "or to supply missing codec parameters")
    ap.add_argument("--lang", choices=["es", "en"], help="message language")
    ap.add_argument("--analyze", action="store_true", help="inspect the file and print a diagnosis without repairing")
    ap.add_argument("--json", action="store_true", help="with --analyze, print the diagnosis as JSON")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.input):
        print("File not found:", a.input)
        return 1
    if a.analyze:
        return _analyze(a)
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
