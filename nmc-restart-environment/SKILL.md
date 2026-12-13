---
name: nmc-restart-environment
description: Safely inventory and restart an NMC nPart environment through a visible Playwright browser, with Computer Use only as a fallback, including instances, management middleware, and dedicated servers with phased shutdown, reverse-order startup, confirmation, and status verification. Use when the user asks to inspect, restart, reboot, stop-and-start, or cycle an NMC environment or its nPart services.
---

# NMC Restart Environment

Prefer the bundled Playwright scripts for deterministic inventory, row selection, pagination, and status monitoring. Use Computer Use only when the scripts report an unsupported page state or selector and read-only inspection cannot safely resolve it. Use the configured local connection below unless the user supplies a different approved environment. Treat the environment scope, partitions, and selected components as inputs; never reuse instance names or other targets from a prior run unless the user supplies or approves them for the current run.

## Local NMC connection

- Default URL: `http://192.168.116.150:9999/nmc/rest/login`; override with `NMC_URL`.
- Credentials: inject `NMC_USERNAME` and `NMC_PASSWORD` into the process environment on each computer.

Do not store real credentials in this Skill, source control, command arguments, screenshots, reports, or logs. The scripts must fail closed when either credential variable is missing and must never print its value. Provision the variables separately on every computer to keep the Skill portable.

## Playwright inventory

Run the read-only inventory script before proposing any restart:

```bash
NMC_USERNAME='...' NMC_PASSWORD='...' \
  node scripts/nmc_inventory.mjs --headed --output /tmp/nmc-inventory.json
```

Inventory may log in, open `nPart`, change page size, traverse pagination, and use the page's visible refresh control. It must not select component rows or activate `停止`, `启动`, confirmation, deletion, edit, or deployment controls. Treat a nonzero exit, unknown table layout, duplicate locator, missing target, or incomplete pagination as an unverified inventory and stop for inspection.

## Required inputs

- Use the configured local NMC connection unless the user explicitly selects another environment.
- Classify the request before inventorying targets:
  - A named-instance restart affects only that row in `实例`: stop the instance, verify `down`/`stopped`, start the same instance, and verify recovery. Do not touch `管理中间件` or `专属服务器`.
  - A conditional named-instance start checks the exact row and starts it only when its current state is explicitly `down`/`stopped`. For `running`, `starting`, or any other state, make no change and report the observed state.
  - A whole-service restart uses the full dependency sequence: approved instances, all approved management-middleware rows, and only the dedicated server named `PKLockServer`.
  - Treat `SearchServer` and every other dedicated server as out of scope unless the user explicitly adds it.
- Obtain the exact restart scope: named instance, whole service, named partition, or explicit component list.
- Clarify whether currently stopped components should remain stopped. Default to preserving their initial state for whole-environment restarts. For an explicitly named restart target, do not require its initial state to be `running`; use the current state to decide whether a stop action is needed.
- Use the configured password only in the NMC login form. Do not expose it in visible narration or tool output.

## Safety boundary

Treat restart and start as production-impacting operations. Inspection, inventory, and status refreshes are read-only. An explicit request that includes exactly one instance name and a restart verb authorizes that named-instance stop/start cycle after a matching read-only inventory. An explicit request to start that exact instance when it is down authorizes only that conditional start. Do not ask for a redundant second confirmation in either case. Before a whole-service, partition-wide, multi-instance, or otherwise expanded restart, present the exact inventory and obtain explicit final confirmation immediately before the first stop action.

Stop without changing state if the environment, target mapping, current status, or dependency order is unclear. Never use a bulk selector until its full scope is visible and reconciled with the approved target list.

## Workflow

### 1. Open and inventory

1. Open the approved NMC URL and verify visible `NMC` branding.
2. If login is required, enter the configured username and password, then activate `登录`. Do not narrate or display the password.
3. Open `nPart` and inspect `实例`, `管理中间件`, and `专属服务器`.
4. For every target, record its visible stable identifier and initial running state. For instances, also capture the partition and the row's IP and port when visible.
5. Inspect every pagination page or choose a page size that exposes the approved scope. Do not assume the first page contains all targets.
6. For whole-environment restarts, exclude components that were already stopped unless the user explicitly asks to start them. For an explicitly named restart target, include it in the plan even when its initial state is transitional; skip the stop click only when it is already explicitly `down`/`stopped`.
7. Present or record the target inventory, initial states, proposed order, and expected impact. For an exactly named single-instance restart already authorized in the request, continue without a second confirmation. For every broader scope, obtain explicit confirmation immediately before shutdown.

### 2. Shut down in dependency order

For a named-instance restart, execute only step 1 and its verification. Skip steps 4 and 5. For a whole-service restart, execute one phase at a time:

1. In `实例`, select only approved instance rows that are not already explicitly `down`/`stopped`, then activate `停止`. Do not require every restart target to be initially `running`.
2. Confirm any dialog only after reconciling its count or names with the selection.
3. Refresh and verify every selected instance reaches `down`, `stopped`, or another explicit stopped state. Do not continue while any target is `running`, `stopping`, missing, or ambiguous.
4. In `管理中间件`, select only the approved running rows, activate `停止`, and verify each stopped state.
5. In `专属服务器`, select only the exact `PKLockServer` row, activate `停止`, and verify its stopped state. Do not select `SearchServer` or use bulk selection unless the user explicitly changes the scope.

If the page briefly becomes unresponsive immediately after a bulk action, wait before using the page's visible `刷新` control and re-read the target states. Do not repeat the stop or start action merely because the page paused. For an explicit error or a phase that remains unresponsive, preserve the visible state, report the affected phase and targets, and ask how to proceed.

### 3. Start in reverse dependency order

For a named-instance restart, start and verify only the same approved instance; do not visit the other component groups. For a whole-service restart:

1. In `专属服务器`, select only `PKLockServer` if it was included and running before shutdown, then activate `启动`.
2. Begin the startup-monitoring loop below. Do not advance until each dedicated-server target reaches an explicit healthy/running state.
3. In `管理中间件`, start and verify the approved targets the same way.
4. In `实例`, start only the approved targets that were initially running. Handle every pagination page included in the approved scope.
5. Run the startup-monitoring loop for the instances. Reconcile instance names, partitions, IPs, and ports against the initial inventory.

#### Startup-monitoring loop

Startup normally takes about 10 minutes. Treat this as an expectation, not a success signal or hard timeout.

1. Record the time when the current component group is started and its initial post-start state.
2. Wait approximately 2–3 minutes between checks. Use an available wait or monitoring mechanism instead of a tight polling loop, and keep the user informed during a long-running check.
3. Activate the visible `刷新` control once, then re-read every approved target's status from the refreshed table. Do not use a browser reload if the page provides its own refresh control.
4. Continue checking every 2–3 minutes while any target is `starting` or another documented transitional state. Do not click `启动` again.
5. Mark the phase successful only when every approved target reaches `running` or the environment's explicit healthy state and remains healthy on one additional refresh.
6. Do not stop monitoring merely because 10 minutes or another fixed total duration has elapsed. Reset the no-progress timer whenever the state-count distribution changes toward healthy, and continue while progress is visible.
7. Stop the loop and report instead of claiming success if NMC shows an explicit failure, a target disappears, or the same non-healthy state persists without progress for two consecutive refreshes after the expected 10-minute startup window. Do not retry the start action automatically.

For a long-running whole-environment execution, write the audit atomically after every event and maintain `updatedAt`, elapsed time, and no-progress time. Use `node scripts/nmc_restart_status.mjs <audit.json>` to inspect progress without interacting with NMC. Treat conversation or terminal detachment separately from workflow failure: rely on the persisted audit and process status, not missing chat updates.

### 4. Final verification

1. Recheck `实例`, `管理中间件`, and `专属服务器` after the final refresh.
2. Confirm that components initially running are healthy and components intentionally left stopped remain stopped.
3. Report the completed phases, final status by component group, startup elapsed time, exceptions, and any components not verified.
4. Never claim success from button clicks or transient `starting` messages alone.

## Interaction rules

- Prefer visible labels, roles, exact identifiers, and table-row relationships over coordinates.
- Re-read the selected rows before every `停止` or `启动` action and ensure no unintended checkbox is selected.
- Use page-level bulk selection only when the approved scope includes every visible row and the selected count is verified.
- Do not delete, edit, redeploy, or open per-instance consoles as part of a restart.
- Do not navigate away from a phase until its final state has been checked.

## Demonstrated sequence

The recording established this console path and dependency sequence: log in to `NMC`, open `nPart`, stop instances across their paginated list, stop management middleware, stop dedicated servers, then start dedicated servers, management middleware, and instances in reverse order. The demonstration also showed transient `starting` states and refreshed the instance list before final review, so treat stable final-state verification as mandatory.
