# -*- coding: utf-8 -*-
"""Retired desktop-only publisher. Keep the path for old developer shortcuts."""


def main():
    raise SystemExit(
        "已停用旧版发布脚本。旧脚本只包含桌面子目录，可能覆盖仓库中的其他源码。"
        "请从仓库根目录同步已复核的 Git 提交。Windows 候选包由 "
        "desktop/packaging/build_windows.py 生成并由 verify_candidate.py 核验。"
    )


if __name__ == "__main__":
    main()
