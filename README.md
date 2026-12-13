# Codex Skills 集合

个人在 Codex CLI 中使用的技能集合，涵盖 ERP 排查、运维自动化、报告生成、图像处理等场景。

## 技能列表

| 目录 | 用途 |
| --- | --- |
| `budget-report-monthly-merge` | 月度预算报表合并 |
| `dingtalk-worklog-export` | 钉钉工作日志导出 |
| `frontend-design` | 前端界面设计辅助 |
| `hatch-pet` | 宠物孵化娱乐脚本 |
| `ncc-expense-application-writeback` | NCC/YonBIP 费用申请回写异常排查 |
| `nmc-restart-environment` | NMC 环境重启自动化 |
| `nmc-stop-instance` | NMC 实例停止自动化 |
| `photoshop-uxp` | Photoshop UXP 脚本辅助 |
| `raw-photo-lightroom-preset` | Lightroom RAW 预设辅助 |
| `submit-attendance-correction` | 考勤异常修正辅助 |
| `teach` | 分阶段教学课程生成 |
| `wechat-daily-report` | 微信日报生成 |
| `xianxia-visual-director` | 仙侠风格视觉导演 |
| `xiaohongshu` | 小红书内容创作与数据跟踪 |

## 使用方法

1. 克隆本仓库：

   ```bash
   git clone https://github.com/aymanajal/ncc-expense-application-writeback.git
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
- `xiaohongshu` 技能的 Cookie 文件已在 `.gitignore` 中排除，需要用户本地登录生成。
