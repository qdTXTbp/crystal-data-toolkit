# 科研扩展开发指南 · 协议 1

适用于 Windows 桌面开发预览版。用合成数据先验证。扩展清单摘要用于识别版本，不能证明作者身份或科研方法有效。

## 在工作台试用

1. 在学习中心打开「安装并核验归一化扩展」，进入合成拉曼样品。
2. 在扩展管理中展开教学示例，选择「相对强度 · 按最大值归一」。核对表达式，安装后启用。选择第一通道，点击「运行并归档」。
3. 看图并核对最高值为 1、主峰约为 464 cm⁻¹。使用「另存派生曲线」后，原件与派生曲线可分别查看。重新核对单位与实验条件。
4. 测试独立模块时，用「导入扩展清单」选 [twice.json](twice.json)，在原始曲线上运行。逐点强度应翻倍，横坐标不变。模块源文件为 [twice.wat](twice.wat)。
5. 停用扩展。已归档结果仍能查看与出版。复算要求对应的扩展版本处于启用状态。

## 写一份清单

UTF-8 JSON 不超过 256 KiB。以下示例将拉曼原始谱按最大值归一，最大值为零时终止。测量值存在负值时，先判断该方法是否有意义。

```json
{
  "schema": 1,
  "id": "lab.raman.relative",
  "name": "拉曼强度归一",
  "version": "1.0.0",
  "kind": "algorithm",
  "permissions": ["series.read"],
  "config": {"axis":"raman","expression":"y / max(y)"}
}
```

ID 使用至少两段小写英文和数字，每段以字母开头，以点分隔，总长不超过 48。版本按三个整数比较，每段为 0–999，无多余前导零。同 ID 更新只接受更高版本，须确认被替换的版本。更新后默认关闭。请另存各历史版清单，恢复旧环境时使用单独的数据目录。样品库内只保留扩展结果、参数和摘要，不保存模块和启用授权。

| kind | 唯一权限 | config 与输出 |
|---|---|---|
| parser | table.read | 读取已存档的数据表全文。例 `{"skip":1,"separator":";","decimal":".","x":1,"y":2,"axis":"raman"}`。跳过首行，按一开始计数的列号取数，按横轴升序输出 |
| algorithm | series.read | 选择 expression 或 wasm。结果为等长的单通道数值曲线，不能改动横轴 |
| chart | series.read | `{"style":"step"}`。另有 scatter、area、sticks。预览和出版复用归档全量数据 |
| reference | series.read | `{"axis":"raman","source":"合成练习","lines":[[464,"信号 A"]],"tolerance":2}`。位置与容差同横轴单位，最多 500 条。仅比较严格局部极大值 |
| export | series.read | `{"format":"jsonl"}`。也可选 csv、tsv、xy。先生成结果，另点导出按钮才写入「分析结果」并登记文件摘要 |

axis 可用 raman、ir、uvvis、xrd，依次对应拉曼位移、波数、波长和 2θ。解析器和参考库必须写明 axis。其他类型可省略以适用所有曲线。解析器支持分号、逗号、制表符、竖线及 space 分隔，十进制小数符号可用点或逗号，两者不能冲突。输入为不超过 4 MiB 的 UTF-8 或 GB18030 文本。禁止自动删除缺值、重复横坐标或打乱次序。参考库结果不提供物相、产地、天然性和处理方式判定。

表达式最多 180 个 ASCII 字符，可引用当前点 x 和 y，使用加减乘除、** 幂运算、括号和 abs、sqrt、log、log10、exp、sin、cos。统计函数 mean、sd、sum、min、max、median 只接受 x 或 y 整列。定义域错误、无穷大和缺失值均终止计算。

## WebAssembly 数值接口

在 config 中提供 wasm 字段，内容是标准 Base64 的 WebAssembly 核心模块，解码后最大 64 KiB。模块不允许导入任何函数、内存、表或其他外部对象。运行时只接受下列接口。

- 导出名为 memory 的线性内存。前 16 × n 字节是输入区，按小端连续存放 n 对 64 位浮点数，每对依次为 x 和 y。每次运行创建新实例。
- 导出 `transform(i32)`，参数为采样点数 n，无返回值。把每个输出写入偏移 `16*i+8`。宿主仅取 y，沿用原始 x。示例处理 3–150000 点。
- 每次调用限制 8 MiB 模块线性内存、3000 万燃料单位和一个实例。进程限时 20 秒，本地服务最多并行两个扩展请求。模块无法直接调用 WASI、项目 API 或外部网络。上述限制不涵盖宿主编译器占用的全部内存，也不构成 Windows 系统级沙箱。
- 仅加载来源可靠、已复核的模块。插件不会获得令牌、文件路径、项目库或其他通道。仪器表解析权限可读取文件中的备注和表头，请先检查内容。

## 源码开发与构建

Windows x64 构建机在桌面源码目录准备专用依赖。安装包的最终用户无需开发环境。依赖版本和 wheel 哈希见 [锁定文件](../../packaging/extension-runtime.txt)。在新检出目录使用以下命令，已有依赖时先核对版本。

```powershell
Set-Location -LiteralPath 'F:\new tool\desktop'
python3.15 -B -m pip --isolated install --no-cache-dir --no-compile --only-binary=:all: --no-deps --require-hashes --target .extension-runtime -r packaging/extension-runtime.txt
$env:TEMP=$env:TMP=$env:CRYSTAL_DATA_ROOT=$env:PYTHONPATH=(Resolve-Path tests).Path
python3.15 -B -m unittest test_extensions
```

源码环境只从本地专用目录加载 [Wasmtime Python](https://pypi.org/project/wasmtime/)。构建配置收集运行库、DLL 与许可证。测试会把示例 WAT 编译到内存并与 JSON 清单中的模块逐字节核对。另见 [Wasmtime 安全设计](https://docs.wasmtime.dev/security.html)。发布前仍需验证冻结后的子进程、路径含空格及中文时的加载、断网首启和退出清理。
