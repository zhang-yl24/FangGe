# 字体、数据和引用

## 字形

公开网页内置 Noto Sans SC 2.04 Regular 的字形特征。Copyright 2014–2021 Adobe (http://www.adobe.com/), with Reserved Font Name 'Source'. [SIL Open Font License 1.1 全文](fg_noto_OFL.txt)也包含在网页的使用说明里。

可选 Windows 模板由用户本机的微软雅黑、黑体和等线生成。手机配置使用小米 [MiSans](https://hyperos.mi.com/font/download) 或 OPPO 广东移动通信有限公司的 [OPPO Sans 4.0](https://www.coloros.com/article/A00000074/)。不随发布包提供这些字体或它们的整套字形缓存。请遵守各字体的官方许可。

复核使用的字体文件 SHA256 如下。

| 字体 | SHA256 |
|---|---|
| MiSans-Regular.ttf | `7172aa1b5c703780ee12df3fe4c50481dde01f3b125a045a398000a88d032ae5` |
| OPPO Sans 4.0.ttf | `6c7d5864c661516e1f400d9f21e4297f2e2a0719909691e29607cc4ef484a9f4` |
| NotoSansSC-VF.ttf | `763146584cf0710223441356b4395e279021b0806c196614377a7a0174ae074a` |

## 实验资料

- 字频统计来自 Wang 等人的 [LCCC](https://github.com/thu-coai/CDial-GPT)，使用 [LCCC-base 训练集](https://huggingface.co/datasets/silver/lccc) 的过滤结果。研究对照另参考 [Tatoeba](https://tatoeba.org/en/downloads) 普通话例句。公开附件只提供聚合表、研究记录和重建方法，不分发整套原始对话。
- 场景参考包括 [wechat-mosaic-cracker](https://github.com/PASSIONYOUNGZ/wechat-mosaic-cracker) 和 [deepseek-wechat-mosaic](https://github.com/ntwy/deepseek-wechat-mosaic) 的公开样例。实验报告列有各项目的对照范围。演示图片为自制测试材料。
- 方法背景可参阅 [Hill 等人关于模糊和像素化文字的研究](https://crysp.petsymposium.org/popets/2016/popets-2016-0047.php)。

本仓库展示了研究源代码与测试材料。第三方条款分别适用于相应内容，未对原创代码另行授予通用开源许可。
