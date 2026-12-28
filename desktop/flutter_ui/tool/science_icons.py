"""Build the original Crystal Science pictograms offline.

Run with Python 3, fontTools and shapely 2.1 in flutter_ui. Only the generated
TrueType asset is shipped. No system font or downloaded artwork is used.
All coordinates use a 24-unit design grid. Preserve the code points in ORDER
when adding a pictogram: pinned command IDs live across software upgrades.
"""
from math import cos, sin, pi
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from shapely import LineString, Point, Polygon, box, union_all, set_precision
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[1]
ORDER = """
spectrumBook xrdBook gemBook peaks fit range baseline smooth
normalize stack nextPeaks nextFit proPeaks proFit absorb bands
beam trend compareBase map joint tableBase none linear
asls snip quickFit fitRange singlePeak peakTable average concat
cifIn measure cell slice lattice cellTable sites molecule
xrd compareXrd phases hkl diffXrd width grain refine
quickXrd matchXrd scope quant pls drift calibration matrix
grid overlay heatmap elements paperTable derivedTable spectrumReport spectrumOut
resultCsv json methodJson jws jdx opus spc poly
fourPanels cif html png svg csv xlsx peakCsv
cifSearch libPeak gemLibrary refMatch refPeaks evidence unknown peakSearch
distance angle torsion projection supercell pickAtom sectionPlane atomicStyle
perspective ramanTrace infraredTrace visibleTrace diffractogram crystalFile refinementFile objectTree seedPeak
pearlImages labPairs habitSketch microInsets eosFit strainTensor emissionCie libsPca
mossbauer tiltModes sampleMap kriging tas twConcordia luhfIsochron reciprocalVolume
spectralVolume phosphorescence elementScreen adpTable adpEllipsoids coordinationIvton gsasRefine components
""".split()


def stroke(*xy, w=1.8):
    return LineString(list(zip(xy[::2], xy[1::2], strict=True))).buffer(
        w/2, cap_style="round", join_style="round", quad_segs=5)


def dot(x, y, r=1.6):
    return Point(x, y).buffer(r, quad_segs=9)


def ring(x, y, r, w=1.75):
    return dot(x, y, r+w/2) - dot(x, y, r-w/2)


def rect(x, y, r, b, w=1.7):
    return stroke(x, y, r, y, r, b, x, b, x, y, w=w)


def arc(x, y, r, start, end, w=1.8):
    a = [pi/180*(start + (end-start)*i/24) for i in range(25)]
    return stroke(*[v for t in a for v in (x+r*cos(t), y+r*sin(t))], w=w)


def together(*shapes):
    return union_all(shapes)


def curve(x, y, width, height, w=1.8):
    # Symmetric bell with low tails.
    points = [(-1, 0), (-.8, -.04), (-.61, -.16), (-.46, -.42), (-.3, -.73),
              (-.15, -.94), (0, -1), (.15, -.94), (.3, -.73), (.46, -.42),
              (.61, -.16), (.8, -.04), (1, 0)]
    return stroke(*[v for u, t in points for v in (x+width*u, y+height*t)], w=w)


def tick(x, y):
    return stroke(x-3, y, x-.8, y+2, x+3.4, y-2.5, w=2)


def arrow(x, y):
    return together(stroke(x-3.5, y, x+3, y),
                    stroke(x+.5, y-3, x+3.5, y, x+.5, y+3))


def lens(x, y, r=3.8):
    return together(ring(x, y, r, 2), stroke(x+.72*r, y+.72*r, x+1.5*r, y+1.5*r, w=2.25))


def flash(x, y):
    return Polygon([(x+.3, y-5), (x-4, y+.8), (x-.4, y+.8), (x-1.2, y+5),
                    (x+3.8, y-1.1), (x+.6, y-1.1), (x+2.1, y-5)])


def grid(x, y, width, height, nx=2, ny=3, w=1.6):
    return together(rect(x, y, x+width, y+height, w),
                    *(stroke(x+width*i/nx, y, x+width*i/nx, y+height, w=w)
                      for i in range(1, nx)),
                    *(stroke(x, y+height*i/ny, x+width, y+height*i/ny, w=w)
                      for i in range(1, ny)))


def add_badge(image, badge):
    return together(image-badge.buffer(1.7), badge)


def diamond(x=12, y=12, r=9):
    return together(stroke(x-r, y-.16*r, x-.61*r, y-.7*r, x+.61*r, y-.7*r,
                           x+r, y-.16*r, x, y+.83*r, x-r, y-.16*r, x+r, y-.16*r,
                           w=1.55),
                    stroke(x-.25*r, y-.64*r, x, y+.83*r, x+.25*r, y-.64*r, w=1.4))


def cube(x=12, y=12, r=10):
    return together(stroke(x, y-r, x+.88*r, y-.52*r, x+.88*r, y+.52*r,
                           x, y+r, x-.88*r, y+.52*r, x-.88*r, y-.52*r, x, y-r),
                    stroke(x-.88*r, y-.52*r, x, y, x+.88*r, y-.52*r),
                    stroke(x, y, x, y+r))


def book(image):
    return together(stroke(20, 21, 6, 21, 4, 20, 4, 5, 6, 3, 20, 3, 20, 17,
                           6, 17, 4, 19), image)


def knobs():
    return together(stroke(3, 16, 21, 16, w=1.55), stroke(3, 21, 21, 21, w=1.55),
                    dot(15, 16, 2), dot(8, 21, 2))


def braces(x, y, d, h):
    return together(*(stroke(x+s*(d-2.5), y-h, x+s*d, y-h, x+s*d, y-2,
                             x+s*(d+2.3), y, x+s*d, y+2, x+s*d, y+h,
                             x+s*(d-2.5), y+h) for s in (-1, 1)))


def scientific_icons():
    g = {}
    peaks = stroke(2, 19, 5, 19, 9, 5, 12, 18, 16, 10, 19, 19, 22, 19)
    diffractogram = together(stroke(2, 20, 22, 20),
                             *(stroke(x, 20, x, y, w=2) for x, y in
                               [(4, 14), (9, 3), (13, 11), (19, 7)]))
    g["spectrumBook"] = book(stroke(7, 13, 9, 13, 12, 6, 14, 12, 17, 10))
    g["xrdBook"] = book(together(stroke(8, 13, 8, 10), stroke(12, 13, 12, 6),
                               stroke(16, 13, 16, 8)))
    g["gemBook"] = book(diamond(12, 10, 5.5))
    g["peaks"] = together(peaks, dot(9, 5, 2.4), dot(16, 10, 2.2))
    g["fit"] = together(curve(9, 19, 7, 14), curve(15.5, 19, 6.5, 10))
    g["range"] = together(stroke(6, 3, 3, 3, 3, 21, 6, 21),
                          stroke(18, 3, 21, 3, 21, 21, 18, 21),
                          stroke(6, 15, 9, 15, 12, 7, 15, 15, 18, 15))
    g["baseline"] = together(stroke(2, 14, 5, 15, 8, 4, 12, 14, 16, 10, 19, 13, 22, 11),
                             stroke(2, 19, 7, 20, 14, 19, 22, 16, w=2.2))
    g["smooth"] = together(curve(12, 19, 10, 12, w=2.1),
                           stroke(2, 11, 5, 6, 6, 8, 9, 3, w=1.5),
                           stroke(15, 3, 17, 7, 19, 5, 22, 11, w=1.5))
    g["normalize"] = together(stroke(3, 3, 21, 3), stroke(3, 21, 21, 21),
                              stroke(17, 6, 17, 18), stroke(14, 9, 17, 6, 20, 9),
                              stroke(14, 15, 17, 18, 20, 15), curve(7, 17, 5, 10))
    g["stack"] = together(*(stroke(2, i, 6, i, 9, i-5, 12, i,
                                  15, i-2, 18, i, 22, i) for i in (8, 15, 22)))
    g["nextPeaks"] = together(stroke(2, 19, 4, 19, 7, 5, 10, 18, 12, 12),
                               dot(7, 5, 2), arrow(18, 13))
    g["nextFit"] = together(curve(8, 19, 6, 14), arrow(18, 10), stroke(15, 19, 21, 19))
    g["proPeaks"] = together(stroke(2, 11, 5, 11, 8, 2, 11, 11, 15, 5, 18, 11, 22, 11),
                              knobs())
    g["proFit"] = together(curve(12, 11, 10, 9), knobs())
    g["absorb"] = together(stroke(8, 3, 8, 20, 16, 20, 16, 3),
                           box(9, 13, 15, 19), arrow(5, 9),
                           stroke(18, 9, 21, 9), stroke(20, 7, 22, 9, 20, 11, w=1.4))
    g["bands"] = together(box(7.1, 3, 10, 21), box(14.25, 3, 17, 21),
                          stroke(2, 6, 6, 6, 8, 17, 11, 9, 13, 8, 15, 18, 19, 5, 22, 5))
    g["beam"] = together(stroke(2, 12, 6, 12, 10, 6, 21, 6),
                         stroke(6, 12, 10, 18, 21, 18),
                         stroke(19, 3.5, 21.5, 6, 19, 8.5),
                         stroke(19, 15.5, 21.5, 18, 19, 20.5),
                         stroke(13, 2, 13, 10), stroke(13, 14, 13, 22))
    g["trend"] = together(*(stroke(x, 21, x, 28-x, w=2.2) for x in (10, 14, 18)),
                          stroke(2, 15, 8, 9, 12, 12, 21, 3), stroke(15, 3, 21, 3, 21, 9))
    g["compareBase"] = together(curve(12, 13, 10, 10),
                                stroke(2, 16, 7, 18, 13, 18, 22, 15),
                                stroke(2, 21, 22, 21, w=1.5))
    g["map"] = together(grid(2.5, 2.5, 19, 12, 3, 2), box(9, 3, 15, 8),
                        stroke(2, 21, 6, 21, 9, 17, 13, 21, 17, 18, 21, 21))
    g["joint"] = together(curve(12, 10, 10, 7), curve(12, 21, 10, 7),
                          stroke(12, 3, 12, 20, w=1.6))
    g["tableBase"] = together(grid(3, 3, 18, 10, 2, 2), stroke(3, 17, 11, 20, 21, 16))
    for name, base in (
        ("none", stroke(4, 17, 20, 17)),
        ("linear", stroke(4, 18, 20, 9)),
        ("asls", stroke(4, 11, 7, 15, 10, 17, 14, 17, 17, 15, 20, 11)),
        ("snip", stroke(4, 17, 8, 17, 8, 13, 13, 13, 13, 9, 18, 9, 18, 6))):
        g[name] = together(stroke(3, 3, 3, 21, 21, 21), base,
                           *(dot(x, y, 1.05) for x, y in [(7, 9), (11, 5), (15, 6)]))
    g["none"] = together(stroke(3, 3, 3, 21, 21, 21), curve(12, 16, 7, 12),
                         stroke(3, 3, 21, 21, w=2.2))
    g["quickFit"] = together(curve(9, 19, 7, 14), flash(18, 8))
    g["fitRange"] = together(stroke(3, 3, 3, 21), stroke(21, 3, 21, 21),
                             curve(12, 17, 6, 10))
    g["singlePeak"] = together(stroke(2, 20, 6, 20, 12, 5, 18, 20, 22, 20),
                               dot(12, 5, 2.7))
    g["peakTable"] = together(grid(3, 12, 18, 9, 3, 2),
                              stroke(3, 8, 8, 8, 11, 2, 14, 8, 18, 5, 21, 8))
    g["average"] = together(stroke(2, 12, 22, 12, w=2.3),
                            arc(12, 13, 10, 208, 332), arc(12, 11, 10, 28, 152))
    g["concat"] = together(stroke(2, 17, 5, 7, 9, 14, 15, 9, 18, 16, 22, 10),
                            stroke(12, 3, 12, 7), stroke(12, 16, 12, 21))

    g["cifIn"] = add_badge(cube(14, 12, 9.5), arrow(6, 14))
    g["measure"] = together(stroke(3, 20, 8, 5, 20, 15), dot(3.5, 20, 2.2),
                            dot(8, 5, 2.5), dot(20, 15, 2.4), arc(8, 5, 8, 42, 104))
    g["cell"] = cube()
    g["slice"] = together(stroke(4, 11, 4, 6, 12, 2, 20, 6, 20, 11),
                          stroke(4, 14, 4, 18, 12, 22, 20, 18, 20, 14),
                          Polygon([(1, 12), (12, 7.5), (23, 12), (12, 16.5)]))
    g["lattice"] = together(stroke(4, 2, 4, 20, 22, 20), stroke(4, 20, 17, 7),
                            stroke(4, 9, 15, 9, 15, 20, w=1.5),
                            arc(4, 20, 7, -50, 0), dot(4, 20, 2.3))
    g["cellTable"] = together(grid(12, 10, 10, 11, 2, 3), cube(7.6, 8.2, 6.4))
    g["sites"] = together(*(dot(4, i, 2) for i in (5, 12, 19)),
                          *(stroke(9, i, 21, i) for i in (5, 12, 19)),
                          stroke(16, 3, 16, 21, w=1.6))
    g["molecule"] = together(stroke(5, 6, 13, 12, 20, 6, w=2.2), stroke(13, 12, 9, 19),
                            dot(5, 6, 3.2), dot(13, 12, 3.8), dot(20, 6, 2.4),
                            dot(9, 19, 3))
    g["xrd"] = diffractogram
    g["compareXrd"] = together(stroke(2, 11, 5, 11, 7, 2, 9, 11, 12, 6, 14, 11,
                                       17, 11, 19, 4, 21, 11),
                               stroke(3, 14, 21, 14),
                               *(stroke(x, 14, x, y) for x, y in [(7, 21), (12, 18), (19, 20)]))
    g["phases"] = together(stroke(2, 9, 5, 9, 7, 2, 10, 9, 13, 4, 16, 9, 22, 9),
                           *(stroke(2, y, 22, y) for y in (15, 21)),
                           *(stroke(x, y-3, x, y) for x, y in [(7, 15), (18, 15),
                                                              (4, 21), (13, 21)]))
    g["hkl"] = together(stroke(2, 21, 21, 21), stroke(6, 20, 6, 13),
                        stroke(12, 20, 12, 10), stroke(18, 20, 18, 15),
                        Polygon([(7, 2), (17, 2), (12, 8)]))
    g["diffXrd"] = together(stroke(2, 12, 22, 12, w=1.4),
                            stroke(2, 12, 5, 12, 8, 3, 11, 21, 14, 8, 17, 15, 21, 12))
    g["width"] = together(curve(12, 21, 10, 18), stroke(2, 12, 22, 12),
                          stroke(4, 9, 1.5, 12, 4, 15), stroke(20, 9, 22.5, 12, 20, 15))
    g["grain"] = together(stroke(2, 8, 9, 2, 19, 4, 22, 14, 15, 22, 4, 20, 2, 8),
                          stroke(2, 8, 10, 10, 15, 6, 19, 4),
                          stroke(10, 10, 9, 16, 15, 22), stroke(4, 20, 9, 16),
                          stroke(15, 6, 17, 13, 22, 14))
    g["refine"] = add_badge(cube(10, 11, 9), tick(18, 18))
    g["quickXrd"] = add_badge(diffractogram, flash(17, 7))
    g["matchXrd"] = add_badge(diffractogram, lens(16, 15))
    g["scope"] = together(stroke(6, 21, 21, 21), stroke(3, 16, 12, 16),
                          arc(12, 13, 8, -65, 112, w=2.3),
                          stroke(6, 11, 11, 2, 15, 4.2, 10, 13, 6, 11),
                          dot(14, 7, 2.3))
    g["quant"] = together(stroke(3, 3, 3, 21, 21, 21), stroke(6, 17, 20, 3),
                          dot(7, 13), dot(13, 13), dot(15, 5), dot(20, 7))
    g["pls"] = together(stroke(2, 17, 22, 7, w=2), stroke(5, 8, 8, 14, w=1.35),
                        stroke(14, 4, 17, 9, w=1.35), stroke(12, 12, 15, 18, w=1.35),
                        dot(5, 8, 2), dot(14, 4, 2), dot(15, 18, 2), dot(7, 20))
    g["drift"] = together(stroke(3, 6, 21, 6, w=1.55), stroke(3, 19, 21, 19, w=1.55),
                          stroke(3, 15, 7, 11, 11, 14, 20, 3), dot(20, 3, 2.1))
    g["calibration"] = together(stroke(3, 3, 3, 21, 21, 21),
                                stroke(6, 16, 9, 11, 14, 7, 21, 5),
                                ring(10, 10.5, 2.5), ring(17, 6, 2.5))
    g["matrix"] = together(stroke(5, 3, 2, 3, 2, 21, 5, 21), stroke(19, 3, 22, 3, 22, 21, 19, 21),
                          *(dot(x, y, 1.7 if x == y else 1) for x in (7, 12, 17) for y in (7, 12, 17)))
    g["grid"] = together(stroke(3, 3, 3, 21, 21, 21), grid(7, 3, 14, 14, 3, 3))
    g["overlay"] = together(curve(9, 12, 7, 9), curve(15, 21, 7, 10),
                            stroke(2, 17, 6, 17, 10, 11, 14, 15, 18, 13, 22, 13))
    g["heatmap"] = together(*(box(x-s, y-s, x+s, y+s) for x in (5, 12, 19)
                              for y in (5, 12, 19) if (s := 2.8 - (abs(x-12)+abs(y-12))/10)))
    g["elements"] = together(rect(2, 4, 4, 7, 1.2), rect(19, 4, 22, 7, 1.2),
                             grid(2, 7, 6, 10, 2, 2, 1.2), grid(16, 7, 6, 10, 2, 2, 1.2),
                             grid(8, 12, 8, 5, 2, 1, 1.2), stroke(8, 20, 21, 20))
    g["paperTable"] = together(stroke(3, 4, 21, 4, w=2.3), stroke(3, 10, 21, 10, w=1.4),
                               stroke(3, 20, 21, 20, w=2.3),
                               *(stroke(i, 15, i+3, 15) for i in (4, 11, 17)))
    g["derivedTable"] = add_badge(g["paperTable"],
                                  together(stroke(17, 2, 17, 10, w=2.2), stroke(13, 6, 21, 6, w=2.2)))
    g["spectrumReport"] = together(rect(4, 2, 20, 22),
                                    stroke(7, 11, 10, 11, 13, 5, 15, 11, 17, 11),
                                    stroke(7, 15, 17, 15), stroke(7, 18, 14, 18))
    g["spectrumOut"] = together(stroke(2, 20, 4, 20, 7, 5, 10, 20, 13, 13, 16, 20, 22, 20),
                               stroke(17, 12, 17, 3), stroke(13, 7, 17, 3, 21, 7))
    g["json"] = together(braces(12, 12, 7, 8), dot(12, 9), dot(12, 15))
    g["methodJson"] = together(braces(12, 12, 7, 8), stroke(9, 8, 15, 8),
                               stroke(9, 16, 15, 16), dot(11, 8, 2), dot(13, 16, 2))
    g["poly"] = together(stroke(3, 7, 12, 2, 21, 7, 21, 17, 12, 22, 3, 17, 3, 7,
                                 12, 15, 21, 7, 3, 7), stroke(3, 17, 12, 15, 21, 17),
                         stroke(12, 15, 12, 22))
    g["fourPanels"] = together(rect(2.5, 4, 10, 20), rect(14, 4, 21.5, 20), dot(6.25, 12, 1.45), dot(17.75, 9, 1.3), dot(17.75, 15, 1.3))
    g["html"] = together(stroke(7, 6, 2, 12, 7, 18), stroke(17, 6, 22, 12, 17, 18),
                         stroke(14, 3, 10, 21))
    g.update(format_marks())
    g["cifSearch"] = add_badge(cube(10, 11, 8.7), lens(16, 15.6))
    g["libPeak"] = together(stroke(3, 4, 3, 21, 21, 21),
                            stroke(6, 17, 6, 3), stroke(9, 17, 12, 6, 15, 17, 19, 10, 21, 17))
    g["gemLibrary"] = together(diamond(11, 10, 9), stroke(3, 20, 22, 20),
                               stroke(21, 3, 21, 7), stroke(19, 5, 23, 5))
    g["refMatch"] = together(curve(9, 16, 7, 12), tick(18, 17), stroke(3, 20, 12, 20))
    g["refPeaks"] = together(grid(2, 5, 9, 15, 2, 3),
                             stroke(14, 18, 17, 5, 21, 18), dot(17, 5, 2.3))
    g["evidence"] = together(stroke(3, 3, 21, 3, 21, 19, 12, 15, 3, 19, 3, 3),
                             tick(12, 9))
    g["unknown"] = together(stroke(3, 11, 7, 4, 16, 4, 21, 11, 12, 21, 3, 11),
                            arc(12, 9, 2.4, 180, 440), stroke(12, 11, 12, 12.3),
                            dot(12, 15, 1.05))
    g["peakSearch"] = add_badge(peaks, lens(16, 14))
    g["distance"] = together(dot(4, 13, 2.7), dot(20, 13, 2.7),
                             stroke(4, 13, 20, 13), stroke(4, 6, 20, 6),
                             *(stroke(i, 6, i, 8, w=1.4) for i in (4, 8, 12, 16, 20)))
    g["angle"] = together(stroke(13, 3, 4, 19, 21, 19), arc(4, 19, 9, -60, 0),
                          dot(13, 3, 2), dot(4, 19, 2.5), dot(21, 19, 2))
    g["torsion"] = together(stroke(2, 5, 8, 12, 16, 12, 22, 19),
                            dot(2.5, 5, 2), dot(8, 12, 2.3), dot(16, 12, 2.3),
                            dot(21.5, 19, 2), arc(12, 12, 8, -90, -27),
                            arc(12, 12, 8, 90, 153))
    g["projection"] = together(rect(4, 4, 16, 16),
                               stroke(19, 6, 21, 6, 21, 21, 7, 21, 7, 19),
                               dot(8, 8, 2), dot(12, 12, 2))
    g["supercell"] = together(cube(), stroke(3.2, 12, 12, 17, 20.8, 12, w=1.45),
                              stroke(7.6, 19, 7.6, 9.5, 16.4, 4.5, w=1.45),
                              stroke(16.4, 19, 16.4, 9.5, 7.6, 4.5, w=1.45))
    g["pickAtom"] = add_badge(ring(9, 9, 6), together(dot(9, 9, 2.7),
                              Polygon([(11, 11), (22, 15), (18, 16), (22, 20), (20, 22),
                                       (16, 18), (15, 22)])))
    g["sectionPlane"] = together(stroke(2, 16, 9, 7, 22, 7, 15, 16, 2, 16),
                                 stroke(2, 20, 15, 20, 22, 11), dot(12, 11.5, 2))
    g["atomicStyle"] = together(dot(6.3, 11, 4.8), ring(17, 6, 3.3),
                               ring(17, 17, 4.2), dot(17, 17, 1.2))
    # The instrument's trace is more recognizable than a shared chart icon.
    g["perspective"] = together(rect(2.5, 2.5, 11.5, 21.5),
        stroke(11.5, 2.5, 21.5, 8, 21.5, 16, 11.5, 21.5),
        stroke(11.5, 12, 21.5, 12, w=1.5))
    g["ramanTrace"] = together(stroke(1.8, 19.5, 5, 19, 7, 9, 9, 18, 12, 18,
        14, 3, 16, 18, 18, 17, 19.5, 12, 21, 18, 22, 18, w=1.7))
    g["infraredTrace"] = together(stroke(2, 5, 4.5, 5.5, 7, 14, 9.5, 5.5,
        12, 5.5, 14, 20.5, 16, 6.5, 18.5, 13, 20.5, 5, 22, 5, w=1.7))
    g["visibleTrace"] = together(curve(11.8, 15.5, 9.5, 12.5, w=2),
        *(stroke(x, 19.2, x, 21.2, w=2.1) for x in (3, 7.5, 12, 16.5, 21)))
    g["diffractogram"] = together(stroke(2, 20.5, 22, 20.5),
        *(stroke(x, y, x, 20, w=1.9) for x,y in [(4,12), (8,3), (12.5,16), (16,7), (20,15)]))
    g["crystalFile"] = together(cube(12,12,9),
        *(dot(x,y,2) for x,y in [(4.1,7.3), (19.9,16.7), (12,12), (12,3), (12,21)]))
    g["refinementFile"] = together(stroke(3, 21, 3, 2.5, 15, 2.5, 20.5, 8, 20.5, 12),
        stroke(15, 2.5, 15, 8, 20.5, 8, w=1.5), stroke(3,21,10,21),
        stroke(6,15,8,15,10,7.5,12,15), tick(18,18))
    g["objectTree"] = together(rect(3,2.5,9,8.5),stroke(6,8.5,6,19,13,19),
        stroke(6,12,13,12),dot(17.5,19,3),ring(17.5,11,2.7))
    g["seedPeak"] = together(curve(9, 19, 7, 10),
        stroke(18, 3.5, 18, 12.5, w=2), stroke(13.5, 8, 22.5, 8, w=2),dot(9,9,2.3))
    g.update(research_icons())
    return g


def oval(x, y, a, b, degrees=0, w=1.8):
    """Rotated ellipse with constant stroke width, including its short axis."""
    angle = pi * degrees / 180
    c, s = cos(angle), sin(angle)
    uv = [(a*cos(i*pi/24), b*sin(i*pi/24)) for i in range(48)]
    return stroke(*[p for u, v in [*uv, uv[0]]
                    for p in (x + u*c - v*s, y + u*s + v*c)], w=w)


def research_icons():
    g = {}
    # A pearl in its shell, paired swatches, a pointed habit and a detail box.
    g["pearlImages"] = together(ring(12, 8, 5.5, 1.9), arc(12, 8, 2.5, 193, 254, 1.55),
        stroke(2, 13.5, 5, 18, 9, 20.5, 12, 21, 15, 20.5, 19, 18, 22, 13.5),
        stroke(2, 13.5, 22, 13.5))
    g["labPairs"] = together(stroke(4, 6, 20, 6), stroke(7, 3, 4, 6, 7, 9),
        stroke(17, 3, 20, 6, 17, 9), dot(6.25, 16.7, 4.2), ring(17.75, 16.7, 3.3))
    g["habitSketch"] = together(stroke(3, 21, 3, 8, 8, 2.5, 13, 8, 13, 13),
        stroke(3, 8, 13, 8), stroke(3, 21, 10, 21), stroke(8, 8, 8, 21),
        Polygon([(12.4, 21.8), (12.8, 17.7), (19.5, 6.4), (22.7, 8.3), (16, 19.6)]))
    g["microInsets"] = together(rect(2.5, 2.5, 9, 9), rect(11, 11, 21.5, 21.5),
        stroke(9, 2.5, 21.5, 11, w=1.6), stroke(2.5, 9, 11, 21.5, w=1.6),
        dot(16.25, 16.25, 2))

    # A compression curve with confidence ellipse, opposing pressure arrows,
    # a spectral locus, two score clusters and a downward resonance doublet.
    g["eosFit"] = together(stroke(3, 3, 4, 8, 6, 12, 9.5, 16, 14, 18.5, 21, 20.5, w=2),
        oval(14.9, 8.1, 6.5, 3.3, -37))
    g["strainTensor"] = together(oval(12, 12, 3.7, 9.4),
        stroke(1.7, 12, 7.8, 12), stroke(4.2, 8.5, 7.8, 12, 4.2, 15.5),
        stroke(22.3, 12, 16.2, 12), stroke(19.8, 8.5, 16.2, 12, 19.8, 15.5))
    g["emissionCie"] = together(stroke(6.9, 21.5, 4.9, 18.2, 3.5, 15, 2.7, 9,
        3, 5.1, 4.6, 2.7, 6.4, 2.5, 8.7, 3.9, 12.5, 7, 21.6, 15.6, 6.9, 21.5,
        w=1.95), dot(10.7, 13.5, 2.15))
    g["libsPca"] = together(stroke(11, 2.5, 11, 15.5, 3, 21),
        stroke(11, 15.5, 21.5, 19.5),
        *(dot(x, y, 1.7) for x, y in [(3.3, 5.5), (6.7, 9.5), (3.2, 13.4), (16, 12), (20, 8)]))
    g["mossbauer"] = together(stroke(2, 4, 4, 4.2, 5, 5.7, 6, 13, 7, 15, 8, 13, 9, 5.7,
        10, 4.2, 12, 4, 14, 4.2, 15, 5.7, 16, 13, 17, 15, 18, 13, 19, 5.7, 20, 4.2, 22, 4),
        stroke(3, 20, 21, 20), stroke(18.8, 17.8, 21, 20, 18.8, 22.2))

    # Octahedral rotation, map pin, nested contours and TAS fields.
    g["tiltModes"] = together(stroke(2.1, 12.1, 12, 7.5, 16.6, 17.4, 6.7, 22, 2.1, 12.1),
        dot(9.35, 14.75, 1.9), arc(10.6, 12.4, 9.6, -118, -4),
        stroke(16.8, 8.9, 20.2, 11.8, 22.2, 8.2))
    g["sampleMap"] = together(arc(12, 8.3, 6.35, 143, 397),
        stroke(6.93, 12.12, 12, 18, 17.07, 12.12), dot(12, 8.3, 2.2),
        arc(12, 13.7, 8.5, 28, 152))
    g["kriging"] = together(stroke(2.1, 14, 2.7, 11, 4.5, 9.2, 8.5, 7.1, 12, 3.3,
        14.6, 2.3, 17.5, 2.6, 20.6, 4.7, 21.9, 8.5, 21.5, 11.9, 20, 14.5,
        16, 16.8, 13, 20.3, 10, 21.7, 6.8, 21.2, 3.5, 19.2, 2.1, 16.2, 2.1, 14),
        oval(12, 12, 5.9, 3, -43, 1.7), dot(4, 4, 1.65), dot(20, 20, 1.65))
    g["tas"] = together(stroke(3, 3, 3, 21, 21, 21), stroke(3, 9, 20.5, 2.8),
        stroke(3, 14.5, 10, 14.5, 21, 8.5), stroke(10, 14.5, 10, 21),
        stroke(14.5, 12, 19, 21), stroke(9, 6.9, 12.6, 13, w=1.55))

    # Concordia and the discordia intercepts, garnet and a straight isochron.
    g["twConcordia"] = together(stroke(3, 2.3, 3.3, 9, 4.1, 14.5, 5.7, 17.6,
        8.7, 19.6, 14.4, 20.7, 21.7, 21), stroke(3.2, 5.5, 18.5, 20.8),
        dot(3.2, 5.5, 2.2), dot(18.5, 20.8, 2.2))
    g["luhfIsochron"] = together(stroke(3, 5, 7.5, 2.4, 12, 5, 12, 10, 7.5, 12.6, 3, 10, 3, 5),
        stroke(3, 21.5, 21.5, 8.5), dot(8.5, 17.6, 2), dot(17.8, 11.1, 2))
    g["reciprocalVolume"] = together(stroke(12, 4.7, 18.6, 12, 12, 19.3, 5.4, 12, 12, 4.7),
        stroke(5.4, 12, 18.6, 12), stroke(12, 4.7, 12, 19.3),
        *(dot(x, y, 1.8) for x in (4, 20) for y in (4, 20)))
    g["spectralVolume"] = together(stroke(3, 6.5, 12, 2.5, 21, 6.5, 12, 10.5, 3, 6.5),
        stroke(3, 6.5, 3, 15.5), stroke(21, 6.5, 21, 15.5),
        stroke(2, 20.4, 6, 20.4, 9, 13.2, 12, 20.4, 15.5, 15.5, 18, 20.4, 22, 20.4))
    g["phosphorescence"] = together(diamond(10, 8.5, 8),
        *(stroke(x, 21, x, y, w=2.2) for x, y in [(4, 16), (9.3, 19), (14.6, 15), (20, 10.5)]))
    g["elementScreen"] = together(*(dot(x, 4, 1.8) for x in (5, 12, 19)),
        stroke(3, 9, 21, 9, 14, 15.5, 14, 20, 10, 22, 10, 15.5, 3, 9))

    # Six U components, a tilted ellipsoid and six projected ligand positions.
    g["adpTable"] = together(stroke(2.2, 4, 2.2, 16.5, 3, 18.8, 5.3, 20,
        7.6, 18.8, 8.4, 16.5, 8.4, 4, w=1.9), grid(12.6, 4, 9.2, 16, 2, 3, w=1.5))
    g["adpEllipsoids"] = together(oval(12, 12, 10, 5.6, -40),
        oval(12, 12, 3.2, 5.6, -40, 1.55), stroke(5.6, 4.4, 8.4, 7.7),
        stroke(15.6, 16.3, 18.4, 19.6), dot(5.6, 4.4, 2), dot(18.4, 19.6, 2))
    shell = [(12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5)]
    g["coordinationIvton"] = together(stroke(*[p for xy in [*shell, shell[0]] for p in xy], w=1.7),
        dot(12, 12, 2.6), *(dot(x, y, 1.95) for x, y in shell))

    # Fitted diffraction peaks and residuals, local component installation.
    g["gsasRefine"] = together(stroke(2.4, 13.7, 12.5, 13.7),
        stroke(3.8, 13.7, 3.8, 9), stroke(8, 13.7, 8, 2.5), stroke(12.1, 13.7, 12.1, 10.5),
        tick(18.7, 7.5), stroke(2.3, 19.4, 6, 19.4, 8, 17.7, 10.5, 21.5, 14, 18, 17, 19.4, 21.7, 19.4))
    g["components"] = together(stroke(3, 10.5, 3, 17, 12, 21.5, 21, 17, 21, 10.5, 12, 15, 3, 10.5),
        stroke(3, 10.5, 5.8, 9), stroke(21, 10.5, 18.2, 9), stroke(12, 15, 12, 21.5),
        stroke(12, 2, 12, 10.2, w=2), stroke(8.6, 6.9, 12, 10.2, 15.4, 6.9, w=2))
    return g


# Purpose-drawn compact capitals. They stay legible as format badges at
# toolbar sizes without embedding a second text font in the symbol asset.
CAPS = {
    "A": [(0, 6, 0, 2, 1.5, 0, 3, 2, 3, 6), (0, 3, 3, 3)],
    "C": [(3, 0, 1, 0, 0, 1, 0, 5, 1, 6, 3, 6)],
    "D": [(0, 0, 2, 0, 3, 1, 3, 5, 2, 6, 0, 6, 0, 0)],
    "F": [(3, 0, 0, 0, 0, 6), (0, 3, 2.5, 3)],
    "G": [(3, 0, 1, 0, 0, 1, 0, 5, 1, 6, 3, 6, 3, 3, 1.8, 3)],
    "I": [(0, 0, 3, 0), (1.5, 0, 1.5, 6), (0, 6, 3, 6)],
    "J": [(0, 0, 3, 0, 3, 5, 2, 6, 1, 6, 0, 5)],
    "L": [(0, 0, 0, 6, 3, 6)],
    "N": [(0, 6, 0, 0, 3, 6, 3, 0)],
    "O": [(0, 1, 1, 0, 2, 0, 3, 1, 3, 5, 2, 6, 1, 6, 0, 5, 0, 1)],
    "P": [(0, 6, 0, 0, 2, 0, 3, 1, 3, 2, 2, 3, 0, 3)],
    "S": [(3, 0, 1, 0, 0, 1, 0, 2, 3, 4, 3, 5, 2, 6, 0, 6)],
    "U": [(0, 0, 0, 5, 1, 6, 2, 6, 3, 5, 3, 0)],
    "V": [(0, 0, 1.5, 6, 3, 0)],
    "W": [(0, 0, 0, 6, 1.5, 3, 3, 6, 3, 0)],
    "X": [(0, 0, 3, 6), (0, 6, 3, 0)],
}


def capitals(label):
    scale = 1.04 if len(label) == 4 else 1.22
    start = 12 - (5.45*(len(label)-1)+3)*scale/2
    return together(*(stroke(*[u*scale+start+i*5.45*scale if j%2 == 0
                               else 10+u*1.34 for j, u in enumerate(path)],
                             w=1.58 if len(label) == 4 else 1.74)
                      for i, ch in enumerate(label) for path in CAPS[ch]))


def format_marks():
    marks = {}
    fold = stroke(5, 6.5, 5, 2.3, 15, 2.3, 19, 6.5, 15, 6.5, 15, 2.3, w=1.6)
    for key in ("jws", "jdx", "opus", "spc", "cif", "png", "svg", "csv", "xlsx",
                "peakCsv", "resultCsv"):
        tag = {
            "peakCsv": stroke(3, 7, 8, 7, 11, 2, 14, 7, 17, 4, 21, 7),
            "resultCsv": tick(12, 4.5),
        }.get(key, fold)
        word = "CSV" if key.endswith("Csv") else key.upper()
        marks[key] = together(tag, capitals(word), stroke(5, 21.5, 19, 21.5, w=1.6))
    return marks


def glyph(image):
    pen = TTGlyphPen(None)
    if image is not None:
        # Union first to avoid antialiasing seams and overlapping contours
        # after Flutter's release subsetter. Match TrueType winding.
        shape = set_precision(image, 1/50)
        assert shape.is_valid and not shape.is_empty and box(0, 0, 24, 24).covers(shape)
        for region in [shape] if shape.geom_type == "Polygon" else shape.geoms:
            region = orient(region, sign=1.0)
            for contour in [region.exterior, *region.interiors]:
                points = [(round(50*x), 1000-round(50*y)) for x, y in contour.coords[:-1]]
                pen.moveTo(points[0])
                for p in points[1:]:
                    pen.lineTo(p)
                pen.closePath()
    return pen.glyph()


def main():
    art = scientific_icons()
    assert sorted(art) == sorted(ORDER)
    fb = FontBuilder(1200, isTTF=True)
    fb.setupGlyphOrder([".notdef", *ORDER])
    fb.setupCharacterMap({0xe000+i: name for i, name in enumerate(ORDER)})
    table = {".notdef": glyph(None)}
    for name in ORDER:
        table[name] = glyph(art[name])
    fb.setupGlyf(table)
    fb.setupHorizontalMetrics({name: (1200, getattr(g, "xMin", 0)) for name, g in table.items()})
    fb.setupHorizontalHeader(ascent=1000, descent=-200)
    fb.setupNameTable({"familyName": "Crystal Science", "styleName": "Regular",
                       "uniqueFontIdentifier": "Crystal Science Regular 1.2",
                       "fullName": "Crystal Science", "psName": "CrystalScience-Regular",
                       "version": "Version 1.2", "copyright": "Crystal Data Toolkit contributors"})
    fb.setupOS2(sTypoAscender=1000, sTypoDescender=-200, usWinAscent=1000,
                usWinDescent=200, fsType=0)
    fb.setupPost()
    fb.setupMaxp()
    fb.font["head"].created = fb.font["head"].modified = 3786912000
    fb.font.recalcTimestamp = False
    fb.save(ROOT / "assets/fonts/CrystalScience.ttf")


if __name__ == "__main__":
    main()
