# JASCO 复合文档 JWS 实测验证

2026-12-20 在 Windows、Python 3.15 下，将两份公开 JWS 与原厂为同次测量导出的 CSV 逐点比较。[上游 JASCOFiles.jl 的核对程序](https://github.com/garrekstemo/JASCOFiles.jl/blob/a4083de88aae576099f67ef8d0e864a0501b59bc/test/runtests.jl#L570-L633)明确说明仪器、原件配对和误差限。[OpenReadout 来源记录](https://github.com/openreadout/openreadout/blob/main/docs/provenance/jasco-jws.md)亦列出了两组配对。测试数据不随本项目分发。

## 结果

| 仪器 | 信号 | 点数 | 最大横轴绝对差 / cm⁻¹ | 最大信号绝对差 |
|---|---|---:|---:|---:|
| NRS-5100 | 拉曼强度 | 1024 | 0.0000500 | 0.000499024 |
| FT/IR-4600typeA | 红外透过率 | 7573 | 0.000383822 | 0.000049976 |

按上游标准，拉曼和红外的横轴绝对差分别须小于 0.001 和 0.005 cm⁻¹。信号逐点容差取绝对容差与相对容差中的较大值，拉曼绝对容差为 0.01，红外为 0.000001，两者相对容差均为 0.0001。所有点均通过。透过率直接比对原始读数，未换算为吸光度或调整比例。

初次实测发现拉曼谱的 X-Data 被等距轴替代，最大偏差约 28.03445 cm⁻¹。修复后第 513 点与配对 CSV 的 1100.265 cm⁻¹ 一致到导出精度。拉曼信号按强度识别，红外按波数及透过率识别。新项目导入、原件摘要、原始通道、全点 CSV、交换包文件摘要以及 JCAMP-DX 逐点回读全部通过。拉曼 JCAMP-DX 保留逐点坐标，未按首末端等距化。

这两组实测覆盖指定文件结构和测量类型。未覆盖历史误读结果的自动更正，也未核实仪器在线控制或厂商定量方法。使用旧版读入过 NRS-5100 非等距数据时，应对照原厂表格复核既有峰位和积分，必要时重新导入并重新计算。

## 离线复现

从下列固定版本链接下载原始二进制字节，四份放到同一目录。CSV 须保留原始编码和换行，避免用表格软件另存。可按 Git blob 获取数据以避免文本转码。验证脚本先校验每个原件的 SHA-256，在临时样品库运行并自动清理。CSV 只读取测量类型、轴、信号、点数和数值表。

| 文件 | SHA-256 |
|---|---|
| [legacy_raman.jws](https://raw.githubusercontent.com/garrekstemo/JASCOFiles.jl/a4083de88aae576099f67ef8d0e864a0501b59bc/test/data/legacy_raman.jws) | `b31926194360921703ed8e55489087b985f5a22a9d7fedd2cb00ba70eb3f6777` |
| [legacy_raman_pair.csv](https://raw.githubusercontent.com/garrekstemo/JASCOFiles.jl/a4083de88aae576099f67ef8d0e864a0501b59bc/test/data/legacy_raman_pair.csv) | `5f639ea3e31809a3ba904889fa7b8a9dd8be79afe597c265abc9f5eb86dc3f5f` |
| [legacy_trans_512.jws](https://raw.githubusercontent.com/garrekstemo/JASCOFiles.jl/a4083de88aae576099f67ef8d0e864a0501b59bc/test/data/legacy_trans_512.jws) | `224bc4875e355764fff3ec525447b9666216a9ffe7e4a1e4a552d133f852f45d` |
| [legacy_trans_512_pair.csv](https://raw.githubusercontent.com/garrekstemo/JASCOFiles.jl/a4083de88aae576099f67ef8d0e864a0501b59bc/test/data/legacy_trans_512_pair.csv) | `d123e9618e88a086d8fc37a2a29a8076af189f70680f109e6bbf0a93fd2c5642` |

在 `F:\new tool\desktop` 下运行[验证脚本](../tests/verify_jws_reference.py)，将末尾参数替换为实际目录。

```powershell
python3.15 -B tests/verify_jws_reference.py "flutter_ui/build/jws-reference"
```
