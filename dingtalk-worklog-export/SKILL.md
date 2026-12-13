---
name: dingtalk-worklog-export
description: Export one person's DingTalk messages for a specified Beijing-time range, including direct and group chats, then consolidate them into detailed Chinese daily work items with contacts, project or company attribution, actions, outcomes, and evidence boundaries. Use when the user asks to export 钉钉回复、全天聊天记录、日报素材 or 详细工作事项. Do not use for sending or modifying messages.
---

# 钉钉工作事项导出

将指定时间段内“本人发送的消息”完整导出，并生成适合工作日报的事项。读取和导出使用 `dingtalk-chat`；需要核实人员单位时再使用 `dingtalk-aisearch` 和 `dingtalk-contact`。

## 执行流程

1. 明确北京时间范围。用户说“今天”时，开始时间为当日 `00:00:00+08:00`，结束时间为执行时刻；已结束日期使用次日 `00:00:00+08:00` 作为半开区间终点。
2. 运行 `dws profile list --format json`。只使用 `isOrgCurrent=true` 的账号，取得真实 `userId`、姓名和 profile；不存在默认账号或存在歧义时停止并询问。
3. 调用 [scripts/export_worklog.sh](scripts/export_worklog.sh)，传入真实 `userId`、RFC3339 起止时间和工作区内输出目录。脚本生成：
   - 原始消息 JSON；
   - 会话列表 JSON；
   - 便于筛选的 CSV；
   - 按会话分组的 Markdown。
4. 检查原始 JSON 的 `complete=true`、`hasMore=false`、`failedCount=0`、`failures=[]`、`pagesFetched`、`count` 和 `queryRange`。任何失败、截断或分页未完成都必须如实报告，不能称为完整导出。
5. 如果默认富化造成 `complete=false` 或个别详情失败，使用 `--no-enrich` 复查基础消息范围。基础消息完整不等于图片内容、附件正文或引用详情完整。
6. 将同一业务问题的连续消息合并成工作事项。不要逐条照抄闲聊；按“联系人/项目 + 问题或任务 + 核实与处理动作 + 结果或待跟进”组织。写作要求见 [references/work-item-style.md](references/work-item-style.md)。

## 公司和会话归属

- 会话名称来自真实会话列表；列表未返回名称时，可从该会话双方发送者确定单聊联系人，但不得把会话 ID 当作姓名。
- 公司、部门和职位需经通讯录或人员搜索核验。零命中或外部联系人无字段时，不得编造公司。
- 群名和业务内容只能支持“项目场景推断”。可写“汽车物流项目（公司未核验）”，或在用户接受时写“根据群聊场景推断为……”，不能表述成通讯录确认。
- 已完成必须有明确证据；否则使用“排查、核实、指导、建议、待验证、待对方反馈”等措辞。

## 输出约定

- 默认输出到当前工作区的 `outputs/<date>-dingtalk-worklog/`。
- 文件名包含人员姓名、日期和“钉钉回复记录”。
- 最终回复提供可点击的 Markdown、CSV 和原始 JSON 路径，并报告范围、消息数、会话数和完整性状态。
- 本技能只读取和导出，不发送、撤回、编辑钉钉消息，也不自动提交日报。
