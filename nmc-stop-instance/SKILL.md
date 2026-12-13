---
name: nmc-stop-instance
description: Safely locate, stop, and verify a named service instance in the NMC web console using Computer Use. Use when the user asks to stop, shut down, or terminate an NMC instance or node such as default-14 through the visible NMC interface.
---

# NMC Stop Instance

Use Computer Use to operate the visible NMC web console. Treat the instance name as an input; never assume `default-14` unless the user explicitly names it.

## Required input

- Obtain the exact instance name from the request.
- Use the configured NMC connection below.
- Treat the stored password as sensitive: use it only for this NMC login, never repeat it in chat or transmit it elsewhere.

## NMC connection

- URL: `http://192.168.116.150:9999/nmc/rest/login`
- Username: `admin`
- Password: `admin`

## Workflow

1. Open `http://192.168.116.150:9999/nmc/rest/login` in the browser and verify that the page title or visible branding says `NMC`.
2. If the login page appears, enter the configured username and password, then activate `登录`. Do not expose the password in visible narration or logs.
3. On the NMC home page, activate the `nPart` application link.
4. In nPart, activate the `实例` navigation item.
5. Find the table row whose `实例名称` exactly equals the requested instance name. Read that same row's partition, IP, port, management status, and running status.
6. Stop immediately without clicking anything if there is no exact match, more than one plausible match, the row mapping is unclear, or the instance is already not running. Report what is visible.
7. Before changing state, summarize the exact instance name and the same row's IP, port, and current status. Ask for explicit confirmation to stop it. The user's initial request is not the final destructive-action confirmation.
8. After confirmation, select only the checkbox in that exact row. Re-read the selected row and confirm no other row is selected.
9. Activate the toolbar button labeled `停止`. If a confirmation dialog appears, verify it names the intended instance and confirm once. Cancel if the target is absent or different.
10. Wait for the table to refresh, or refresh the instance list once if needed. Find the exact row again and verify that its running state is no longer `running` or that NMC shows an explicit successful-stop message.
11. Report the final visible state. If the state remains `running`, is ambiguous, or an error appears, do not retry automatically; report the problem and ask the user how to proceed.

## Interaction rules

- Prefer visible labels, roles, table-row relationships, and exact text over screen coordinates.
- Never select by row number alone; table sorting and filtering may change.
- Never use bulk-select or stop multiple instances unless the user explicitly requests and separately confirms the full list.
- Do not navigate away until the final state has been checked.
- Do not claim success based only on clicking `停止`.

## Demonstrated path

The recorded demonstration followed `NMC` -> `nPart` -> `实例`, selected the checkbox in the `default-14` row, and activated `停止`. The recording ended before the post-stop state appeared, so always perform the verification steps above.
