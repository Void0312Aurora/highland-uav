# 分层验收配置索引

[acceptance-baseline.json](acceptance-baseline.json) 是统一入口，保存基线 ID、版本、项目层共同要求、系统/模块登记以及 `includes` 路径索引。具体工作对象维护自己的局部定义：

- [M7 局部要求](../systems/s4-photography/m7-camera/acceptance.json)
- [P01 及实际组件/辅助条件](../prototypes/p01-camera/acceptance.json)

片段只放各自的 `profiles` 与 `requirements`，按实际研发进度新建；不要再复制其要求到根文件。尚未开展的系统和模块继续在根级登记为 planned。所有文件合并后按原 ACC、profile、版本和阶段逻辑审查。

```bash
# 查看合并后的对象和条目
python3 tools/check_acceptance.py
# 导出完整合并后的机读 JSON，不需再维护一份副本
python3 tools/check_acceptance.py --resolved
# 检查具体配置的阶段记录
python3 tools/check_acceptance.py data/acceptance/p01-proposal.json
```

包含路径和来源路径均相对于仓库根目录；片段、共同基线和审查记录用途不同。此轮仅重新组织存放位置，保留原 V0.1 技术内容与记录状态。正式改变条目、指标或验收决策依 [要求及审查规则](../docs/acceptance.md) 更新版本并复审。
