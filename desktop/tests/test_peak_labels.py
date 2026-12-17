from copy import deepcopy
import unittest
from unittest.mock import patch

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.text import Text

from workbench import publication


class PeakLabels(unittest.TestCase):
    def render(self, rows, reverse=False, width=6, height=4):
        data = dict(rows=rows,series=[dict(label="s",x=[0,2,5,8,10],y=[0,2,1,5,0])])
        snapshot = deepcopy(data)
        fig = Figure(figsize=(width,height))
        FigureCanvasAgg(fig)
        publication.render(data,[],[],publication.style(dict(reverse=reverse,legend=False)),target=fig)
        boxes = {}
        original = Text.draw
        def capture(text, renderer):
            label = text.get_text()
            if label.startswith("P"):
                boxes[label] = text.get_window_extent(renderer).frozen()
            return original(text,renderer)
        with patch.object(Text,"draw",capture):
            fig.canvas.draw()
        self.assertEqual(snapshot,data)
        axis = fig.axes[0]
        for label,rect in boxes.items():
            self.assertTrue(axis.bbox.contains(rect.x0,rect.y0))
            self.assertTrue(axis.bbox.contains(rect.x1,rect.y1))
            self.assertGreater(rect.y0,axis.transData.transform((0,5))[1])
            for other,box in boxes.items():
                if label!=other:
                    self.assertFalse(rect.overlaps(box))
        return boxes

    def test_descending_centers_and_reversal(self):
        rows = [dict(peak_id=f"P{i}",center=x) for i,x in enumerate([9,8,6,5,4,2,1])]
        for reverse in (True,False):
            boxes = self.render(rows,reverse)
            self.assertEqual(set(boxes),{r["peak_id"] for r in rows})
            self.assertEqual(boxes["P0"].x0 < boxes["P6"].x0,reverse)

    def test_density_and_panel_size(self):
        rows = [dict(peak_id=f"P{i}",x=x) for i,x in enumerate([8,5,5.01,5.02,5.03,1])]
        normal = self.render(rows)
        self.assertGreaterEqual(len(normal),4)
        self.assertLess(len(normal),6)
        self.assertEqual(set(normal),set(self.render(rows[::-1],True)))
        small = self.render(rows,width=2.8,height=1.6)
        self.assertIn("P0",small)
        self.assertIn("P5",small)
        self.assertLessEqual(len(small),len(normal))
