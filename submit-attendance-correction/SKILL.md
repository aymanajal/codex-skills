---
name: submit-attendance-correction
description: Review an attendance screenshot or table, identify missing or abnormal punches, verify actual attendance with the user, find the latest approved Gmail attendance-correction email, and prepare or send a matching correction request. Use when the user asks to 补卡、考勤补录、检查缺卡、根据考勤表写补卡邮件，or submit a recurring attendance correction through Gmail.
---

# Submit Attendance Correction

Turn an attendance record into a concise correction email while preserving factual accuracy and requiring confirmation before sending.

## Workflow

1. Inspect the supplied screenshot or table at original resolution.
2. Determine the year and month from explicit context first. If inferred from weekday/weekend placement or current date, state the inference and verify it when uncertainty could change the requested dates.
3. Identify candidate exceptions:
   - a workday with only one punch;
   - a cell marked `缺卡`;
   - a visibly abnormal or highlighted punch;
   - a time outside the stated schedule.
4. Do not treat blank weekends as missing punches. Do not assume highlighted records are errors without considering the table's formatting.
5. Ask the user to confirm actual attendance whenever leave, travel, field work, schedule changes, or the intended correction is unclear. Never invent attendance or convert a real late arrival into an on-time punch.
6. Search Gmail for recent messages matching `补卡`, `考勤`, `打卡`, or `补录`. Prefer the newest sent request that received approval, then read the relevant thread if needed.
7. Reuse the approved email's project naming, recipients, CC list, greeting, and tone. Do not hardcode approvers because they may change.
8. Draft a compact request listing the affected dates and stating that the user attended normally but missed punching, if the user has confirmed that fact.
9. Omit exact replacement times unless the user or company process explicitly requires them. Do not add unnecessary explanations.
10. Save the message as a Gmail draft first and present the dates, recipients, and CC list for review.
11. Send only after the user explicitly says to send the reviewed draft. Treat changes to recipients, dates, or factual claims as requiring renewed review.

## Default Email Pattern

Use this structure unless the latest approved message shows a newer pattern:

```text
各位领导好：

我是{姓名}，{年份}年{月份}{日期列表}均正常出勤，因疏忽未能按规定完成打卡。现申请补录上述日期的出勤记录，恳请批准。

谢谢！
```

Format the subject consistently with the latest approved request, typically:

```text
{项目名称}－{姓名}－{月份}{日期列表}补卡申请
```

## Output Rules

- Distinguish observed facts from inferred month, schedule, and anomaly type.
- Keep the final email concise and professional.
- Report whether the result is only a draft or has actually been sent.
- Never claim success unless Gmail confirms the operation.
