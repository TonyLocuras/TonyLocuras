#!/usr/bin/env python3
"""Radar de outliers: vistas de cada vídeo / mediana de su canal, con el feed público de YouTube.

  radar.py [--min 3] [--dias 60]   outliers de canales.txt
  radar.py --canal UCxxxx          todos los vídeos recientes de un canal
  radar.py --test
"""
import argparse
import datetime as dt
import pathlib
import statistics
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

NS = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/"}
FORMATOS = {"largo": "UULF", "short": "UUSH"}


def bajar(canal, formato):
    url = f"https://www.youtube.com/feeds/videos.xml?playlist_id={FORMATOS[formato]}{canal[2:]}"
    for intento in range(3):
        try:
            with urllib.request.urlopen(url, timeout=25) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:  # el canal no tiene vídeos de este formato
                return None
            if intento == 2:
                raise
            time.sleep(10 * (intento + 1))


def leer(xml):
    videos = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        stats = e.find(".//m:statistics", NS)
        if stats is not None:
            videos.append({
                "titulo": e.findtext("a:title", "", NS),
                "url": e.find("a:link", NS).get("href"),
                "fecha": dt.datetime.fromisoformat(e.findtext("a:published", "", NS)),
                "vistas": int(stats.get("views")),
            })
    # shortcut: el feed solo da los últimos 15 vídeos; para más historial, YouTube Data API
    mediana = statistics.median(v["vistas"] for v in videos) if videos else 0
    for v in videos:
        v["ratio"] = v["vistas"] / mediana if mediana else 0
    return videos


def test():
    entrada = ('<entry><title>t{0}</title><link href="u{0}"/><published>2026-01-01T00:00:00+00:00</published>'
               '<m:group><m:community><m:statistics views="{0}"/></m:community></m:group></entry>')
    xml = f'<feed xmlns="{NS["a"]}" xmlns:m="{NS["m"]}">' + "".join(entrada.format(n) for n in (100, 100, 1000)) + "</feed>"
    assert [v["ratio"] for v in leer(xml)] == [1, 1, 10]
    assert leer(f'<feed xmlns="{NS["a"]}"/>') == []
    print("ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--min", type=float, default=3, help="veces la mediana del canal")
    p.add_argument("--dias", type=int, default=60)
    p.add_argument("--canal")
    p.add_argument("--test", action="store_true")
    a = p.parse_args()
    if a.test:
        return test()
    if a.canal:
        canales, minimo, desde = [(a.canal, a.canal)], 0, None
    else:
        lineas = (pathlib.Path(__file__).parent / "canales.txt").read_text(encoding="utf-8").splitlines()
        canales = [l.split(maxsplit=1) for l in lineas if l.strip() and not l.startswith("#")]
        minimo, desde = a.min, dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.dias)
    hallados, fallos = [], 0
    for cid, nombre in canales:
        for formato in FORMATOS:
            try:
                xml = bajar(cid, formato)
                videos = leer(xml) if xml else []
            except (OSError, ET.ParseError) as e:
                print(f"AVISO: {nombre} ({formato}) sin datos: {e}", file=sys.stderr)
                fallos += 1
                continue
            hallados += [(v, nombre, formato) for v in videos
                         if v["ratio"] >= minimo and (desde is None or v["fecha"] >= desde)]
    for v, nombre, formato in sorted(hallados, key=lambda h: -h[0]["ratio"]):
        print(f'{v["ratio"]:.1f}x | {v["vistas"]:,} vistas | {formato} | {v["fecha"]:%Y-%m-%d %H:%M} UTC | {nombre} | {v["titulo"]} | {v["url"]}')
    if not hallados:
        print("Sin outliers.")
    if fallos == len(canales) * len(FORMATOS):
        sys.exit("Ningún canal respondió: esto es un fallo del radar, no falta de outliers.")


if __name__ == "__main__":
    main()
