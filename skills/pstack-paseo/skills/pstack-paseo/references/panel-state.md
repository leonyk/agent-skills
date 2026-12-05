# Panel state

Run `python3 <skill-directory>/scripts/panel-state.py plan < plan.json` before launch. The input contains the resolver result as `panel`, the caller's `get_agent_status.snapshot` as `parent`, and a `targets` object keyed by the exact `provider/model` string. Each target value is the associated `inspect_provider.structuredContent`. Preserve the modes that Paseo actually advertises.

For candidate and reviewer seats, the planner preserves the same-provider mode if advertised. Cross-provider defaults use Codex `auto` and Grok `default` when the parent has an ordinary agent mode. A read-only or planning Codex sandbox, or a restrictive or unknown cross-provider mode, requires a target with known read-only sandbox semantics. To apply a mode the user specified, pass `modeOverrides` keyed by provider. A provider with modes and no supported selection yields a seat error. A provider with no modes can omit `modeId`. Each eligible seat includes the exact `launch` fields for `create_agent`.

For `arena cross-judge pool`, pass `winnerFamily` and `parentFamily` based on the verified effective models. The resolver identifies the supported GPT and Grok families. Treat unknown families as null. Use the actual known family after comparing the provider identity and model recorded for the run, rather than assuming any substitution kept the original family. A missing winner family bars selection. If the parent family is unknown, disclose that the parent comparison was unavailable. The planner picks at most one known eligible family in pool order, using only an advertised Codex `read-only` mode. Grok `ask` exposes no verified sandbox guarantee on the current Paseo host. A null `judge` result leaves Phase D to the parent with a recorded skip reason.

## Confirm a read-only launch

The mode can be overridden by provider settings. Start a planned read-only seat with a harmless prompt that asks for a short acknowledgement and supplies no review target or artifact paths. After it responds, obtain its status and the applied sandbox for that exact probe turn. A local Codex daemon records `agentId`, `turnId` and `sandboxPolicyType` in the `Starting Codex app-server turn` log entry. Match the entry to the probe agent and turn. Use a structured runtime receipt when available.

Run `python3 <skill-directory>/scripts/panel-state.py verify-read-only < probe.json` with the planned `seat`, `agentId`, observed `turnId`, `statusReceipt` from `get_agent_status` and the matching `sandboxReceipt`. Send the substantive prompt to the same agent with `send_agent_prompt` only after `ready: true`. Keep the probe notification separate from the task notification and use the latter for collection. Verify the applied sandbox again with the substantive turn's ID and receipt before using its result. If the host cannot establish read-only access, record the skipped judge or unavailable seat.

## Collect

Run `python3 <skill-directory>/scripts/panel-state.py collect < state.json` with `expectedSeats` from the plan and one `seats` record for each number. Preserve those seat numbers through notifications, including failed launches. Phase C lists only the selected judge in `expectedSeats`. A null judge skips collection for that phase.

| Seat field | Source |
|---|---|
| `seat`, `agentId` | Original plan seat number and Paseo launch receipt. |
| `statusReceipt` | Latest `get_agent_status.structuredContent` for that same agent ID. |
| `notice` | Normalize the host notice as `event`, `pendingWork` and `followLimit`. Set `pendingWork: []` on a settled finish notice only when the host reports no follow limit and no pending work. |
| `artifactReady` | Set true after reading the expected artifact or verifying an expected final response. |
| `dropReason` | A rejected launch or a settled seat with a confirmed missing artifact. |
| `settledEvidence` | Separate, fresh evidence that this agent has completed its assigned turn and has no queued messages, background work or outstanding delegates. Use this after a lost subscription or a direct final report only when you can establish those facts. |

`waiting` and `permission` keep the seat open. A normal `finished` notice with pending work also keeps it open. `recheck` means the supplied evidence is incomplete. If the host has stopped following, reports unavailable, or the worker reported directly, use its current status and activity to re-establish settlement. `idle` alone does not establish that queued or delegated work has drained. Where settlement remains unknown, report the blocked seat and restart observation or finish with an incomplete verdict at the workflow's stopping condition. Keep permission requests open until the host reports their resolution.

The collector requires a matching agent ID, settled host evidence, and a verified artifact for each successful seat. Proceed when it returns `settled: true`, counting successful seats against the upstream minimum. A terminal host error or a confirmed dropout still needs a reason in the final report.
