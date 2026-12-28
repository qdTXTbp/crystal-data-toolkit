"""Lay out calibrated image annotations at the final raster or vector scale."""
from __future__ import annotations

import math


def place_image_labels(ax, labels, scale_text, length):
    """Keep the original points fixed. Only labels and callout leaders move."""
    from matplotlib.artist import Artist
    from matplotlib.transforms import Bbox, IdentityTransform
    from matplotlib.lines import Line2D
    import matplotlib.patheffects as effects

    # Reserve room for a label's background and an extra gap between labels.
    scale_text.set_in_layout(False)
    for i, (text, kind) in enumerate(labels):
        text.set_in_layout(False)
        text.set_gid(f"layer-label-{i+1}")
        text.set_zorder(155)
        line = Line2D([], [], color="#293443", lw=.58, zorder=154, transform=IdentityTransform())
        line.set_path_effects([effects.Stroke(linewidth=1.65, foreground="white"), effects.Normal()])
        line.set_in_layout(False)
        ax.add_line(line)
        labels[i] = (text, kind, line)

    class LabelLayout(Artist):
        def draw(self, renderer):
            unit = renderer.points_to_pixels(1.)
            frame = ax.get_window_extent(renderer).padded(-.7 * unit)
            sx, sy = ax.transData.transform(scale_text.xy)
            ex = ax.transData.transform((scale_text.xy[0] + length, scale_text.xy[1]))[0]
            margin = 1.6 * unit
            sw, sh = scale_text.get_window_extent(renderer).size
            left = min(max(sx, frame.x0 + margin), frame.x1 - sw - margin)
            if left < frame.x0 or sy + sh + 3 * unit > frame.y1:
                raise ValueError("比例尺放不下，请增大版宽或调整取景框的长宽比。")
            scale_text.set_position(((left-sx)/unit, 3))
            used = [Bbox.from_extents(min(left,sx), sy-2*unit, max(ex,left+sw), sy+3*unit+sh).padded(margin)]
            anchors = []
            sizes = []
            for i,(text,kind,line) in enumerate(labels):
                x,y = ax.transData.transform(text.xy)
                radius = (4.5 if kind == "spot" else 2.1)*unit
                anchors.append(Bbox.from_bounds(x-radius, y-radius, 2*radius, 2*radius))
                width,height = text.get_window_extent(renderer).size
                sizes.append((width,height,i))

            # Resolve long captions first, then put short axis symbols in gaps.
            for width,height,i in sorted(sizes, key=lambda v: -v[0]*v[1]):
                text, kind, line = labels[i]
                x,y = ax.transData.transform(text.xy)
                space = (6.4 if kind == "spot" else 4.0) * unit
                l,r = frame.x0+margin, frame.x1-margin-width
                b,t = frame.y0+margin, frame.y1-margin-height
                if l > r or b > t:
                    raise ValueError("标注超出图面，请缩短标注、增大版宽或调整取景框。")

                def candidates():
                    # Start just outside each side or corner. When multiple
                    # anchors coincide, continue in rings with a short leader.
                    for rank in range(min(len(used)+3, 28)):
                        gap = space + rank * (height+2*margin)*.72
                        for u,v in ((1,1), (-1,1), (1,-1), (-1,-1), (0,1), (0,-1), (1,0), (-1,0)):
                            xx = x - width/2 + u*(width/2+gap)
                            yy = y - height/2 + v*(height/2+gap)
                            yield min(r,max(l,xx)), min(t,max(b,yy))
                    # Dense annotations near an edge can occupy all quadrants.
                    for row in range(1 + int((t-b)/(height+2*margin))):
                        for col in range(1 + int((r-l)/(width+2*margin))):
                            yield l+col*(width+2*margin+.1*unit), t-row*(height+2*margin+.1*unit)

                best = None
                seen = set()
                for xx, yy in candidates():
                    if (xx,yy) in seen or xx>r or yy<b:
                        continue
                    seen.add((xx,yy))
                    box = Bbox.from_bounds(xx,yy,width,height).padded(margin)
                    if any(box.overlaps(other) for other in used):
                        continue
                    if any(box.overlaps(other) for other in anchors):
                        continue
                    cx = min(xx+width,max(xx,x))
                    cy = min(yy+height,max(yy,y))
                    distance = math.hypot(cx-x,cy-y)
                    if best is None or distance < best[0]:
                        best = distance,box,xx,yy,cx,cy
                    if distance <= 1.43*space:
                        break
                if best is None:
                    raise ValueError("图内标注过密，请缩短标注、减少本版图层或增大版宽。")
                distance, box, xx, yy, cx, cy = best
                used.append(box)
                text.set_position(((xx-x)/unit,(yy-y)/unit))
                if distance > 1.5*space:
                    f = (4.5*unit if kind=="spot" else unit) / distance
                    line.set_data([x+f*(cx-x),cx],[y+f*(cy-y),cy])
                else:
                    line.set_data([],[])

    layout = LabelLayout()
    layout.set_in_layout(False)
    layout.set_zorder(149)
    ax.add_artist(layout)
