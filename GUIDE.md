# 使用与复核

## 单文件版

从 [Release](https://github.com/zhang-yl24/FangGe/releases/latest) 下载 FangGe.html。用新版桌面 Chrome 或 Edge 打开，浏览器会在后台线程计算。单文件版内置 Noto Sans SC 五套开源字形特征，也能用浏览器绘制本机字体。无需把图片传到网站。

1. 先拿电影票示例试一下。「对照原文」只在结果产生后显示，识别器收到选区像素、尺寸和参数。
2. 打开或拖入原图，优先使用未压缩、未缩放的 PNG。也支持粘贴与多图切换。滚轮缩放，按住空格拖动画布。
3. 只选同一行汉字。四周留约一格纯色边距，避开气泡边缘、头像、未打码文字。自动找行有误时可重画选框。知道字数、字体或格宽时可手动填写。
4. 要分享图片，请进入「遮盖图片」。实色遮盖会替换框内像素。逐处检查边缘和引用消息，最后导出当前图片。另存 PNG，不修改原件。

## 手机精细复核

Windows x64，测试环境为 Python 3.13。增强计算在电脑上运行，需要额外内存，每行可能耗时几十秒。一次只处理一行。

1. 下载 [Windows 程序](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe-Windows.zip) 和 [字频包](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe-counts.zip)。解压到同一目录，确保 8 个 `.rec` 文件与 `serve.py` 并列。
2. 按截图选择字体。请从官方获取，阅读相应许可后将下面的字体文件放在程序目录。只测一种时只需对应文件。

| 方块边长 | 文字大小 | 文件与来源 |
|---|---|---|
| 16 像素 | 46 像素 | [小米 MiSans](https://hyperos.mi.com/font/download) 的 `MiSans-Regular.ttf` |
| 19 像素 | 53 像素 | [OPPO Sans 4.0](https://www.coloros.com/article/A00000074/) 的 `OPPO Sans 4.0.ttf` |

3. 首次使用在程序目录运行 `python -m pip install -r requirements.txt`。安装依赖需要联网。之后双击 `FangGe.cmd` 或运行 `python serve.py`。请使用它打开的本机页面，直接打开 HTML 不会启动精细复核。
4. 选择「手机采点 · 精细复核」，框选绿底、5 至 9 个汉字的原尺寸单行。可用「手机短句」测试 19 像素配置。不要把气泡边缘框进去。
5. 这个模式只把选中的像素送到本机随机端口。页面关闭后，按 Ctrl+C 结束本机程序。计算时可随时点「停止识别」。

程序在相同格宽下尝试不同字位，以常见字序缩小候选，再重绘、模拟 JPEG 压缩、逐字复查。必要时调整亚像素偏移和模糊程度。逐像素吻合只表示存在一个符合观测的候选，同一组方块可能对应多种文字。低把握的推测需要主动展开。

## 扩展普通截图的字体

适用于 Windows 简体中文字体、.NET Framework 4 与 Node.js 24 环境。在 Windows 程序目录中运行以下命令。保留系统自带的微软雅黑、黑体和等线，安装上节的 Python 依赖。

```powershell
npm install --no-save @napi-rs/canvas@0.1.100
python fg_bank.py
python build.py --local
```

生成的 `FangGe.local.html` 增加 33 套本机字形特征。它可以独立打开，`serve.py` 也会优先使用它。程序把一行字按多种字号、间距和位置重新排列，比较被相邻字符共同占用的色块。在较大色差下会尝试 Skia 重绘复查。浏览器、Windows 绘字和 Pillow 绘字会带来不同的笔画边缘。

如果同时有两种手机字体，还可运行 `python fg_point.py`，然后重新执行 `python build.py --local`。这会加入适合 3 至 20 字的手机快速模式，精细复核仍需本机服务。请保留本机生成的字体特征供个人使用，勿重新上传。

## 从源码构建

- 只构建公开版时，在仓库根目录运行 `python build.py`。只需要 Python 标准库。开源字形特征已随源码提供。如需重新生成，请运行 `python fg_bank.py --open-font "NotoSansSC-VF.ttf"`。示例片名可用 `python fg_sample.py "NotoSansSC-VF.ttf"` 重建。
- 从源代码构建增强版时，在上述基础上用 64 位 MinGW-w64 g++ 执行 `python fg_native_build.py`。Windows 发布包已附计算库，可跳过编译。更换语料重建字频表时使用 `--corpus` 和自备的 gzip JSONL 文件，每行包含一个中文字符串列表。使用新数据会改变候选排序。
- 运行 `python fg_native_test.py --pitch 16` 或 `python fg_native_test.py --pitch 19` 可复核对应字体的自制样本。另有浏览器测试 `python smoke.py`，需要安装 Playwright、Pillow 及 Chrome。
- 校验下载文件可用 PowerShell 的 `Get-FileHash -Algorithm SHA256 FangGe.html`，对照 Release 中的 SHA256SUMS.txt。

## 实验边界

没有把任一历史微信版本列为正式支持对象。测试使用的 40 像素普通字号截图，笔画通常只跨一两排色块，程序会明确提示无法可靠识别。试验中的手机采点效果依赖字形、采样点、颜色、压缩方式和裁图位置。精细复核沿用了报告中的算法，对任意选区增加了裁切与对齐处理，未在新版本上重跑报告全部数据。请不要把实验室准确率当成真实截图的成功率。

[阅读报告](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe-study.pdf) · [研究档案](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe-research.zip) · [字体与数据来源](NOTICE.md)

## English

Open **FangGe.html** in a current desktop Chrome or Edge browser. Select one line of pixelated Chinese text on a uniform background and leave a one-block margin. Click **开始识别** to test or **遮盖图片** to apply a solid mask and export a PNG. Use only images you are authorized to process.

For optional mobile replay on Windows x64, unpack both the Windows and counts ZIP files into the same directory. Add the corresponding font from its official source above, install the dependencies with `python -m pip install -r requirements.txt`, then run `python serve.py`. Choose **手机采点 · 精细复核** for a 5–9 character crop. The service listens on loopback only. Stop it with Ctrl+C. Matching pixels do not establish a unique original text.
