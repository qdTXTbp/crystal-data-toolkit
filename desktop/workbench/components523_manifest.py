"""Reviewed, immutable Windows x64 scripting kit. No remote or project-supplied manifest.

Keep this as a Python module so that PyInstaller includes precisely the reviewed values.
All sizes are in bytes. Codeload uses chunked transfer; its digest is pinned from the
project's existing GSAS-II reference run. See docs/专业组件-5.2.3.md for provenance.
"""
from typing import NamedTuple


class Package(NamedTuple):
    name: str
    kind: str
    url: str
    sha256: str
    size: int


COMMIT = "b6f4b9e4807523c0df467684d9475572ac571bdd"
VERSION = "v5.11.2 (5851)"
SOURCE = f"https://github.com/AdvancedPhotonSource/GSAS-II/tree/{COMMIT}"
LICENSE = f"https://github.com/AdvancedPhotonSource/GSAS-II/blob/{COMMIT}/LICENSE"
# The two reviewed revisions share the same scripting interface.
SCRIPT_SHA256 = "a10ccf1470344cbe0b9b48a8087b2c3d52284f3795f01b2917f326d03cc0179d"
VERSIONS = {
    "52aae6336196694d8f0f651bcf1a16337c003d1917e2925008128f77468fc6dd": VERSION,
    "0c6bd08cf45eebfea582ce9a0bf82dd5b6bc12447ec0b57d560bb9f64b2d17fc": "v5.12.0 (5852)",
}
PACKAGES = (
    Package("GSAS-II 5851", "source",
            f"https://codeload.github.com/AdvancedPhotonSource/GSAS-II/zip/{COMMIT}",
            "3332bbfa868659803570387ea425193b36750c3fc7de7d9a2a22a9032515c55f", 0),
    Package("GSAS-II Win64", "binary",
            "https://github.com/AdvancedPhotonSource/GSAS-II-buildtools/releases/download/"
            "v1.0.1/win_64_p3.12_n2.2.tgz",
            "d94d4ea1e63248cdfad0782173471ccf17925e72ab263d8b911e8e680dffe5e7", 2287661),
    Package("CPython 3.12.16", "python",
            "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
            "cpython-3.12.16%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz",
            "51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da", 22404750),
    Package("contourpy 1.4.0", "wheel",
            "https://files.pythonhosted.org/packages/50/a9/dab08786bb4d77ef9a046b3c1be923be4e73c5d07d91f5a54e8ea9b09e41/"
            "contourpy-1.4.0-cp312-cp312-win_amd64.whl",
            "6e697d94e69f499ff6bebb899cae97a58d5d14f0e1fe9568b43a0248d2f9af8c", 234083),
    Package("cycler 0.12.1", "wheel",
            "https://files.pythonhosted.org/packages/e7/05/c19819d5e3d95294a6f5947fb9b9629efb316b96de511b418c53d245aae6/"
            "cycler-0.12.1-py3-none-any.whl",
            "85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30", 8321),
    Package("fonttools 4.69.1", "wheel",
            "https://files.pythonhosted.org/packages/37/a4/c64ac8a6259a43b00e1690898d25df897cc6ccdd61b3336c49048ed7e5bc/"
            "fonttools-4.69.1-cp312-cp312-win_amd64.whl",
            "fc373eed76df520e33cdc37709f0e86c2b519a54faa0e84e7d9f772ce88d063a", 2969315),
    Package("kiwisolver 1.5.1", "wheel",
            "https://files.pythonhosted.org/packages/6e/7c/7b210498f9f92e1cd7855f260fa69ef056881087b199ee20c208f0e4189a/"
            "kiwisolver-1.5.1-cp312-cp312-win_amd64.whl",
            "06a6917674de9e0fe3f66f5430787f59a9f2ddb64af9b714eaec547e29ef5c19", 70748),
    Package("matplotlib 3.11.2", "wheel",
            "https://files.pythonhosted.org/packages/04/93/0d239bde12b308262265c2d98909b2f0ecad2b5deeae96241642e822e9c7/"
            "matplotlib-3.11.2-cp312-cp312-win_amd64.whl",
            "c5c1c68ee401fc98271263410f0e5ce88285abacf7627132914e8adf3d70ff43", 9349409),
    Package("numpy 2.2.6", "wheel",
            "https://files.pythonhosted.org/packages/36/fa/8c9210162ca1b88529ab76b41ba02d433fd54fecaf6feb70ef9f124683f1/"
            "numpy-2.2.6-cp312-cp312-win_amd64.whl",
            "c1f9540be57940698ed329904db803cf7a402f3fc200bfe599334c9bd84a40b2", 12614190),
    Package("packaging 26.4", "wheel",
            "https://files.pythonhosted.org/packages/ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/"
            "packaging-26.4-py3-none-any.whl",
            "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2", 140049),
    Package("pillow 13.0.0", "wheel",
            "https://files.pythonhosted.org/packages/ff/cd/73a79ecdc822076002eb24b5e1e4a530b0bb5310fcb6d239abbec877110b/"
            "pillow-13.0.0-cp312-cp312-win_amd64.whl",
            "ff3fe9eb621fbb9db4c4be33ab946f6bac5f98ab50ca8d3260503653656c961b", 7272166),
    Package("ply 3.11", "wheel",
            "https://files.pythonhosted.org/packages/a3/58/35da89ee790598a0700ea49b2a66594140f44dec458c07e8e3d4979137fc/"
            "ply-3.11-py2.py3-none-any.whl",
            "096f9b8350b65ebd2fd1346b12452efe5b9607f7482813ffca50c22722a807ce", 49567),
    Package("prettytable 3.19.0", "wheel",
            "https://files.pythonhosted.org/packages/b8/d0/2d400c99b00d83b6aa7a1e595f1ad48fc62e888d5848e9ecbc70622cf067/"
            "prettytable-3.19.0-py3-none-any.whl",
            "66d0eaf75f21198e92ce09e59a12c140be76c78b8a89252e7e87ac8994f96383", 37554),
    Package("PyCifRW 5.0.1", "wheel",
            "https://files.pythonhosted.org/packages/28/55/5733807f4af131ea6194309ac0f43eb5b05463c676d036ef948f3143c1f2/"
            "pycifrw-5.0.1-cp312-cp312-win_amd64.whl",
            "9d2939cce3bded805f02beda5a6aea62eb95951d59a1b99d73aa3463052fe4fe", 184706),
    Package("pyparsing 3.3.4", "wheel",
            "https://files.pythonhosted.org/packages/ec/8b/ce4d6756098c77d74e9a6d7c9c3f705d72c66f9e05f4af7a0305c6a2dbb3/"
            "pyparsing-3.3.4-py3-none-any.whl",
            "908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac", 124815),
    Package("python-dateutil 4.0.0", "wheel",
            "https://files.pythonhosted.org/packages/2f/a9/52b89563d154433d79b51ed1eb4842bf7334cb2696891a7fe135618853d7/"
            "python_dateutil-4.0.0-py3-none-any.whl",
            "a5e246f79eb80475e691bf93862cead98decd8a498cf53ba0516fcdc0f50dc1c", 92853),
    Package("scipy 1.18.1", "wheel",
            "https://files.pythonhosted.org/packages/39/e7/979fd14e75008623df31ba70d6bb144700f68feadcea042021c06a05bf82/"
            "scipy-1.18.1-cp312-cp312-win_amd64.whl",
            "5e4d44984abc0020154ea81b247adeddcc3ac5527b975ff798bd1ba0adc513c2", 36658278),
    Package("tzdata 2026.6", "wheel",
            "https://files.pythonhosted.org/packages/0a/66/9a06c2227fedfd4919f0eaaa8b94377d9730882a7e4f95823c9a331ab5e1/"
            "tzdata-2026.6-py2.py3-none-any.whl",
            "0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec", 348210),
    Package("wcwidth 0.9.6", "wheel",
            "https://files.pythonhosted.org/packages/d0/fa/11b9b721d6e4026b4552b5f344e1c115b08684bfb42824d790c060434799/"
            "wcwidth-0.9.6-py3-none-any.whl",
            "a1e564ff7fc57c735e8d798048c2be7ccad6f6e8caa5e2e44979ec56b98aa85c", 329650),
)

# License identifiers describe the pinned project release. Vendored native
# libraries can have additional terms, retained with their installed files.
_WHEEL_LICENSES = {
    "contourpy 1.4.0": "BSD-3-Clause",
    "cycler 0.12.1": "BSD",
    "fonttools 4.69.1": "MIT",
    "kiwisolver 1.5.1": "BSD",
    "matplotlib 3.11.2": "Matplotlib License",
    "numpy 2.2.6": "BSD · 含第三方库许可",
    "packaging 26.4": "Apache-2.0 OR BSD-2-Clause",
    "pillow 13.0.0": "MIT-CMU",
    "ply 3.11": "BSD",
    "prettytable 3.19.0": "BSD-3-Clause",
    "PyCifRW 5.0.1": "Python 2.0",
    "pyparsing 3.3.4": "MIT",
    "python-dateutil 4.0.0": "BSD-3-Clause",
    "scipy 1.18.1": "BSD · 含第三方库许可",
    "tzdata 2026.6": "Apache-2.0",
    "wcwidth 0.9.6": "MIT",
}
GSAS_TERMS = "GSAS-II Open Source License · 含第三方许可"
_BUILDTOOLS = "https://github.com/AdvancedPhotonSource/GSAS-II-buildtools"
_PYTHON = "https://github.com/astral-sh/python-build-standalone/releases/tag/20261215"


def _source(item):
    if item.kind == "source":
        url, license_name, terms = SOURCE, GSAS_TERMS, LICENSE
    elif item.kind == "binary":
        url = _BUILDTOOLS + "/releases/tag/v1.0.1"
        license_name, terms = GSAS_TERMS, _BUILDTOOLS + "/blob/main/LICENSE"
    elif item.kind == "python":
        url, license_name = _PYTHON, "PSF · 含第三方库许可"
        terms = "https://docs.python.org/3.12/license.html"
    else:
        url = "https://pypi.org/project/"+item.name.replace(" ", "/")+"/"
        license_name = _WHEEL_LICENSES.get(item.name, "上游发行许可")
        terms = url
    return dict(name=item.name, url=url, license=terms, license_url=terms, license_name=license_name,
                kind=item.kind, sha256=item.sha256, bytes=item.size or None)


def sources():
    return [_source(item) for item in PACKAGES]
