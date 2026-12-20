# JASCO 二代文件实测验证

2026-12-20 在 Windows、Python 3.15 下验证 SPECMAN 和 SPECIRM 两种平面文件。这两种容器均以 `L~S ` 开头。采用 [JASCOFiles.jl 固定版本的公开数据](https://github.com/garrekstemo/JASCOFiles.jl/tree/a4083de88aae576099f67ef8d0e864a0501b59bc/test/data)及[配套断言](https://github.com/garrekstemo/JASCOFiles.jl/blob/a4083de88aae576099f67ef8d0e864a0501b59bc/test/runtests.jl#L403-L463)。[格式记录](https://github.com/openreadout/openreadout/blob/main/docs/provenance/jasco-jws.md)列出文件头字段及各仪器模式。早期复合文档见 [JWS 实测验证](JWS实测验证.md)。

## 核对结果

| 原件 | 仪器和信号 | 原始坐标与点数 | 验证结果 |
|---|---|---|---|
| ftir_test.jws | FT/IR-4600typeA 吸光度 | 999.9101 → 7000.335 cm⁻¹，12,447 点 | 通过，首点约 0.0188 |
| uvvis_abs.jws | V-730 吸光度，SPECMAN | 700 → 400 nm，61 点 | 通过，和文本逐点对照 |
| uvvis_abs.jrs | V-730 吸光度，SPECIRM | 700 → 400 nm，61 点 | 通过，与上行横纵坐标完全一致 |
| uvvis_trans.jws | V-730 透过率 | 700 → 400 nm，61 点 | 通过，所有原始读数大于 90 |
| uvvis_sb_ref.jws | V-730 参考强度，代码 9 | 700 → 600 nm，21 点 | 通过，保留代码和原强度 |
| uvvis_sb_sample.jws | V-730 样品强度，代码 10 | 700 → 600 nm，21 点 | 通过，保留代码和原强度 |
| uvvis_refl.jws | V-730 反射率 | 700 → 400 nm，11 点，声明步长 −5 nm | 按预期拒绝，提示步长和坐标冲突 |

最后一份原件若按首点 700 nm 和步长 −5 nm 排列，11 点会止于 650 nm。未推断应当修改哪个字段，未生成样品。这份文件只验证异常拦截，尚未验证一致网格的实测反射率数据。

## 每项证据能说明什么

- **同次测量的三种导出**。上游明确将两种 V-730 吸光度容器与 `uvvis_abs.txt` 配对。保留 700 nm 处的负吸光度，首点约 −6.388 × 10⁻⁵。两份二进制数据分别与原厂文本的 61 个波长完全一致，吸光度最大绝对差均约 3.56243 × 10⁻¹⁰。逐点容差取 10⁻⁶ 与相对容差 10⁻⁴ 中较大者。
- **原件与导出的一致性**。对六份有效文件共 12,672 个点，独立读取原始首末坐标、点数与文件末尾的单精度信号。项目分析视图按升序排列，降序谱同步翻转强度。ZIP 中的 CSV 按原方向输出，核对通道代码、仪器型号、源摘要与成员摘要。JCAMP-DX 重读校验物理量、单位、横轴和信号。强度逐点一致，横轴绝对差小于 10⁻⁹ 个原始轴单位。
- **适用边界**。FT/IR-4600typeA 吸光度和 V-730 透过率另与上游公开断言核对。未把同名红外 CSV 当作配套真值。参考与样品单通道只核对数据及代码保留。此处未验证仪器控制、厂商处理方法或定量模型。

## 离线复现

从文首固定版本下载表中七份原件和 `uvvis_abs.txt`，在同一目录保留原始文件名及字节。建议使用原始 Git blob，避免文本编码或行尾变换。在 `F:\new tool\desktop` 下运行[独立脚本](../tests/verify_jasco_modern.py)，将参数替换为实际目录。

```powershell
python3.15 -B tests/verify_jasco_modern.py "flutter_ui/build/jasco-reference"
```

脚本中固定八份原始文件的 SHA-256。核对摘要后在临时样品库导入，完成后检查输入未变并自动清理临时库。脚本不联网，公开样例不随本项目分发。
