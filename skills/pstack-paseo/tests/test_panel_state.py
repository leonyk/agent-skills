import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/pstack-paseo/scripts/panel-state.py"


def seat(number, provider, family):
    return {
        "seat": number, "family": family,
        "launch": {"provider": provider, "settings": {"thinkingOptionId": "high"}},
    }


def snapshot(status="idle", **changes):
    return {"status": status, "snapshot": {"id": "agent-1", "activeTurn": None, "pendingPermissions": [], **changes}}


class PanelStateTests(unittest.TestCase):
    def run_command(self, command, payload):
        if command == "collect":
            payload = {"expectedSeats": [s["seat"] for s in payload["seats"]], **payload}
        run = subprocess.run(
            [sys.executable, str(SCRIPT), command], input=json.dumps(payload),
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_mixed_panel_preserves_same_provider_and_sets_grok_mode(self):
        codex, grok = "codex/openai.gpt-6.2-sol", "grok/oci-grok-47"
        result = self.run_command("plan", {
            "panel": {"role": "arena runners", "seats": [
                seat(1, codex, "openai-gpt"), seat(2, grok, "xai-grok"),
            ]},
            "parent": {"provider": "codex", "currentModeId": "auto-review"},
            "targets": {
                codex: {"status": "available", "modes": [{"id": "auto"}, {"id": "auto-review"}]},
                grok: {"status": "available", "modes": [{"id": "default"}, {"id": "ask"}]},
            },
        })
        self.assertEqual([s["launch"]["settings"] for s in result["seats"]], [
            {"thinkingOptionId": "high", "modeId": "auto-review"},
            {"thinkingOptionId": "high", "modeId": "default"},
        ])

    def test_planning_parent_cannot_automatically_launch_a_writable_cross_provider_seat(self):
        codex = "codex/openai.gpt-6.2-sol"
        payload = {
            "panel": {"role": "arena runners", "seats": [seat(1, codex, "openai-gpt")]},
            "parent": {"provider": "grok", "currentModeId": "plan"},
            "targets": {codex: {"status": "available", "modes": [{"id": "auto"}]}},
        }
        self.assertIn("read-only", self.run_command("plan", payload)["seats"][0]["error"])
        payload["targets"][codex]["modes"].append({"id": "read-only"})
        self.assertEqual(self.run_command("plan", payload)["seats"][0]["launch"]["settings"]["modeId"], "read-only")

    def test_codex_sandbox_override_can_restrict_dispatch(self):
        codex, grok = "codex/openai.gpt-6.2-sol", "grok/oci-grok-47"
        result = self.run_command("plan", {
            "panel": {"role": "arena runners", "seats": [
                seat(1, codex, "openai-gpt"), seat(2, grok, "xai-grok"),
            ]},
            "parent": {"provider": "codex", "currentModeId": "auto", "options": {"sandbox_mode": "read-only"}},
            "targets": {
                codex: {"status": "available", "modes": [{"id": "auto"}, {"id": "read-only"}]},
                grok: {"status": "available", "modes": [{"id": "default"}]},
            },
        })
        self.assertEqual(result["seats"][0]["launch"]["settings"]["modeId"], "read-only")
        self.assertIn("read-only", result["seats"][1]["error"])

    def test_cross_judge_selects_at_most_one_proven_read_only_candidate(self):
        codex, grok = "codex/openai.gpt-6.2-sol", "grok/oci-grok-47"
        payload = {
            "panel": {"role": "arena cross-judge pool", "seats": [
                seat(1, grok, "xai-grok"), seat(2, codex, "openai-gpt"), seat(3, codex, "openai-gpt"),
            ]},
            "parentFamily": "xai-grok", "winnerFamily": "xai-grok",
            "targets": {
                codex: {"status": "available", "modes": [{"id": "full-access"}]},
                grok: {"status": "available", "modes": [{"id": "ask"}]},
            },
        }
        self.assertIsNone(self.run_command("plan", payload)["judge"])
        payload["targets"][codex]["modes"].append({"id": "read-only"})
        result = self.run_command("plan", payload)
        self.assertEqual(result["judge"]["seat"], 2)
        self.assertEqual(result["judge"]["launch"]["settings"]["modeId"], "read-only")
        self.assertEqual(result["expectedSeats"], [2])
        collection = self.run_command("collect", {
            "expectedSeats": result["expectedSeats"], "seats": [{
                "seat": 2, "agentId": "agent-1", "statusReceipt": snapshot(),
                "notice": {"event": "finished", "pendingWork": [], "followLimit": False}, "artifactReady": True,
            }],
        })
        self.assertTrue(collection["settled"])
        payload["winnerFamily"] = None
        self.assertIsNone(self.run_command("plan", payload)["judge"])

    def test_cross_judge_does_not_infer_read_only_from_grok_ask(self):
        grok = "grok/oci-grok-47"
        result = self.run_command("plan", {
            "panel": {"role": "arena cross-judge pool", "seats": [seat(1, grok, "xai-grok")]},
            "parentFamily": "openai-gpt", "winnerFamily": "openai-gpt",
            "targets": {grok: {"status": "available", "modes": [{"id": "ask"}]}},
        })
        self.assertIsNone(result["judge"])
        self.assertIn("read-only", result["seats"][0]["error"])

    def test_judge_requires_a_matching_applied_sandbox_before_receiving_the_brief(self):
        judge = seat(1, "codex/openai.gpt-6.2-sol", "openai-gpt")
        judge["launch"]["settings"]["modeId"] = "read-only"
        identity = {"provider": "codex", "model": "openai.gpt-6.2-sol", "currentModeId": "read-only"}
        payload = {"seat": judge, "agentId": "agent-1", "turnId": "probe",
                   "statusReceipt": snapshot(**identity, options={})}
        self.assertFalse(self.run_command("verify-read-only", payload)["ready"])
        sandbox_receipt = {"agentId": "agent-1", "turnId": "probe", "sandboxPolicyType": "readOnly"}
        payload["sandboxReceipt"] = sandbox_receipt
        self.assertTrue(self.run_command("verify-read-only", payload)["ready"])
        self.assertFalse(self.run_command("verify-read-only", {
            **payload, "sandboxReceipt": {**sandbox_receipt, "agentId": "other-agent"},
        })["ready"])
        self.assertFalse(self.run_command("verify-read-only", {**payload, "turnId": "substantive"})["ready"])
        for options, sandbox in [
            ({"sandbox_mode": "workspace-write"}, "workspaceWrite"),
            ({"sandbox_mode": "danger-full-access"}, "dangerFullAccess"),
            ({"sandbox_mode": "workspace-write"}, "readOnly"),
        ]:
            with self.subTest(options=options, sandbox=sandbox):
                result = self.run_command("verify-read-only", {
                    **payload, "statusReceipt": snapshot(**identity, options=options),
                    "sandboxReceipt": {**sandbox_receipt, "sandboxPolicyType": sandbox},
                })
                self.assertFalse(result["ready"])

    def test_finished_with_unsettled_work_cannot_advance(self):
        initial = {
            "seat": 1, "agentId": "agent-1", "statusReceipt": snapshot(),
            "notice": {"event": "finished", "pendingWork": [], "followLimit": False},
            "artifactReady": True,
        }
        cases = [
            ({"notice": {"event": "finished", "pendingWork": ["queued messages"]}}, "waiting"),
            ({"notice": {"event": "finished", "followLimit": True}}, "recheck"),
            ({"statusReceipt": snapshot(backgroundWork={"count": 1})}, "waiting"),
            ({"statusReceipt": snapshot("error", backgroundWork={"count": 1})}, "waiting"),
            ({"statusReceipt": snapshot(pendingPermissions=[{"id": "permission"}])}, "permission"),
            ({"statusReceipt": snapshot("running", activeTurn={"turnId": "turn"})}, "waiting"),
            ({"statusReceipt": snapshot(id="other-agent")}, "recheck"),
            ({"artifactReady": False}, "recheck"),
        ]
        for changes, expected in cases:
            with self.subTest(changes=changes):
                result = self.run_command("collect", {"seats": [{**initial, **changes}]})
                self.assertFalse(result["settled"])
                self.assertEqual(result["seats"][0]["state"], expected)

    def test_all_seats_accounted_for_before_advancing(self):
        seats = [
            {"seat": 1, "agentId": "agent-1", "statusReceipt": snapshot(),
             "notice": {"event": "finished", "pendingWork": [], "followLimit": False}, "artifactReady": True},
            {"seat": 2, "dropReason": "target unavailable"},
        ]
        result = self.run_command("collect", {"seats": seats})
        self.assertTrue(result["settled"])
        self.assertEqual([s["state"] for s in result["seats"]], ["complete", "dropped"])
        seats[1] = {"seat": 2, "agentId": "agent-2"}
        self.assertFalse(self.run_command("collect", {"seats": seats})["settled"])

    def test_confirmed_terminal_evidence_can_recover_after_follow_limit(self):
        result = self.run_command("collect", {"seats": [{
            "seat": 1, "agentId": "agent-1", "statusReceipt": snapshot(),
            "notice": {"event": "finished", "followLimit": True},
            "artifactReady": True, "settledEvidence": "Verified no queued messages or delegations remain",
        }]})
        self.assertTrue(result["settled"])

    def test_collection_rejects_an_omitted_seat(self):
        run = subprocess.run(
            [sys.executable, str(SCRIPT), "collect"],
            input=json.dumps({"expectedSeats": [1, 2], "seats": [{"seat": 1, "dropReason": "unavailable"}]}),
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 2)
        self.assertIn("Every seat in the original plan", run.stderr)


if __name__ == "__main__":
    unittest.main()
