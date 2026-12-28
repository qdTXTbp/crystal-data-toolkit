"""Create deterministic radiography, section and pixel-coordinate phantoms.

All intensities are synthetic test data. There are no clinical or research images.
Run in an empty directory under tests or point at the new example directory.
"""
from pathlib import Path
import csv

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "docs" / "示例工程" / "科研制图"


def _save(folder, name, array):
    with (folder / name).open("xb") as out:
        Image.fromarray(np.clip(array, 0, 255).astype("uint8")).save(out, format="PNG")


def generate(folder):
    folder.mkdir(parents=True, exist_ok=True)
    # Chord lengths through two spheres (radiograph) and a single central
    # section (tomogram). A small off-centre inclusion identifies each case.
    y, x = np.mgrid[-180:180, -200:200]
    d = np.hypot(x, y)
    for sample, point, a, b in [("P01", "A", 46, -34), ("P02", "B", -56, 11)]:
        distance = np.hypot(x-a, y-b)
        projection = (12 + 1.32 * np.sqrt(np.maximum(0., 152**2-d**2)) -
                      2.3 * np.sqrt(np.maximum(0., 27**2-distance**2)))
        section = np.where(d <= 152, 142 + 40*np.sin(d*.27), 12)
        section[distance <= 27] = 38
        _save(folder, f"{sample}-{point}-XR.png", projection)
        _save(folder, f"{sample}-{point}-CT.png", section)
    with (folder / "珍珠观察.csv").open("x", newline="", encoding="utf-8-sig") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerows([["编号","测点","生长位置"],["P02","B","后缘"],["P01","A","前缘"]])

    # Artificial, uncalibrated RGB markers, deliberately independent of Lab.
    # The spots and their orientation code the row ID, not measured colour.
    y, x = np.mgrid[-130:130, -145:145]
    r = np.hypot(x, y)
    for key in range(8):
        phi = key*np.pi/4
        marker = np.hypot(x-67*np.cos(phi), y-67*np.sin(phi)) < 13
        patch = np.where((r<=115) & ~marker, 1-.5*(r/115)**2, 0.)
        rgb = np.asarray([(170,72,140),(70,158,92),(130,104,195),(183,107,86),
                          (124,74,138),(58,139,102),(162,98,130),(73,133,175)][key])
        pix = 248.*(r>115)[:,:,None] + rgb*patch[:,:,None]
        _save(folder, "P%02d-%s.png" % (key//2+1, "AB"[key%2]), pix)
    # Hexagonal mask, void, lamellae and smaller attached grains on a metric grid.
    y, x = np.mgrid[0:720, 0:1280]
    matrix = np.where((x%100==0)|(y%100==0),226,244)
    body = ((np.abs(x-597) <= 433) & (np.abs(y-344) <= 242)
            & (np.abs(x-597)+1.6*np.abs(y-344) <= 631))
    holes = ((x-428)**2+(y-302)**2 < 73**2)
    lamellae = (x + y//3) % 35 < 7
    mask = np.where(body & ~holes, np.where(lamellae,67,131), matrix)
    mask[np.abs(x-979)+1.4*np.abs(y-469)<212] = 112
    mask[np.abs(x-1086)+1.1*np.abs(y-358)<79] = 84
    mask[60:76,60:76] = 0
    _save(folder, "参考显微图.png", mask)


if __name__ == "__main__":
    generate(ROOT / "影像")
