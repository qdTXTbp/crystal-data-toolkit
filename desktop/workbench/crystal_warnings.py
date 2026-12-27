"""Explain CIF reader diagnostics in results without changing parser codes."""


def messages(structure):
    """Keep the original codes separate from the text shown to the reader."""
    group = "".join(str(structure.get("sg_name") or "").lower().split())
    number = structure.get("it_number")
    codes = structure.get("warnings", [])
    notes = []
    for code in codes:
        if code == "no_symmetry":
            # P 1 is precisely the identity group. Other settings (including
            # contradictory symbols/numbers) must still prompt verification.
            if ((group == "p1" and number in (None, 1))
                    or (number == 1 and group in ("", "?", "."))):
                continue
            notes.append("未读取到有效对称操作，仅使用恒等操作。请核对空间群和位点是否完整。")
        elif code == "alt_setting":
            notes.append("使用了备选空间群设置，请核对晶轴和原点。")
        elif code.startswith("bad_symop:"):
            notes.append("已跳过无法解析的对称操作 " + code.split(":", 1)[1])
        else:
            notes.append(code)
    return notes


def fields(structure):
    return {"warnings": messages(structure), "cif_warning_codes": list(structure["warnings"])}
