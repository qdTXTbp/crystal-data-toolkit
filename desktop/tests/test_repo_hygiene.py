# -*- coding: utf-8 -*-
"""仓库卫生检查：PowerShell 脚本必须带 UTF-8 BOM。

原因（实测踩过两次）：Windows PowerShell 5.1 读**无 BOM** 的 UTF-8 文件时按 GBK 解码，
中文注释里的字节被解成乱码，引号/括号对不上，整个脚本报
"Missing closing '}'"，而且看不出是编码问题。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def check(label, cond, extra=""):
    if cond:
        print("[OK]   " + label)
    else:
        print("[FAIL] " + label + ("  " + str(extra) if extra else ""))
        fails.append(label)


def main():
    ps1 = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "build", "_attic",
                                                "dist_app", "dist_server",
                                                "build_server", "_out_deploy")]
        for name in files:
            if name.lower().endswith((".ps1", ".psm1")):
                ps1.append(os.path.join(base, name))

    check("仓库里有 PowerShell 脚本（%d 个）" % len(ps1), len(ps1) >= 1)
    for p in ps1:
        raw = open(p, "rb").read(3)
        rel = os.path.relpath(p, ROOT)
        check("BOM: " + rel, raw == b"\xef\xbb\xbf", raw)

    print()
    if fails:
        print("TOTAL FAIL=%d" % len(fails))
        return 1
    print("TOTAL FAIL=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
