---
name: wechat-daily-report
description: Convert wx-cli private-chat exports or Obsidian WeChat records into concise Chinese daily work reports with consistent wording, verified organization/contact attribution, completion results, and follow-ups. Use when collecting, regenerating, summarizing, or revising 微信聊天记录、微信日报、日报素材 or wx-cli JSON/Markdown records.
---

# 微信日报整理

## Workflow

1. Read the complete private-chat records for the requested date.
2. Separate work actions from personal conversation, greetings, repeated messages, and social chatter.
3. Merge all messages about the same issue into one report item.
4. Verify contact names with `wx contacts --json`; keep `wxid` only in raw data.
5. Infer an organization only from explicit evidence in chat history or contact records. Never guess.
6. Write the concise report and link the source record.

If `wx contacts` returns an empty list, inspect `wx daemon logs`. When the decrypted contact database exists but the daemon reports zero contacts, restart the daemon and query again before generating reports.

## Output format

Use this structure:

```markdown
# YYYY-MM-DD 微信日报

## 今日完成

1. 一句话事项。
2. 一句话事项。

## 待跟进

1. 一句话待办。

## 来源

- [[YYYY-MM-DD-微信私聊]]
```

Keep each item to one sentence. Prefer 5–10 completed items and 0–5 follow-ups.

## Sentence rules

Use “动作 + 对象 + 结果”:

```text
完善费用预算期初操作内容，输出并交付《期初操作手册》V1.1 版本。
```

For a concrete support issue, use “单位 + 联系人 + 问题 + 结果”:

```text
协助中储集团闫相如排查 OA 单据推送异常，重新推送后领导端恢复正常。
```

Apply these rules:

- Start with a clear verb: 完善、处理、排查、确认、调整、提供、交付、恢复、梳理、推进。
- State the delivered result when confirmed.
- Use `协助【单位】【联系人】处理【问题】，完成【结果】` when both organization and contact are verified.
- Use `协助【联系人】处理……` when only the contact is verified.
- Omit names for broad project work or internal planning where attribution adds no value.
- Do not include timestamps, chat-by-chat narration, intermediate attempts, or generic acknowledgements.
- Do not call an item “completed” if the conversation only promised future work; place it under `待跟进`.
- Preserve specific document versions, ticket numbers, counts, systems, and environments only when they materially identify the work.

## Evidence and privacy

- Preserve raw JSON unchanged for stable `wxid` traceability.
- Use WeChat remark or nickname in human-facing Markdown.
- Do not expose passwords, verification codes, tokens, private URLs, remote-access IDs, or personal financial details.
- Do not invent organizations, outcomes, or ownership.
- When evidence conflicts, use conservative wording such as `已定位`、`已提出处理方案` or `待验证`.

