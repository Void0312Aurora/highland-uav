# 分层验收配置索引

[acceptance-baseline.json](acceptance-baseline.json) 是统一入口，保存基线 ID、版本、11 类验收目录 `categories`、项目层共同要求、系统/模块登记以及 `includes` 路径索引。具体工作对象维护自己的局部定义：

- [M7 局部要求](../systems/s4-photography/m7-camera/acceptance.json)
- [P01 及实际组件/辅助条件](../prototypes/p01-camera/acceptance.json)

片段只放各自的 `profiles` 与 `requirements`，按实际研发进度新建；不要再复制其要求到根文件。V0.2 使用 schema_version=2；每条 ACC 有主要 `category` 及可选 `related_categories`，现有 `group`、`kind`、`due_gate` 分工不变。每个 active profile 的 `category_coverage` 逐类登记已建立、暂未开展（最迟定义阶段及动作）或不适用（理由、来源和重审触发）。planned 或未逐类审查的 partial 不需提前填写，不推定不适用。详见 [验收类别与阶段规则](../docs/acceptance.md) 与 [P01 复核](../data/acceptance/p01-category-review.md)。

```bash
# 查看合并后的对象和条目
python3 tools/check_acceptance.py
# 导出完整合并后的机读 JSON，不需再维护一份副本
python3 tools/check_acceptance.py --resolved
# 查看 P01 及组件的逐类定义/适用性/待办
python3 tools/check_acceptance.py --categories P01
# 检查具体配置的阶段记录
python3 tools/check_acceptance.py data/acceptance/p01-proposal.json
```

包含路径和来源路径均相对于仓库根目录；片段、共同基线和审查记录用途不同。D-020 组织调整保留在 Git 历史。D-021（V0.2）正式新增类别及 P01 补漏，复核原 stage reviews，候选型号和任务参考值不变。缺少类别定义、非法不适用、到期未补足等会被检查器拒绝或阻塞；旧 V0.1 记录需用对应历史基线/检查器核验，当前记录按 V0.2 重新审查。正式改变条目、指标或验收决策依 [要求及审查规则](../docs/acceptance.md) 更新版本并复审。
