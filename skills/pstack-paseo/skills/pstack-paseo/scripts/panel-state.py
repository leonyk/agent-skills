#!/usr/bin/env python3
"""Plan Paseo panel dispatches and decide whether their results have settled."""

import argparse
import json
import sys


DEFAULT_MODES = {"codex": "auto", "grok": "default"}
ORDINARY_PARENT_MODES = {"codex": {"auto", "auto-review", "full-access"}, "grok": {"default"}}
TERMINAL_STATES = {"complete", "failed", "dropped"}


def available_modes(target):
    if not target or target.get("status") != "available":
        raise ValueError("Target provider is unavailable or has not been inspected.")
    return {mode["id"] for mode in target["modes"]}


def candidate_mode(provider, modes, parent, overrides):
    requested = overrides.get(provider)
    parent_provider = parent.get("provider")
    parent_mode = parent.get("currentModeId")
    parent_options = parent.get("options") or {}
    if not parent_provider:
        raise ValueError("Read the current Paseo parent before selecting a mode.")
    restricted = parent_mode == "read-only" or (
        parent_provider == "codex" and (
            parent_options.get("plan_mode") is True
            or parent_options.get("sandbox_mode") == "read-only"
        )
    )
    if restricted or (
        parent_provider != provider and parent_mode not in ORDINARY_PARENT_MODES.get(parent_provider, ())
    ):
        if provider == "codex" and "read-only" in modes and requested in (None, "read-only"):
            return "read-only"
        raise ValueError(f"No compatible read-only mode for {provider}.")
    if requested is None and parent_provider == provider:
        requested = parent_mode
    elif requested is None and modes:
        requested = DEFAULT_MODES.get(provider)
        if requested is None:
            raise ValueError(f"Choose an advertised permission mode for {provider}.")
    if requested is not None and requested not in modes:
        raise ValueError(f"Mode {requested!r} is unavailable for {provider}.")
    return requested


def judge_mode(seat, provider, modes, parent_family, winner_family):
    family = seat.get("family")
    if seat.get("configured", "").split("@")[0].strip() in {"auto", "inherit-parent"}:
        raise ValueError("An inherited seat cannot serve as cross-judge.")
    if not family or not winner_family or family in (parent_family, winner_family):
        raise ValueError("Cross-judge needs a known family different from the winner and any known parent family.")
    if provider != "codex" or "read-only" not in modes:
        raise ValueError("Target has no verified read-only mode for cross-judge.")
    return "read-only"


def plan(payload):
    panel = payload["panel"]
    if panel.get("error"):
        return panel
    cross_judge = panel["role"] == "arena cross-judge pool"
    targets = payload["targets"]
    parent = payload.get("parent", {})
    overrides = payload.get("modeOverrides", {})
    parent_family = payload.get("parentFamily")
    winner_family = payload.get("winnerFamily")
    judge = None
    seats = []
    for seat in panel["seats"]:
        entry = dict(seat)
        if "launch" not in entry:
            seats.append(entry)
            continue
        launch = entry.pop("launch")
        target = launch["provider"]
        provider, _ = target.split("/", 1)
        try:
            modes = available_modes(targets.get(target))
            if cross_judge:
                mode = judge_mode(seat, provider, modes, parent_family, winner_family)
            else:
                mode = candidate_mode(provider, modes, parent, overrides)
        except ValueError as error:
            seats.append({**entry, "error": str(error)})
            continue
        if cross_judge and judge is not None:
            seats.append({**entry, "skipped": "An earlier cross-judge seat qualified."})
            continue
        settings = dict(launch["settings"])
        if mode is not None:
            settings["modeId"] = mode
        entry["launch"] = {**launch, "settings": settings}
        seats.append(entry)
        if cross_judge:
            judge = entry
    expected = ([judge["seat"]] if judge else []) if cross_judge else [seat["seat"] for seat in seats]
    result = {"role": panel["role"], "seats": seats, "expectedSeats": expected}
    if cross_judge:
        result["judge"] = judge
        result["parentFamilyChecked"] = bool(parent_family)
    return result


def seat_state(seat):
    receipt = seat.get("statusReceipt") or {}
    snapshot = receipt.get("snapshot") or {}
    notice = seat.get("notice") or {}
    status = receipt.get("status")
    agent_id = seat.get("agentId")
    drop_reason = seat.get("dropReason")
    if not agent_id:
        if drop_reason:
            return "dropped", drop_reason
        return "recheck", "Seat has no launch receipt or dropout reason."
    if snapshot.get("id") != agent_id:
        return "recheck", "Read a fresh status for this agent ID."
    if snapshot.get("pendingPermissions") or status == "permission":
        return "permission", "Agent is waiting for permission."
    if status in {"running", "initializing"} or snapshot.get("activeTurn"):
        return "waiting", "Agent turn is still active."
    if (snapshot.get("backgroundWork") or {}).get("count", 0):
        return "waiting", "Paseo reports background work."
    if status in {"error", "closed"}:
        return "failed", f"Paseo reports {status}."
    if status != "idle":
        return "recheck", "No settled host status for this seat."
    if not seat.get("settledEvidence"):
        if notice.get("followLimit"):
            return "recheck", "The host stopped following with work pending."
        if notice.get("pendingWork"):
            return "waiting", "The last notification still lists pending work."
        if notice.get("event") != "finished" or notice.get("pendingWork") != []:
            return "recheck", "A settled completion notice or independent settlement evidence is required."
    if seat.get("artifactReady") is True:
        return "complete", "Host and expected artifact agree."
    if drop_reason:
        return "dropped", drop_reason
    return "recheck", "Inspect the expected artifact or record a confirmed dropout."


def collect(payload):
    expected = payload["expectedSeats"]
    if not expected or len(set(expected)) != len(expected):
        raise ValueError("Supply the unique original seat numbers from the dispatch plan.")
    seats = []
    seen = set()
    agents = set()
    for seat in payload["seats"]:
        number = seat["seat"]
        agent_id = seat.get("agentId")
        if number in seen or (agent_id and agent_id in agents):
            raise ValueError("A panel cannot count a seat or agent twice.")
        seen.add(number)
        if agent_id:
            agents.add(agent_id)
        state, reason = seat_state(seat)
        seats.append({"seat": number, "agentId": agent_id, "state": state, "reason": reason})
    if seen != set(expected):
        raise ValueError("Every seat in the original plan must have a collection record.")
    return {"settled": all(seat["state"] in TERMINAL_STATES for seat in seats), "seats": seats}


def verify_read_only(payload):
    launch = payload["seat"]["launch"]
    receipt = payload["statusReceipt"]
    snapshot = receipt["snapshot"]
    sandbox_receipt = payload.get("sandboxReceipt") or {}
    provider, model = launch["provider"].split("/", 1)
    if provider != "codex" or launch["settings"].get("modeId") != "read-only":
        return {"ready": False, "reason": "The plan does not select a supported read-only seat."}
    if (
        snapshot.get("id") != payload["agentId"]
        or snapshot.get("provider") != provider
        or snapshot.get("model") != model
        or snapshot.get("currentModeId") != "read-only"
    ):
        return {"ready": False, "reason": "The seat's live identity or mode differs from the plan."}
    options = snapshot.get("options")
    if (
        not isinstance(options, dict)
        or options.get("sandbox_mode") not in (None, "read-only")
        or sandbox_receipt.get("agentId") != payload["agentId"]
        or not payload.get("turnId")
        or sandbox_receipt.get("turnId") != payload["turnId"]
        or sandbox_receipt.get("sandboxPolicyType") not in ("read-only", "readOnly")
    ):
        return {"ready": False, "reason": "The seat's effective sandbox is not verified read-only."}
    if (
        receipt.get("status") != "idle"
        or snapshot.get("activeTurn")
        or snapshot.get("pendingPermissions")
        or (snapshot.get("backgroundWork") or {}).get("count", 0)
    ):
        return {"ready": False, "reason": "The seat still has active work or a permission request."}
    return {"ready": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = {"plan": plan, "collect": collect, "verify-read-only": verify_read_only}
    parser.add_argument("command", choices=commands)
    args = parser.parse_args()
    try:
        payload = json.load(sys.stdin)
        outcome = commands[args.command](payload)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Invalid panel data: {error}\n")
    print(json.dumps(outcome, indent=2))


if __name__ == "__main__":
    main()
