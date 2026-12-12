# Blockbench Cube Modeling · 通用 Cube 建模 Skill

面向 GPT-6.3 Astra 优化的 Blockbench / Codex 建模技能。从参考图、Mesh 或已有工程新建、还原及精修可编辑的 Cube 模型，支持硬表面道具、载具、机械外壳、人物、生物与其他复杂造型。

## 本次更新 · GPT-6.3 Astra

本次将原硬表面建模 Skill 重构为通用 Cube 建模技能，主要更新：

- 大幅精简 `SKILL.md`，保留核心专业约束与交付标准，减少对具体求解过程的干预。
- 扩展适用范围，不再局限于硬表面物品。
- 更新面板、曲线、共边、贴图与减块工具，增加总装及实体检查、测试脚本和独立参考文档。
- 新增神话独角鲸、科幻步枪、装甲神龙三个由 GPT-6.3 Astra 制作的成品示例。

设计重心由详细规定执行步骤转向提供核心专业知识、必要约束与明确成果标准，让模型自主选择合理的求解方法。减少过程限制，不降低质量要求。

推荐使用 **GPT-6.3 Astra**。示例代表已展示的成果质量，不保证每次运行或其他模型都能达到同等水平。

## 安装到 Codex 项目

在项目根目录运行：

```sh
git clone https://github.com/1251639747jm-ctrl/blockbench-hard-surface-items.git .agents/skills/blockbench-cube-modeling
```

也可以下载 ZIP，解压后将包含 `SKILL.md` 的目录放在 `.agents/skills/blockbench-cube-modeling/`。安装后，在 Codex 中输入 `$blockbench-cube-modeling` 即可选择技能。

已有安装的使用者请将旧技能目录替换为新版，避免同时保留两个同类技能。技能名称为 `blockbench-cube-modeling`。

按需安装脚本依赖：

```sh
python -m pip install numpy Pillow scipy "shapely>=2,<3" manifold3d
python .agents/skills/blockbench-cube-modeling/scripts/colorwork.py doctor
```

普通共边检查只需 Python 标准库；原生 Blockbench 视图和插件调用需要 Node.js 22+。详细参数见[工具接口](references/tools.md)。

## 使用方式

将参考图或已有工程放入项目，明确输出格式、纯 Cube 约束、细节要求、块数预算、贴图尺寸和需要保护的基线。

> 用 $blockbench-cube-modeling 按参考图制作可编辑的 Cube 模型。保留参考的构形与美术风格，核对多视角造型、接缝、纹理和隐藏块，保存并交付可编辑工程。

- [Skill 主文档](SKILL.md)
- [共边与截面](references/shared-edge-construction.md)
- [贴图与保形减块](references/texture-and-optimization.md)
- [工具接口](references/tools.md)

## GPT-6.3 Astra 成品示例

以下三张截图均由作者提供，展示 GPT-6.3 Astra 制作的模型。

### 神话独角鲸

![神话独角鲸](examples/cosmic-narwhal-6.3astra.png)

### 白金科幻步枪

![白金科幻步枪](examples/white-gold-rifle-6.3astra.png)

### 装甲神龙

![装甲神龙](examples/celestial-armor-dragon-6.3astra.png)

## 历史建模示例

保留原硬表面建模示例，供对照参考。

| 载具与道具 | 预览 |
| --- | --- |
| 橙色跑车 · 闭合 | [查看](examples/orange-supercar.png) |
| 橙色跑车 · 开启 | [查看](examples/orange-supercar-open.png) |
| 黄色楔形跑车 | [查看](examples/yellow-wedge-car.png) |
| 沙色履带战车 | [查看](examples/sand-tank.png) |
| 星纹圆盾 | [查看](examples/star-shield.png) |
| 结纹方锤 | [查看](examples/engraved-hammer.png) |
| 高频村雨 | [查看](examples/murasame.png) |
| 炽线蓝芯 | [查看](examples/blue-core-blade.png) |
| 金银螺旋长饰件 | [查看](examples/spiral-prop.png) |
| 白金科幻长枪 | [查看](examples/white-gold-rifle.png) |
| 蓝白金环饰科幻枪 | [查看](examples/ornamental-blaster.png) |

## 版权

© 2026 1251639747jm-ctrl。保留所有权利（All Rights Reserved，ARR）。安装与使用说明面向已获授权的使用者。授权范围见[版权声明](LICENSE)。
