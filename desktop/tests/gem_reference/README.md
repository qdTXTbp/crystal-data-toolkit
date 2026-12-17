# 公开宝石光谱回归样品

**数据来源**　Harshavardhan Reddy Kalluru（2026），[Raman and specular Reflectance spectra of Diamond and Diamond-simulant gemstones](https://data.mendeley.com/datasets/jbr5237xxd/1)，Mendeley Data，版本 1，[DOI 10.17632/jbr5237xxd.1](https://doi.org/10.17632/jbr5237xxd.1)。数据集标示 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。此处平铺存放发布者提供的八个文件，文件名和字节不变。SHA256SUMS 来自该版本的文件元数据，二进制检出避免 Git 改写换行。

| 原作者样品名 | 拉曼谱 | 镜面反射谱 |
|---|---|---|
| 钻石 | Diamond_Raman.dat | Diamond_specR.dat |
| 立方氧化锆 | CZ_Raman.dat | CZ_specR.dat |
| 莫桑石 | SiC_Raman.dat | SiC_specR.dat |
| 石英 | Quartz_Raman.dat | QTZ_specR.dat |

均为无表头、制表符分隔的两列实测值。拉曼位移用 cm⁻¹，按发布者给出的 532 nm、1 mW 记录条件。镜面反射谱波长为 200–1000 nm，使用明确声明 `specular reflectance`，不假定数值是百分数。反射几何采集的拉曼散射与镜面反射光谱是不同数据。切勿凭文件名、数值范围自动认定信号或将镜面反射率代入透射公式。

在 desktop 运行 `python3.15 -B tests/run_isolated.py --run test_gem_reference`。四份拉曼原谱用于寻峰，其中两份分开复核、拟合及导出。取 [GIA 资料中的钻石 1332 cm⁻¹](https://www.gia.edu/doc/SP12.pdf#page=27) 与 [文献中的 α 石英 464 cm⁻¹](https://onlinelibrary.wiley.com/doi/10.1111/maps.12997/full) 作合理性对照。±2 cm⁻¹ 为这里的程序回归容差，不代表仪器精度。单谱复核不构成盲测，也不能推出材料身份、天然性、产地或处理历史。

反射文件用于负例。测试给色度接口传入的光程为虚构值，用来排除无关输入错误，禁止当成公开实验条件引用。
