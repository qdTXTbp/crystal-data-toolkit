"""Historical Powder CSV + pdCIF records must not need a local refinement engine."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from workbench import archive, gsas_refine, project_package
from workbench.figure_proof import Proof
from workbench.store import Projects

HERE = Path(__file__).resolve().parent


class ExchangeRecovery(TestCase):
    def test_older_external_result_can_be_republished_without_engine(self):
        with TemporaryDirectory(dir=HERE, prefix="gsas-external523-") as tmp:
            folder=Path(tmp)
            db=Projects(folder/"项目/projects.sqlite3")
            project=db.create("旧版精修谱复核")["id"]
            raw=("2theta,counts,sigma\n"+"".join(f"{20+i*.25},{100+i*i},{i+1}\n" for i in range(12))).encode()
            xrd=db.import_file(project,"raw.csv","xrd",raw,conditions={"wavelength_angstrom":1.5406})
            table=db.import_file(project,"powder.csv","table",(HERE/"gsas_powder.csv").read_bytes())
            model=db.import_file(project,"model.cif","gsas_cif",
                                 (HERE.parent/"docs/示例工程/GSAS-精修示意.cif").read_bytes())
            options=dict(confirmed=True,wavelength=1.5406,channel=0,table=table["id"],
                         refinement=model["id"],refinement_sha256=db.asset(project,model["id"])["sha256"],
                         refinement_block="demo_pwd_0",mass_unit="fraction",same_refinement=True)
            saved=db.calculate(project,xrd["id"],"gsas_profile",options)
            self.assertNotIn("record_sha256",saved["params"]["provenance"])
            info=project_package.preview(db,folder,project)
            package=project_package.export(db,folder,dict(project=project,review=info["review"],confirmed=True))
            backup=archive.backup(db,folder)
            with patch.object(gsas_refine,"run",side_effect=AssertionError("unexpected calculation")), \
                 patch.object(gsas_refine,"verify_archived",side_effect=AssertionError("wrong record type")):
                for module,source in ((archive,backup),(project_package,package)):
                    path=Path(module.restore(Path(source["path"]),folder/"副本")["path"])
                    target=Projects(path/"项目/projects.sqlite3")
                    self.assertEqual(target.result(project,saved["id"]),saved)
                    for kind in ("report","publication"):
                        request=dict(project=project,results=[saved["id"]],kind=kind,action="preview")
                        review=Proof.open(target,request).render(True)
                        self.assertEqual(review["assets"],3)
                        payload=Proof.open(target,dict(request,revision=review["revision"],action="save")).render(False)
                        if kind=="report":
                            self.assertIn("GSAS-II 精修谱复核",payload.decode())
                            self.assertIn(b"data:image/png;base64,",payload)
                        else:
                            with ZipFile(BytesIO(payload)) as result:
                                self.assertIn("单谱 Powder CSV",result.read("caption.txt").decode())
                                self.assertIn("外部精修 pdCIF",result.read("caption.txt").decode())
                                self.assertIn("gsas-sites.csv",result.namelist())
                                self.assertNotIn("gsas-refinement.json",result.namelist())
                                self.assertEqual(len(result.read("gsas-profile.csv").splitlines()),13)
