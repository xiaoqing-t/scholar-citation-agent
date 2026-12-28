import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent_loop


class FakeResponse:
    def __init__(self, text):
        self.text = text
        self.ok = True
        self.cached = False
        self.error = ""
        self.model = "fake"


class FakeClient:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.model = "fake"
        self.metrics = {"requests": 0, "cache_hits": 0, "successful_calls": 0, "errors": [], "input_tokens": 0, "output_tokens": 0}

    def complete(self, prompt):
        self.metrics["requests"] += 1
        self.metrics["successful_calls"] += 1
        return FakeResponse(self.outputs.pop(0))


class AgentLoopTests(unittest.TestCase):
    def test_scripted_f047(self):
        trace = agent_loop.run_scripted("f047")
        self.assertEqual(trace["status"], "finished")
        self.assertIn("团队", trace["final_answer"])
        self.assertIn("Gales", trace["final_answer"])
        actions = [s["action"] for s in trace["steps"]]
        self.assertEqual(actions[0], "get_evidence")
        self.assertIn("get_coauthor_review", actions)
        self.assertEqual(actions[-1], "finish")

    def test_scripted_magic(self):
        trace = agent_loop.run_scripted("magic")
        self.assertEqual(trace["status"], "finished")
        self.assertIn("ABR", trace["final_answer"])
        self.assertIn("added", trace["final_answer"])
        self.assertEqual(trace["steps"][0]["action"], "get_joint_review")
        obs = trace["steps"][0]["observation"]
        self.assertTrue(obs["requires_human_review"])
        self.assertEqual(obs["joint"]["added"], "B")

    def test_tools_overview_and_evidence(self):
        ctx = agent_loop.AgentContext("kaiyu")
        overview = agent_loop.tool_overview(ctx)
        self.assertIn("kaiyu", overview["scholars"])
        ev = agent_loop.tool_get_evidence(ctx, "F047")
        self.assertEqual(ev["work_key"], "F5-TTS")
        self.assertEqual(ev["polarity"], "positive")
        co = agent_loop.tool_get_coauthor_review(ctx, "F047")
        self.assertEqual(co["status"], "verified_team")
        self.assertEqual(co["matches"][0]["author"], "Mark J. F. Gales")

    def test_react_loop_with_fake_client(self):
        outputs = [
            json.dumps({"thought": "look up magic", "action": "get_joint_review", "action_input": {"key_or_query": "add-090"}}),
            json.dumps({"thought": "needs review", "action": "request_human_review", "action_input": {"evidence_id": "add-090", "reason": "added B"}}),
            json.dumps({"thought": "done", "action": "finish", "action_input": {"answer": "AR -> ABR，仅进复核"}}),
        ]
        client = FakeClient(outputs)
        trace = agent_loop.run_react("test task", client=client, max_steps=5)
        self.assertEqual(trace["status"], "finished")
        self.assertEqual(trace["final_answer"], "AR -> ABR，仅进复核")
        self.assertEqual(len(trace["review_requests"]), 1)
        self.assertEqual(trace["review_requests"][0]["evidence_id"], "add-090")
        self.assertEqual(client.metrics["successful_calls"], 3)
        self.assertEqual([s["action"] for s in trace["steps"]], ["get_joint_review", "request_human_review", "finish"])

    def test_react_unknown_tool_does_not_crash(self):
        outputs = [
            json.dumps({"thought": "bad", "action": "no_such_tool", "action_input": {}}),
            json.dumps({"thought": "done", "action": "finish", "action_input": {"answer": "ok"}}),
        ]
        trace = agent_loop.run_react("test", client=FakeClient(outputs), max_steps=3)
        self.assertEqual(trace["status"], "finished")
        self.assertIn("unknown tool", json.dumps(trace["steps"][0]["observation"], ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
