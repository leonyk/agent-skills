---
name: pstack-paseo
description: Run pstack Arena and Interrogate panels inside Paseo using the existing pstack role sheet and Paseo subagents. Use when a Paseo-managed session requests Arena, Interrogate, or a pstack panel that mixes native GPT and Grok.
---

# pstack panels in Paseo

Use this dispatch adapter when `PASEO_AGENT_ID` is set and Paseo `create_agent` is available. A T3 Code session with `delegate_task` uses the T3 adapter. Load the requested upstream `pstack:arena` or `pstack:interrogate` skill and follow its phases. Apply this skill where those phases look up a panel role, dispatch candidates or judges, or collect their results.

## Resolve the seats

Read the current Paseo parent's status and collect the relevant `list_models` results from the same Paseo host. Run the [panel resolver](scripts/resolve-panel.py) with the exact role and the model receipts saved in a JSON file keyed by provider.

```bash
python3 <skill-directory>/scripts/resolve-panel.py 'arena runners' --catalog catalog.json
```

The resolver reads `$CODEX_HOME/pstack-models.md` or `~/.codex/pstack-models.md`. It preserves seat order, duplicates and per-seat `@effort`. Unqualified Codex models use an exact ID or a catalog-confirmed `openai.` alias. Grok 4.6 and 4.7 require the corresponding OCI aliases `oci-grok-46` and `oci-grok-47` in the Grok catalog. An explicit `provider/model` selects that exact provider and model.

For `auto` or `inherit-parent`, build `--parent PROVIDER/MODEL` from the parent's status snapshot. For `session` effort, use the active Paseo parent's `effectiveThinkingOptionId` as `--session-effort`. If that value is unavailable in a Codex parent, run the upstream `codex-session-effort.mjs`, check its exit code and extract the nonempty `.effort` string from its JSON. If neither source yields the current effort, resolve the explicit effort prerequisite before launching any seat.

On `role_absent`, pick the upstream defaults and rerun with each selected model as a separate `--fallback-seat 'MODEL [@EFFORT]'`. Other panel errors require correcting the reported prerequisite. A seat-level error identifies an unavailable target or effort. Report its reason and apply the upstream dropout rule while preserving each requested effort.

## Dispatch and collect

1. Prepare the inputs and separate output locations required by the upstream phase. For a writing candidate, use a distinct Paseo worktree or another isolated location allowed by the phase. For Interrogate, apply the same reviewed changes to each isolated checkout.
2. Read [the panel state contract](references/panel-state.md). Pass the resolved panel, parent snapshot and each distinct target's `inspect_provider` result to `panel-state.py plan`. Dispatch its launch settings through Paseo `create_agent` with `notifyOnFinish: true` and the assigned workspace ID when applicable. Send the phase brief in the initial prompt for ordinary seats. For a `read-only` seat, verify the applied sandbox with a harmless probe before sending the brief. Record each seat, agent ID and expected artifact.
3. Use `panel-state.py collect` at each phase boundary. A notification wakes the parent. Confirm settlement through fresh per-seat host evidence and the expected artifacts. During normal execution, end the turn to receive the remaining notifications. When the host stops following, re-observe each unresolved seat as described in the contract. Advance when every original seat is accounted for and the upstream minimum is met.
4. For Arena Phase C, resolve `arena cross-judge pool` and run the cross-judge branch of `plan` after choosing the provisional winner. Use only its `judge` result. If it is null, report the reason and continue with Phase D. Record each result's verified effective provider and model. Keep a judge verdict only when its effective family still meets the upstream checks. For Interrogate, rerun reported evidence against the review scope per upstream.
