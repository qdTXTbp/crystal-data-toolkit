"""Use numbered, independent images. Never associate by row order or file name."""
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from test_research523 import ResearchTest
from workbench import gemology, publication, research


class ObservationFigures(ResearchTest):
    def photo(self, index, point="A", size=(380,240)):
        path = Path(self.folder)/f"image-{index}.png"
        Image.new("RGB", size, (index*20, 80, 96)).save(path)
        return self.asset(f"gem-{index}.json",gemology.snapshot({"测点":point}, path),"gem")

    def setUp(self):
        super().setUp()
        from tempfile import TemporaryDirectory
        folder = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.a, self.b, self.c = self.photo(2),self.photo(1),self.photo(3,"B")

    def test_pearls(self):
        source = self.asset("T.csv","编号,测点,位置\nP02,B,背\nP01,A,侧\n".encode())
        fields = research.route(self.db,dict(asset=source,project=self.project,operation="pearl_images",action="fields"))
        self.assertEqual(len(fields["photos"]),3)
        pairs = [dict(key=["P01","A"],slot="ct",asset=self.a),
                 dict(key=["P02","B"],slot="xray",asset=self.c),
                 dict(key=["P01","A"],slot="xray",asset=self.b)]
        p=dict(sample="编号",point="测点",position="位置",pairs=pairs)
        result = self.proof(source,"pearl_images",p)
        first,second=result["data"]["rows"]
        self.assertEqual([first["X 射线"],first["微米 CT"],second["X 射线"],second["微米 CT"]],
                         ["image-3.png","缺图","image-1.png","image-2.png"])
        self.assertIn("P02",result["data"]["warnings"][0])
        self.assertFalse(first["微米 CT SHA-256"])
        with ZipFile(BytesIO(publication.build(result, "珍珠", {"width":85}))) as z:
            self.assertIn("image-3.png",z.read("table.csv").decode("utf-8-sig"))
            self.assertIn("P02",z.read("caption.txt").decode())
        for bad in (pairs+[pairs[0]], [dict(pairs[1],asset=self.a)], [pairs[0],dict(pairs[2],asset=self.a)],
                    [dict(pairs[0],key=["P03","A"])], []):
            with self.assertRaises(ValueError):
                self.db.calculate(self.project,source,"pearl_images",dict(p,pairs=bad))
        duplicate=self.asset("duplicate.csv","编号,测点,位置\nP01,A,背\nP01,A,侧\n".encode())
        with self.assertRaisesRegex(ValueError,"重复"):
            self.db.calculate(self.project,duplicate,"pearl_images",p)
        self.assertEqual(len(self.db.overview(self.project)["results"]),1)

    def test_id_modality_and_sensor_pixels(self):
        from base64 import b64decode
        from workbench.spectrum_output import desktop_view
        path = Path(self.folder)/"P02-xray.png"
        image = Image.new("RGB", (4671,124), (11,100,250))
        image.putpixel((4250,57), (30,43,14))
        exif = image.getexif()
        exif[0x013B] = "private tag"
        image.save(path, exif=exif)
        target = self.asset("P02-x.json",gemology.snapshot(
            {"样品编号":"P02","测点":"A","影像类别":"X 射线"}, path), "gem")
        table = self.asset("rows.csv","编号,测点,位置\nP01,A,背\nP02,A,侧\n".encode())
        info = research.route(self.db, dict(asset=table, project=self.project,
            action="fields", operation="pearl_images"))
        saved = next(p for p in info["photos"] if p["id"] == target)
        self.assertEqual((saved["sample"],saved["point"],saved["modality"]), ("P02","A","X 射线"))
        for specimen, mode in [("P01","xray"),("P02","ct")]:
            with self.assertRaisesRegex(ValueError, "编号|归档影像"):
                self.db.calculate(self.project,table,"pearl_images",dict(sample="编号",point="测点",
                    position="位置",pairs=[dict(key=[specimen,"A"],slot=mode,asset=target)]))
        data = self.db.calculate(self.project,target,"micro_insets",dict(layers=[
            dict(type="frame",points=[[4214.5,35.5],[4277.6,107.2]],label="小晶体")]))
        self.assertNotIn("sketch",desktop_view(data)["data"])
        with Image.open(BytesIO(b64decode(data["data"]["sketch"]["source"]["image"]))) as recovered:
            self.assertEqual(recovered.size, (4671,124))
            self.assertFalse(recovered.getexif())
            self.assertEqual(recovered.getpixel((4250,57)),(30,43,14))

    def test_color(self):
        source=self.asset("颜色配对.csv")
        params=dict(sample="编号", point="测点",illuminant="D65",observer="2",matched=True,
                    pairs=[dict(key=["P01","B"],slot="photo",asset=self.c),
                           dict(key=["P03","A"],slot="photo",asset=self.a)],
                    **{p+k:label+k+"*" for k in "Lab" for p,label in [("a_","仪器"),("b_","视觉")]})
        result=self.proof(source,"lab_pairs",params)
        self.assertEqual([r["ΔE*ab"] for r in result["data"]["rows"]], [3]*8)
        self.assertEqual([r["样照"] for r in result["data"]["rows"]], ["image-2.png","image-3.png"]+["缺图"]*6)
        with self.assertRaisesRegex(ValueError,"光源"):
            self.db.calculate(self.project,source,"lab_pairs",dict(params,matched=False))

    def test_spot_and_pointer_without_fake_measurements(self):
        layers = [dict(type="spot",points=[[110.5,80.1]],label="P11"),
                  dict(type="pointer",points=[[80,140],[128,90]])]
        result = self.proof(self.a,"micro_insets",dict(layers=layers))
        self.assertEqual([r["类型"] for r in result["data"]["rows"]],["测点","指示箭头"])
        self.assertIn("直径", result["data"]["warnings"][-1])
        with self.assertRaises(ValueError):
            self.db.calculate(self.project,self.a,"micro_insets",dict(layers=[
                dict(type="spot",points=[[900,10]])]))

    def test_actual_font_bounds_for_coincident_labels_and_scale(self):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from workbench.research_images import draw_annotation
        import matplotlib as mpl
        with mpl.rc_context(publication.print_settings(publication.style({}))):
            self._assert_captions(Figure, FigureCanvasAgg, draw_annotation)

    def _assert_captions(self, Figure, FigureCanvasAgg, draw_annotation):
        source = self.photo(4, size=(1280,720))
        layers = [
            dict(type="frame",points=[[964,242],[1210,474]],label="附晶"),
            dict(type="band",points=[[685,106],[532,585]],label="条带"),
            dict(type="axis",points=[[792,506],[885,185]],label="c"),
            dict(type="face",points=[[684,102],[840,102]],label="(001)"),
            dict(type="spot",points=[[77,658]],label="P1")]
        outcome=self.proof(source,"micro_insets",dict(layers=layers,scale=.45))
        for width in (70,180):
            cfg={"font":8,"width":width,"mono":False}
            fig=Figure(figsize=(width/25.4,150/25.4),layout="constrained",dpi=150)
            canvas=FigureCanvasAgg(fig)
            draw_annotation(fig,outcome["data"],cfg)
            canvas.draw()
            axes=fig.axes[0]
            labels=[artist for artist in axes.texts if artist.get_text()]
            self.assertEqual(len(labels),6)
            occupied=[]
            for label in labels:
                box=label.get_window_extent(canvas.get_renderer()).padded(1)
                self.assertTrue(axes.bbox.contains(*box.min) and axes.bbox.contains(*box.max))
                self.assertFalse(any(prev.overlaps(box) for prev in occupied),label.get_text())
                occupied.append(box)
            fig.clear()

    def test_vector_layers_round_trip(self):
        target=self.photo(4,size=(3710,1180))
        hull=dict(type="outline",points=[[220,350],[1480,120],[1650,1000],[90,985]],label="主晶")
        hole=dict(type="hole",points=[[300,440],[500,500],[400,660]])
        frame=dict(type="frame",points=[[1710,1000],[70,65]],label="左")
        axis=dict(type="axis",points=[[1000,690],[1400,310]])
        attached=dict(type="attached",points=[[1620,800],[2060,580],[1720,1130]])
        layers=[hull,hole,attached,frame,axis]
        result=self.proof(target,"habit_sketch",dict(layers=layers,scale=.45))
        self.assertEqual(result["data"]["sketch"]["layers"][-1]["label"],"c")
        with ZipFile(BytesIO(publication.build(result,"示意",{"width":180}))) as z:
            doc=json.loads(z.read("annotation-layers.json"))
            self.assertEqual(doc["width"],3710)
            self.assertEqual(doc["scale"],.45)
            self.assertEqual(doc["layers"][1]["points"],hole["points"])
            self.assertNotIn("source",doc)
        saved=self.proof(target,"micro_insets",dict(layers=doc["layers"]))
        self.assertIn("像素",saved["data"]["warnings"][0])
        self.assertEqual(saved["data"]["sketch"]["layers"][3],frame)
        self.assertEqual(saved["data"]["sketch"]["layers"][-1]["points"],axis["points"])
        for bad in ([hole,hull], [hull,dict(hole,points=[[300,440],[100,60],[400,660]])],
                    [hull,dict(frame,points=[[1,1],[1,80]])],[hull,dict(axis,points=[[0,0],[100,1300]])]):
            with self.assertRaises(ValueError):
                self.db.calculate(self.project,target,"habit_sketch",dict(layers=bad))
        with self.assertRaisesRegex(ValueError,"取景框"):
            self.db.calculate(self.project,target,"micro_insets",dict(layers=[axis]))
