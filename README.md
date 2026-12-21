# 我的 Codex Skills 集合

个人在 Codex CLI 中自建的技能集合，涵盖 ERP 排查、运维自动化和工作报告。

## 技能列表

| 目录 | 用途 |
| --- | --- |
| [`bip-config-export`](bip-config-export/SKILL.md) | 只读导出及对比 BIP/NCC 配置，追溯凭证公式并生成本地离线快照 |
| [`bip-voucher-lookup`](bip-voucher-lookup/SKILL.md) | 从本地快照按科目反查单据和字段，正查分类对照及记账模板 |
| `budget-report-monthly-merge` | 月度预算报表合并 |
| `dingtalk-worklog-export` | 钉钉工作日志导出 |
| `ncc-expense-application-writeback` | NCC/YonBIP 费用申请回写及分摊刚性对照异常排查 |
| `nmc-restart-environment` | NMC 环境重启自动化 |
| `nmc-stop-instance` | NMC 实例停止自动化 |
| `submit-attendance-correction` | 考勤异常修正辅助 |
| `wechat-daily-report` | 微信日报生成 |

## 使用方法

1. 克隆本仓库：

   ```bash
   git clone https://github.com/aymanajal/codex-skills.git
   ```

2. 将需要的技能目录复制或软链到 Codex 技能目录：

   ```bash
   mkdir -p ~/.codex/skills
   cp -R <技能目录> ~/.codex/skills/
   ```

3. 重启 Codex CLI，技能会自动被识别。

## 安全说明

- 本仓库不包含数据库连接串、密码、API Key、登录 Cookie 等敏感凭据。
- `nmc-*` 技能中的 URL 为内网地址，密码通过环境变量 `NMC_PASSWORD` 注入。
- 两个 BIP 技能仅公开源码、只读 SQL 和教程；不包含 SQLite 快照、导出 CSV/manifest、查询结果、连接文件或内部数据包。
- 使用离线查询前，按 [正式/测试库刷新教程](bip-config-export/references/REFRESH-FROM-PROD.md) 在授权环境生成本地快照；连接资料、导出结果和快照均保持本地。使用只授予 SELECT 的账号。
- 查询结果是配置静态关联；运行时模板选择、账簿覆盖和复杂动态公式仍需实际单据验证，不能据此认定已生成凭证。
