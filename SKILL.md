---
name: blockbench-cube-modeling
description: 适配 GPT-6.3 Astra。在 Blockbench 中新建、还原或精修可编辑的 Cube 模型。适用于参考图或 Mesh 转方块造型、接缝修复、UV 贴图与保形减块。
license: 硬表面内容与工具沿用原许可，见 LICENSE。
---

# Blockbench 通用 Cube 建模（GPT-6.3 Astra）

## 必须落实的执行约定

- 按本次目标、参考和预算制作。续作保护认可的基线与未保存编辑。只改贴图时保留几何，只改局部时保留其余部分。
- 先定轮廓、截面、体积和开口。直段用大块，转折与收放处再分段。需要齐平的外表面对准目标，厚度向内。
- 连续曲面共用端点。应用 Cube 与各级父组变换后，逐接头核对实际边的两端，另查凸起、漏缝、遮挡和闪烁。

## 按需查阅

- [共边与截面](references/shared-edge-construction.md) 用于转折、连续部件、手脚及实体核查。
- [贴图与减块](references/texture-and-optimization.md) 用于 UV 衔接和保形合并。
- 使用脚本时按命令查 [工具接口](references/tools.md)。

## 示例（6.3 Astra）

- `examples/cosmic-narwhal-6.3astra.png`：神话独角鲸。展示生物轮廓、装饰系统统一、鳍片与纹理的几何耦合。
- `examples/white-gold-rifle-6.3astra.png`：白金科幻步枪。展示硬表面轮廓控制、层叠装甲、工业设计与高密度细节组织。
- `examples/celestial-armor-dragon-6.3astra.png`：白金蓝龙。展示复杂空间结构、翼膜与装甲穿插、长体节段控制与高复杂度构形。

示例用于传达目标质量与构形完成度，不要求机械照抄；执行时仍以当前任务约束、参考图和可编辑性为准。

## 交付门槛

- 保存后读回。用 Blockbench 看正常距离与问题近景，整件覆盖正背、左右、端面和斜视，局部检查受影响角度。
- 共边留端点误差和原生近景。合并比较实际几何及同条件前后画面。只对有证据的范围记录通过。
- 交付可编辑工程、含隐藏块的 Cube 总数及重要推断或未验证项。用户要求停止时保存当前版本。
