# 方格 FangGe

**截图打了马赛克，里面的字还能读出来吗？** 用自己的图片试一次。方格在本地比对汉字笔画与方块颜色，还能把敏感区域改成实色，按原尺寸导出。

[下载单文件网页版](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe.html) · [Windows 增强版](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe-Windows.zip) · [安装与算法](GUIDE.md) · [中文实验报告](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe-study.pdf)

![方格用一张自制电影票演示文字马赛克检测](preview.png)

用 Chrome 或 Edge 打开下载的 HTML，点 **开始识别** 试读票上的片名。也可以粘贴自己的原图，框住一行文字，四周留一点纯色背景。无需账号、联网或大模型。

- **普通方块**　适合纯色底、原尺寸的中文截图，优先试 8–12 像素的小方块。
- **手机精细复核**　Windows 版可重绘候选文字并模拟两次图片压缩，需要[字频包与本机字体](GUIDE.md#手机精细复核)。
- **实色遮盖**　可连续遮挡、撤销、复查并导出 PNG。

在我们测试的微信 40 像素方块样张中，16 句均未完整读对。**候选可能有误，未读出也不表示安全。** 仅处理自己有权使用的图片。

欢迎提交可复现的[测试用例](https://github.com/zhang-yl24/FangGe/issues)，请用自制短句代替真实聊天记录。

---

**English** · Check what remains legible in pixelated Chinese text and redact it locally. [Open the guide](GUIDE.md#english) or download the [offline HTML](https://github.com/zhang-yl24/FangGe/releases/latest/download/FangGe.html). No cloud, no LLM. A matching candidate may be wrong.
