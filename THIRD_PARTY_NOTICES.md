# 第三方组件清单

以下为本地构建使用的组件。此清单供发布前核对，不能替代上游许可证全文或对应源码。

| 组件 | 用途 | 本地版本或许可信息 |
| --- | --- | --- |
| Python、Tcl/Tk | 运行时和图形界面 | 核对实际随包运行库的许可文件 |
| tkinterdnd2、TkDND | Windows 文件拖放 | Python 包为 MIT，另核对 TkDND 原生库声明 |
| PyCryptodome | 读取容器 | 包元数据列出 BSD-2-Clause、Unlicense 和 MIT |
| Mutagen | FLAC 和 ID3 标签 | GPL-2.0-or-later |
| imageio-ffmpeg | 提供 FFmpeg 程序 | Python 包为 BSD-2-Clause |
| FFmpeg | 解码和 MP3 转码 | 本地二进制运行 -L 报告 GPL-3.0-or-later |
| PyInstaller | 生成单文件程序 | GPL，含打包例外 |
| Pillow | 开发时生成图标与测试封面 | 未作为应用依赖打包 |

## 发布前核对

- 确认原始代码的来源与再发布授权，再决定项目许可证。
- 核对实际分发的构建产物、许可证全文、版权声明、对应源码与构建说明。单文件程序包含运行时、原生库和本地格式资源。
- 确认本地格式资源的使用与分发权限。不要将私有材料放入公开仓库或未经审查的发行包。
- 用有权转换的真实样本验证兼容性，再公布支持范围。
