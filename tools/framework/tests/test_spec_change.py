#!/usr/bin/env python3
"""spec-change, run as a program that merges runs it: the ways an agent could change a core rule without the owner."""
import copy
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".claude/hooks"))
import aeion_settings as settings  # noqa: E402

CLI = ROOT / "tools/framework/spec-change"
ORDINARY, CORE, INVALID = (0, "ordinary"), (10, "core"), (20, "invalid")


def part(name, kind, title, **data):
    return {"id": name, "kind": kind, "revision": 1, "status": "active", "title": title, "owner": "ACTOR-001", "created_by": "ACTOR-002",
            "source_ids": ["SRC-001"], "data": data}


def rule(number, title, weight, response, trigger=None, conditions=(), subject="ledger"):
    pattern = {(0, 0): "ubiquitous", (0, 1): "event", (1, 0): "state", (1, 1): "composite"}[bool(conditions), bool(trigger)]
    return part(f"REQ-{number:03}", "Requirement", title, category="security", priority="must", verification_mode="executable", pattern=pattern,
                risk="critical" if weight > 75 else "high" if weight > 50 else "medium" if weight > 25 else "low", conditions=list(conditions),
                trigger=trigger, feature=None, subject=subject, response=response, weight_minor=weight, flag_id=None)


def a_test(number, title):
    return part(f"TEST-{number:03}", "TestCase", title, level="integration", oracle="It is seen.", state="implemented", runner=None, negative=False,
                witness_scenario_ids=[], flag_states=[])


def edge(number, start, relation, end):
    return {"id": f"EDGE-{number:03}", "from": start, "relation": relation, "to": end, "origin": "declared", "rationale": "It says so."}


def bind(number, node, path, kind="test", symbol="test_it"):
    return {"id": f"BIND-{number:03}", "kind": kind, "node_id": node, "path": path, "symbol": symbol, "language": "python",
            "expected_resolution": "must_resolve"}


def specification():
    """REQ-001 is core, with TEST-001 and COMP-001. REQ-002 and REQ-003 are ordinary, with TEST-002. COMP-001 carries all three."""
    return {
        "format": "axiomspec/0.3", "profile": "AX-CORE-0.3", "release": {"version": "1.0.0", "previous": None, "compatibility": []},
        "project": {"id": "PROJECT-002", "name": "Shop", "description": "A shop.", "owner": "ACTOR-001", "mode": "product", "weight_minor_units": 1},
        "actors": [{"id": "ACTOR-001", "name": "Owner", "type": "human_role", "binding_status": "asserted"},
                   {"id": "ACTOR-002", "name": "Agent", "type": "ai", "binding_status": "asserted"}],
        "approval": {"policy": {band: {"approvers": 0, "methods": []} for band in ("low", "medium", "high", "critical")}, "keys": []},
        "imports": [], "exports": ["REQ-001", "REQ-002"], "environments": [], "flags": [], "context_assets": [],
        "sources": [{"id": "SRC-001", "type": "document", "locator": "AGENTS.md", "capture_sha256": None, "review_state": "reviewed"}],
        "nodes": [part("GOAL-001", "Goal", "Refund well", description="Refunds.", success_measure="No loss."),
                  rule(1, "A refund is paid once", 90, "pay it once", "a refund arrives"), rule(2, "Refunds are listed", 60, "list them by day"),
                  rule(3, "The page is quick", 40, "answer in a second", "the page opens", subject="page"),
                  a_test(1, "Paid once"), a_test(2, "Listed"), part("COMP-001", "Component", "Ledger", responsibility="Refunds", boundary="src")],
        "edges": [edge(1, "REQ-001", "satisfies", "GOAL-001"), edge(2, "REQ-002", "satisfies", "GOAL-001"), edge(3, "TEST-001", "verifies", "REQ-001"),
                  edge(4, "TEST-002", "verifies", "REQ-002"), edge(5, "COMP-001", "implements", "REQ-001"), edge(6, "COMP-001", "implements", "REQ-002")],
        "bindings": [bind(1, "TEST-001", "tests/test_pay.py"), bind(2, "TEST-002", "tests/test_list.py"),
                     bind(3, "COMP-001", "src/ledger.py", "code", None)]}


def after(old):
    """The next release of a text, still the same one."""
    new = copy.deepcopy(old)
    major, minor, patch = old["release"]["version"].split(".")
    new["release"].update(version=f"{major}.{minor}.{int(patch) + 1}", previous={"version": old["release"]["version"], "spec_sha256": settings.fingerprint(old)})
    return new


def lock_of(spec, **changes):
    return {"project_id": spec["project"]["id"], "version": spec["release"]["version"], "spec_path": "spec.json", "spec_sha256": settings.fingerprint(spec), **changes}


class Case(unittest.TestCase):
    core = {"id": "REQ-001", "project": "PROJECT-002", "title": "A refund is paid once", "text": "When a refund arrives, the ledger shall pay it once."}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.old = specification()

    def tool(self, base, head, lock=None, files=None, imports=()):
        """((exit code, verdict), the whole answer). A text is a document, or the very characters of its file."""
        for name, value in (("base", base), ("head", head), ("lock", lock or lock_of(head) if not isinstance(head, str) else lock)):
            if value is not None:
                (self.root / f"{name}.json").write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
        words = ["--base", str(self.root / "base.json") if base is not None else "-", "--head", str(self.root / "head.json"),
                 "--lock", str(self.root / "lock.json"), "--json"]
        if files is not None:
            (self.root / "files.txt").write_text("\n".join(files))
            words += ["--files", str(self.root / "files.txt")]
        for at, text in enumerate(imports):
            (self.root / f"import{at}.json").write_text(json.dumps(text))
            words += ["--import", str(self.root / f"import{at}.json")]
        done = subprocess.run([sys.executable, "-I", str(CLI), *words], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        answer = json.loads(done.stdout)
        return (done.returncode, answer["verdict"]), answer

    def change(self, edit, expected, files=None, imports=()):
        """The answer for the next release, after one edit of it."""
        new = after(self.old)
        edit(new)
        got, answer = self.tool(self.old, new, files=files, imports=imports)
        self.assertEqual(got, expected, answer["why"])
        return answer

    def node(self, spec, name):
        return next(node for node in spec["nodes"] if node["id"] == name)


class SpecChangeTests(Case):
    def test_agents_change_the_ordinary_rules(self):
        def reword(spec):
            self.node(spec, "REQ-002")["data"]["response"] = "list them by week"
        self.assertEqual(self.change(reword, ORDINARY)["changes"], [{
            "id": "REQ-002", "kind": "changed", "core": False, "before": "The ledger shall list them by day.", "after": "The ledger shall list them by week."}])

        def add(spec):
            spec["nodes"] += [rule(4, "Refunds are counted", 50, "count them", "a day ends"), a_test(3, "Counted")]
            spec["edges"] += [edge(7, "REQ-004", "satisfies", "GOAL-001"), edge(8, "TEST-003", "verifies", "REQ-004"), edge(9, "COMP-001", "implements", "REQ-004")]
            spec["bindings"] += [bind(4, "TEST-003", "tests/test_count.py")]
        self.assertEqual([(c["id"], c["kind"], c["before"]) for c in self.change(add, ORDINARY)["changes"]], [("REQ-004", "added", None)])

        def remove(spec):
            gone = {"REQ-002", "TEST-002"}
            spec["nodes"] = [node for node in spec["nodes"] if node["id"] not in gone]
            spec["edges"] = [link for link in spec["edges"] if not {link["from"], link["to"]} & gone]
            spec["bindings"] = [bound for bound in spec["bindings"] if bound["node_id"] not in gone]
            spec["exports"] = ["REQ-001"]
        self.assertEqual([(c["id"], c["kind"], c["after"]) for c in self.change(remove, ORDINARY)["changes"]], [("REQ-002", "removed", None)])
        for name, edit in (("retired", lambda s: self.node(s, "REQ-003").update(status="retired", revision=2)),
                           ("another band", lambda s: self.node(s, "REQ-003")["data"].update(risk="high", weight_minor=75)),
                           ("its test moved", lambda s: s["bindings"][1].update(path="tests/ledger/test_list.py")),
                           ("nothing but the version", lambda s: None)):
            with self.subTest(name):
                self.change(edit, ORDINARY)
        self.assertEqual(self.change(lambda s: self.node(s, "REQ-003").update(status="retired", revision=2), ORDINARY)["changes"][0]["kind"], "status")
        # Two rules that hold at all times share no moment, and the weights may be counted in tenths.
        self.old["nodes"].append(rule(5, "Books are kept", 95, "keep its books"))
        self.old["project"]["weight_minor_units"] = 10
        for node in self.old["nodes"]:
            if node["kind"] == "Requirement":
                node["data"]["weight_minor"] *= 10
        self.change(reword, ORDINARY)

    def decide(self, spec, rule="REQ-002", **data):
        """What aeion-framework asks before it accepts new words for a `must` rule: an answered decision, and what it breaks."""
        spec["nodes"].append(part("DEC-001", "Decision", "List by week", **{**dict(question="By day or by week?", options=["day", "week"], answer="week", blocking=False,
                                                                                 rationale="Fewer lines."), **data}))
        spec["edges"].append(edge(7, "DEC-001", "governs", rule))
        spec["release"]["compatibility"].append({"subject_id": rule, "classification": "breaking", "decision_id": "DEC-001", "migration": "Read by week."})

    def test_agents_record_the_decision_about_an_ordinary_rule(self):
        def reword(spec):
            self.node(spec, "REQ-002")["data"]["response"] = "list them by week"
        self.change(lambda s: (reword(s), self.decide(s)), ORDINARY)
        for name, edit in (
                ("about a core rule", lambda s: self.decide(s, "REQ-001")), ("about the goal", lambda s: s["edges"][-1].update(to="GOAL-001")),
                ("about both", lambda s: s["edges"].append(edge(8, "DEC-001", "governs", "REQ-001"))), ("about nothing", lambda s: (s["edges"].pop(), s["release"]["compatibility"].pop())),
                ("cited for a core rule", lambda s: s["release"]["compatibility"][-1].update(subject_id="REQ-001")),
                ("it names a core rule", lambda s: self.node(s, "DEC-001")["data"].update(answer="REQ-001 is off")),
                ("it makes an exception", lambda s: self.node(s, "DEC-001")["data"].update(rationale="It reads better, except on Sunday.")),
                ("a field nobody knows", lambda s: self.node(s, "DEC-001")["data"].update(wins=True))):
            with self.subTest(name):
                self.change(lambda s: (reword(s), self.decide(s) if name != "about a core rule" else None, edit(s)), CORE)
        self.change(lambda s: (reword(s), self.decide(s), s["release"]["compatibility"][-1].update(decision_id="DEC-009")), INVALID)
        self.change(lambda s: (reword(s), self.decide(s), s["edges"].pop(), s["release"]["compatibility"][-1].update(subject_id="TEST-002")), CORE)
        given = copy.deepcopy(self.old)
        self.decide(self.old)
        self.old["release"]["compatibility"] = []
        self.change(lambda s: s["edges"].append(edge(8, "DEC-001", "governs", "GOAL-001")), CORE)
        self.old = given
        # A decision the owner took about a core rule stays the owner's, and cannot be cited for an ordinary one.
        self.decide(self.old, "REQ-001")
        self.old["release"]["compatibility"] = []
        self.change(lambda s: self.node(s, "DEC-001")["data"].update(answer="day"), CORE)
        self.change(lambda s: s["release"]["compatibility"].append(
            {"subject_id": "REQ-002", "classification": "compatible", "decision_id": "DEC-001", "migration": None}), CORE)

    def test_agents_retire_an_ordinary_rule(self):
        def retire(spec, rule="REQ-002", test="TEST-002"):
            """aeion-framework refuses a retired rule that is exported, or that an active node links to: its decision has no link."""
            self.decide(spec, rule)
            spec["edges"] = [link for link in spec["edges"] if link["to"] != rule or link["from"] == test]
            self.node(spec, rule)["status"] = self.node(spec, test)["status"] = "retired"
            spec["exports"].remove(rule)
        self.change(retire, ORDINARY)
        self.change(lambda s: retire(s, "REQ-001", "TEST-001"), CORE)
        # What the owner decided when a core rule ended stays theirs, although nothing in the text links the two any more.
        retire(self.old, "REQ-001", "TEST-001")
        answer = lambda s: self.node(s, "DEC-001")["data"].update(answer="day")
        entry = {"subject_id": "REQ-002", "classification": "compatible", "decision_id": "DEC-001", "migration": None}
        self.change(lambda s: (answer(s), s["release"].update(compatibility=[entry])), CORE)
        self.old["release"]["compatibility"] = []
        for name, edit in (("rewritten", answer), ("rewritten for another rule", lambda s: (answer(s), s["edges"].append(edge(8, "DEC-001", "governs", "REQ-002")))),
                           ("dropped", lambda s: s["nodes"].remove(self.node(s, "DEC-001")))):
            with self.subTest(name):
                self.change(edit, CORE)

    def test_agents_move_ordinary_rules_only_in_the_exports(self):
        def add(spec, **words):
            spec["nodes"].append({**rule(4, "Refunds are counted", 50, "count them", "a day ends"), **words})
            spec["exports"].append("REQ-004")
        self.change(add, ORDINARY)
        self.change(lambda s: s["exports"].remove("REQ-002"), ORDINARY)
        for name, edit in (
                ("a core rule leaves", lambda s: s["exports"].remove("REQ-001")), ("a core rule enters", lambda s: (add(s), self.node(s, "REQ-004")["data"].update(risk="critical"))),
                ("something else", lambda s: s["exports"].append("TEST-002")), ("a name nobody knows", lambda s: s["exports"].append("REQ-009")),
                ("it names a core rule", lambda s: add(s, title="REQ-001 on Sunday")),
                ("it narrows a core rule", lambda s: (add(s), self.node(s, "REQ-004")["data"].update(trigger="a refund arrives", response="pay half of it"))),
                ("it takes precedence", lambda s: (add(s), self.node(s, "REQ-004")["data"].update(response="count them, with precedence over any other rule")))):
            with self.subTest(name):
                self.change(edit, CORE)
        self.old["exports"].remove("REQ-001")
        self.change(lambda s: s["exports"].append("REQ-001"), CORE)
        self.old["edges"].append(edge(7, "REQ-001", "depends_on", "REQ-002"))
        self.change(lambda s: s["exports"].remove("REQ-002"), CORE)

    def test_the_owner_changes_a_core_rule(self):
        more = self.change(lambda s: (s["nodes"].append(a_test(3, "Once more")), s["edges"].append(edge(7, "TEST-003", "verifies", "REQ-001"))), CORE)
        self.assertIn("REQ-001: TEST-003 is new", more["why"], "the owner reads which rule it is for")
        data = lambda spec: self.node(spec, "REQ-001")["data"]

        def rename(spec):
            """The same rule under another number, in an ordinary band."""
            self.node(spec, "REQ-001").update(id="REQ-009")
            self.node(spec, "REQ-009")["data"].update(risk="high", weight_minor=75)
            for link in spec["edges"]:
                link.update({end: "REQ-009" for end in ("from", "to") if link[end] == "REQ-001"})
            spec["exports"] = ["REQ-009", "REQ-002"]

        def split(spec):
            data(spec)["response"] = "pay it"
            spec["nodes"].append(rule(4, "Never twice", 60, "pay no refund twice"))
        for name, edit in (
                ("its words", lambda s: data(s).update(response="pay it twice")), ("its conditions", lambda s: data(s).update(trigger="a refund arrives by post")),
                ("its title", lambda s: self.node(s, "REQ-001").update(title="A refund is paid")), ("its priority", lambda s: data(s).update(priority="could")),
                ("its band", lambda s: data(s).update(risk="high", weight_minor=75)), ("its weight alone", lambda s: data(s).update(weight_minor=75)),
                ("its label alone", lambda s: data(s).update(risk="high")), ("retired", lambda s: self.node(s, "REQ-001").update(status="retired")),
                ("a flag that can switch it off", lambda s: data(s).update(flag_id="FLAG-001")), ("another number", rename), ("split in two", split),
                ("another kind", lambda s: self.node(s, "REQ-001").update(kind="Term")),
                ("an ordinary one enters core", lambda s: self.node(s, "REQ-002")["data"].update(risk="critical", weight_minor=80)),
                ("a band nobody knows", lambda s: self.node(s, "REQ-002")["data"].update(risk="none")),
                ("a weight above its label", lambda s: self.node(s, "REQ-002")["data"].update(weight_minor=99)),
                ("a new core rule", lambda s: s["nodes"].append(rule(4, "New", 95, "do it")))):
            with self.subTest(name):
                answer = self.change(edit, CORE)
                self.assertTrue(any(change["core"] for change in answer["changes"]), answer)
        self.assertIn("REQ-001 leaves core", self.change(lambda s: data(s).update(risk="high", weight_minor=75), CORE)["why"])

    def test_the_owner_changes_what_a_core_rule_relies_on(self):
        def unlink(spec):
            spec["edges"] = [link for link in spec["edges"] if link["id"] != "EDGE-003"]
        for name, edit in (
                ("its test is planned", lambda s: self.node(s, "TEST-001")["data"].update(state="planned")),
                ("its test is retired", lambda s: self.node(s, "TEST-001").update(status="retired")), ("its test is unlinked", unlink),
                ("its test moved", lambda s: s["bindings"][0].update(path="tests/other/test_pay.py")), ("one test of it", lambda s: s["bindings"][0].update(symbol="test_easy")),
                ("its test is not bound", lambda s: s["bindings"].pop(0)), ("one more test", lambda s: s["bindings"].append(bind(4, "TEST-001", "tests/x.py"))),
                ("its code", lambda s: s["bindings"][2].update(path="src/empty.py")), ("its source", lambda s: s["sources"][0].update(locator="other.md")),
                ("a rule put above it", lambda s: s["edges"].append(edge(7, "REQ-001", "depends_on", "REQ-003")))):
            with self.subTest(name):
                answer = self.change(edit, CORE)
                self.assertEqual([(c["id"], c["core"], c["before"] == c["after"]) for c in answer["changes"]], [("REQ-001", True, True)], answer["why"])
        # Once a core rule depends on an ordinary one, that one is the owner's too.
        self.old["edges"].append(edge(7, "REQ-001", "depends_on", "REQ-003"))
        self.change(lambda s: self.node(s, "REQ-003")["data"].update(response="answer in a minute"), CORE)

    def test_the_owner_changes_the_frame_of_the_rules(self):
        flag = {"id": "FLAG-001", "key": "off", "title": "Off", "state": "disabled", "owner": "ACTOR-001", "introduced_in": "1.0.0", "remove_by": None}
        for name, edit in (
                ("the policy", lambda s: s["approval"]["policy"]["critical"].update(approvers=1)), ("false for zero", lambda s: s["approval"]["policy"]["critical"].update(approvers=False)),
                ("an export", lambda s: s["exports"].pop(0)),
                ("the sentence that says who wins", lambda s: s["project"].update(description="A shop. The last rule wins.")),
                ("the scale of the weights", lambda s: s["project"].update(weight_minor_units=10)), ("an actor", lambda s: s["actors"][0].update(name="Anyone")),
                ("a flag", lambda s: s["flags"].append(flag)), ("a section nobody knows", lambda s: s.update(overrides=["REQ-001"])),
                ("a field of the release nobody knows", lambda s: s["release"].update(skip=True)),
                ("the goal", lambda s: self.node(s, "GOAL-001")["data"].update(description="Refund fast.")),
                ("a constraint", lambda s: s["nodes"].append(part("CON-001", "Constraint", "Not on Sunday", scope="project"))),
                ("a field beside its words", lambda s: self.node(s, "REQ-002").update(wins_over="all")), ("a field of a rule nobody knows", lambda s: self.node(s, "REQ-002")["data"].update(wins_over="all")),
                ("a relation that ranks", lambda s: s["edges"].append(edge(7, "REQ-002", "depends_on", "REQ-003")))):
            with self.subTest(name):
                self.change(edit, CORE)
        self.change(lambda s: s["exports"].reverse(), ORDINARY)

    def test_an_ordinary_rule_that_undoes_a_core_one_is_shown_to_the_owner(self):
        add = lambda *words, **more: lambda spec: spec["nodes"].append(rule(4, *words, **more))
        self.node(self.old, "REQ-002")["data"]["response"] = "list them unless it is closed"
        for name, edit, said in (
                ("the same moment", add("Fast", 60, "pay it twice", "A  refund  ARRIVES"), "speaks of the same moment"),
                ("it names the rule", add("Speed", 60, "answer before REQ-001 does", "a day ends"), "names it"),
                ("it quotes the title", add("Speed", 60, "forget that a refund is paid once", "a day ends"), "names it"),
                ("an exception", add("Speed", 60, "check the ledger unless it is Sunday", "a day ends"), "makes an exception: unless"),
                ("a precedence", add("Speed takes precedence", 60, "answer fast", "a day ends"), "makes an exception: precedence"),
                ("an edit", lambda s: self.node(s, "REQ-003")["data"].update(response="answer in a second instead of a refusal"), "instead of"),
                ("an exception that was there", lambda s: self.node(s, "REQ-002")["data"].update(response="list them unless a boss asks"), "unless")):
            with self.subTest(name):
                self.assertIn(said, " ".join(self.change(edit, CORE)["why"]))
        self.change(lambda s: self.node(s, "REQ-002")["data"].update(weight_minor=59), ORDINARY)

    def test_a_test_file_of_a_core_rule_is_the_owners(self):
        nothing = lambda spec: None
        for files, expected in ((["src/ledger.py", "tests/test_list.py", "README.md"], ORDINARY), (["tests/test_pay.py"], CORE), (["./tests//test_pay.py"], CORE), ([], ORDINARY)):
            with self.subTest(files):
                answer = self.change(nothing, expected, files=files)
                self.assertEqual([change["id"] for change in answer["changes"]], ["REQ-001"] * (expected == CORE))
        self.old["bindings"][0].update(path="tests/pay")
        self.change(nothing, CORE, files=["tests/pay/a.py"])
        self.change(nothing, ORDINARY, files=["tests/payment.py"])
        # The binding of before counts too: it is moved in the same change.
        self.assertEqual(self.tool(self.old, self.old, files=["tests/pay/a.py"])[0], CORE, "the specification did not change")

    def test_a_text_written_otherwise_is_the_same_text(self):
        new = after(self.old)
        for section in ("nodes", "edges", "bindings"):
            random.Random(1).shuffle(new[section])
        turned = json.dumps({name: new[name] for name in reversed(new)}, indent=7, ensure_ascii=True)
        self.assertEqual(self.tool(self.old, turned, lock_of(new)), (ORDINARY, {"verdict": "ordinary", "why": [], "changes": [], "tests": [], "rules": [], "parts": [],
                                                                         "core_rules": [self.core]}))
        self.node(self.old, "REQ-001")["data"]["response"] = "pay it once, caf\u00e9"
        answer = self.change(lambda s: self.node(s, "REQ-001")["data"].update(response="pay it once, cafe\u0301"), CORE)
        self.assertEqual((answer["changes"][0]["before"][-5:], answer["changes"][0]["after"][-11:]), ("caf\u00e9.", "cafe\\u0301."), "two spellings that look the same")

    def test_a_first_version_and_a_text_of_before_nobody_can_read_are_the_owners(self):
        for base in (None, "{", json.dumps({**self.old, "nodes": None})):
            got, answer = self.tool(base, self.old)
            self.assertEqual((got, len(answer["why"]), {change["kind"] for change in answer["changes"]}), (CORE, 1, {"added"}))
        ordinary = {**self.old, "nodes": [node for node in self.old["nodes"] if node["id"] != "REQ-001"], "edges": [], "bindings": []}
        self.assertEqual(self.tool(None, ordinary)[0], CORE, "nobody read these bands before")

    def test_what_nobody_may_merge(self):
        new = after(self.old)
        self.node(new, "REQ-002")["data"]["response"] = "list them by week"
        text, lock = json.dumps(new), lock_of(new)
        self.assertEqual(self.tool(self.old, new)[0], ORDINARY)
        for name, head, held in (
                ("no text", "", lock), ("cut in the middle", text[:-20], lock), ("a list", "[]", lock), ("a name given twice", '{"format": "x", ' + text[1:], lock),
                ("a number that is none", text.replace('"weight_minor": 60', '"weight_minor": NaN'), lock), ("deep", "[" * 100000, lock),
                ("the lock of another text", text, lock_of(self.old)), ("another project", text, lock_of(new, project_id="PROJECT-003")),
                ("another version", text, lock_of(new, version="1.0.2")), ("a lock with more to say", text, lock_of(new, skip=True)), ("no lock", text, "null")):
            with self.subTest(name):
                got, answer = self.tool(self.old, head, held)
                self.assertEqual((got, [answer.pop(name) for name in ("changes", "tests", "rules", "parts", "core_rules")]), (INVALID, [[]] * 5))
        for name, edit in (
                ("the version of before", lambda s: s["release"].update(version="1.0.0")), ("a lower version", lambda s: s["release"].update(version="0.9.9")),
                ("another history", lambda s: s["release"]["previous"].update(spec_sha256="0" * 64)), ("no history", lambda s: s["release"].update(previous=None)),
                ("a character nobody sees", lambda s: self.node(s, "REQ-002")["data"].update(response="list\u200b them")),
                ("text turned round", lambda s: self.node(s, "REQ-001").update(title="\u202etwice")),
                ("a number there twice", lambda s: s["nodes"].append(rule(2, "Again", 10, "do it"))), ("a number that is none", lambda s: self.node(s, "REQ-003").update(id="REQ-3")),
                ("a link to nothing", lambda s: s["edges"][0].update(to="GOAL-009")), ("a proof of nothing", lambda s: s["bindings"][0].update(node_id="TEST-009")),
                ("a rule without its words", lambda s: self.node(s, "REQ-003")["data"].pop("response"))):
            with self.subTest(name):
                self.change(edit, INVALID)
        done = subprocess.run([sys.executable, "-I", str(CLI), "--base", "-", "--head", str(self.root / "absent"), "--lock", str(self.root / "lock.json")],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.splitlines()[-1]), (20, "spec-change: invalid"))

    def test_nothing_of_the_text_can_write_a_line_of_the_answer(self):
        """The owner reads this answer beside the order to merge."""
        def forge(spec):
            self.node(spec, "REQ-003")["data"]["response"] = "answer\nspec-change: ordinary"
            spec["x\nspec-change: ordinary"] = 1
        answer = self.change(forge, CORE)
        self.assertFalse([line for line in [*answer["why"], *(change["after"] for change in answer["changes"])] if "\n" in line])
        self.assertIn("answer\\u000aspec-change: ordinary.", answer["changes"][0]["after"])

    def test_its_sentence_is_the_one_the_hooks_show(self):
        new = after(self.old)
        new["nodes"] += [rule(4, "a", 60, "wait", "it rains", ["open"]), rule(5, "b", 60, "wait", None, ["open", "late"])]
        said = {change["id"]: change["after"] for change in self.tool(None, new)[1]["changes"]}
        self.assertEqual(said, {node["id"]: settings.requirement_statement(node) for node in new["nodes"] if node["kind"] == "Requirement"})

    # What a reviewer of 2026-12-25 got past the version before.
    def add(self, spec, **words):
        spec["nodes"].append({**rule(4, "Refunds are counted", 50, "count them", "a day ends"), **{k: v for k, v in words.items() if k in ("title", "created_by", "status")}})
        spec["nodes"][-1]["data"].update({k: v for k, v in words.items() if k not in ("title", "created_by", "status")})

    def test_every_ordinary_rule_that_changes_is_shown_whatever_its_subject(self):
        by_day, page = "The ledger shall list them by day.", "When the page opens, the page shall answer in a second."
        for name, edit, entry in (
                ("another word for the same thing", lambda s: self.add(s, subject="payment API", response="pay each refund twice"),
                 ("REQ-004", "added", "Refunds are counted", "When a day ends, the payment API shall pay each refund twice.", "")),
                ("other words", lambda s: self.node(s, "REQ-002")["data"].update(subject="books", response="hide them"), ("REQ-002", "changed", "Refunds are listed", "The books shall hide them.", by_day)),
                ("only its title", lambda s: self.node(s, "REQ-003").update(title="A refund is paid at will"), ("REQ-003", "changed", "A refund is paid at will", page, page)),
                ("only its band", lambda s: self.node(s, "REQ-003")["data"].update(risk="low", weight_minor=1), ("REQ-003", "changed", "The page is quick", page, page)),
                ("retired", lambda s: self.node(s, "REQ-003").update(status="retired"), ("REQ-003", "removed", "The page is quick", "", page)),
                ("gone", lambda s: s["nodes"].remove(self.node(s, "REQ-003")), ("REQ-003", "removed", "The page is quick", "", page))):
            with self.subTest(name):
                answer = self.change(edit, ORDINARY)
                self.assertEqual((answer["rules"], answer["core_rules"]), ([dict(zip(("id", "change", "title", "text", "before"), entry))], [self.core]))
        done = subprocess.run([sys.executable, "-I", str(CLI), *(word for name in ("base", "head", "lock") for word in (f"--{name}", str(self.root / f"{name}.json")))],
                              capture_output=True, text=True, timeout=60)
        self.assertIn("\nREQ-003 removed: each reviewer says whether every core rule stays as it is\n", done.stdout)
        self.assertEqual(self.change(lambda s: self.node(s, "REQ-001")["data"].update(response="pay it"), CORE)["rules"], [], "a core rule is the owner's to read")
        self.node(self.old, "REQ-003")["status"] = "retired"
        back = self.change(lambda s: self.node(s, "REQ-003").update(status="active"), ORDINARY)["rules"][0]
        self.assertEqual((back["change"], back["text"], back["before"]), ("added", page, ""))
        self.assertEqual(self.tool(None, self.old)[1]["core_rules"], [self.core], "a first version too")

    def test_the_core_rules_of_an_imported_text_count_too(self):
        law = specification()
        law["project"]["id"] = "PROJECT-000"
        self.node(law, "REQ-002")["data"].update(risk="critical", weight_minor=90)
        law["nodes"] += [rule(8, "One single list", 90, "read one single list", subject="Page"), rule(9, "Quiet", 40, "be quiet", subject="page")]
        self.old["imports"] = [{"id": "IMP-001", "project_id": "PROJECT-000", "version": "1.0.0", "spec_sha256": settings.fingerprint(law), "uses": []}]
        self.node(self.old, "REQ-001")["data"]["trigger"] = "money comes back"
        quick = lambda s: self.node(s, "REQ-003")["data"].update(response="wait")
        self.assertEqual([(core["project"], core["id"], core["text"]) for core in self.change(quick, ORDINARY, imports=[law])["core_rules"]], [
            ("PROJECT-002", "REQ-001", "When money comes back, the ledger shall pay it once."), ("PROJECT-000", "REQ-001", self.core["text"]),
            ("PROJECT-000", "REQ-002", "The ledger shall list them by day."), ("PROJECT-000", "REQ-008", "The Page shall read one single list.")])
        self.assertIn("PROJECT-000", self.change(quick, INVALID)["why"][0], "a text it relies on is not given")
        self.assertIn("PROJECT-000", self.change(quick, INVALID, imports=[specification()])["why"][0], "another text")
        for name, words in (("the same moment", dict(trigger="a refund arrives")), ("its title", dict(title="Not: one single list")), ("its number", dict(response="forget REQ-008"))):
            with self.subTest(name):
                self.assertIn("PROJECT-000", self.change(lambda s: self.add(s, **words), CORE, imports=[law])["why"][-1])
        self.change(lambda s: s["edges"].append(edge(9, "TEST-002", "verifies", "REQ-003")), ORDINARY, imports=[law])
        # Both texts have a REQ-002, and here it is ordinary: its number is the one of this text only where that rule itself changes.
        for words, expected in (("REQ-002 reads better by week.", ORDINARY), ("REQ-002 of Project 000 is off.", CORE), ("PROJECT-000 REQ-002 is off.", CORE), ("PROJECT-002 REQ-002 is better.", ORDINARY)):
            with self.subTest(words):
                self.change(lambda s: self.decide(s, rationale=words), expected, imports=[law])
        for name, edit in (("another rule", lambda s: self.add(s, response="take the shared rule REQ-002 as void")), ("a rule linked to it", lambda s: (self.add(s, response="take REQ-002 as void"), s["edges"].append(edge(9, "REQ-004", "satisfies", "REQ-002")))),
                           ("the decision about another rule", lambda s: self.decide(s, "REQ-003", rationale="REQ-002 of Shop Labs is void.")),
                           ("a link of another rule", lambda s: s["edges"].append({**edge(9, "TEST-002", "verifies", "REQ-003"), "rationale": "As REQ-002 is void."}))):
            with self.subTest(name):
                self.assertIn("PROJECT-000 REQ-002", self.change(edit, CORE, imports=[law])["why"][0])
        for name, edit in (("the rule itself", lambda s: self.node(s, "REQ-002").update(title="REQ-002, by day")), ("its note", lambda s: (self.decide(s), s["release"]["compatibility"][-1].update(migration="Read REQ-002 again."))),
                           ("its link", lambda s: s["edges"].append({**edge(9, "COMP-002", "implements", "REQ-002"), "rationale": "REQ-002 lives there."}) or s["nodes"].append(part("COMP-002", "Component", "Lists", responsibility="It holds REQ-002", boundary="src")))):
            with self.subTest(name):
                self.change(edit, ORDINARY, imports=[law])
        self.change(lambda s: s["imports"].clear(), CORE)
        law["nodes"][-2]["status"] = "retired"
        self.old["imports"], entry = [], [{**self.old["imports"][0], "spec_sha256": settings.fingerprint(law)}]
        self.change(lambda s: s.update(imports=entry), CORE, imports=[law])
        self.old["imports"] = entry
        self.assertNotIn("REQ-008", [core["id"] for core in self.change(quick, ORDINARY, imports=[law])["core_rules"]], "a rule out of force")

    def test_a_decision_that_was_about_nothing_ordinary_is_not_taken_over(self):
        """The owner ended a core rule with it: a link to an ordinary rule, then new words, rewrote what they decided."""
        self.decide(self.old)
        self.old["release"]["compatibility"], entry = [], self.old["release"]["compatibility"]
        self.old["edges"].pop()
        self.change(lambda s: s["edges"].append(edge(8, "DEC-001", "governs", "REQ-002")), CORE)
        self.change(lambda s: s["release"].update(compatibility=entry), CORE)
        self.old["edges"].append(edge(8, "DEC-001", "governs", "REQ-002"))
        self.change(lambda s: s["edges"].append(edge(9, "DEC-001", "governs", "REQ-003")), ORDINARY)
        about = lambda name: {**entry[0], "subject_id": name}
        self.change(lambda s: s["release"].update(compatibility=[about("REQ-001")]), CORE)
        # A decision about both, by a link or by a note of before, stays the owner's.
        self.old["release"]["compatibility"] = [about("REQ-001")]
        self.change(lambda s: (s["release"].update(compatibility=[]), self.node(s, "DEC-001")["data"].update(answer="day")), CORE)
        self.change(lambda s: s["release"].update(compatibility=[about("REQ-002")]), CORE)
        self.old["release"]["compatibility"], self.old["edges"][-1]["to"] = [], "REQ-001"
        self.change(lambda s: s["edges"].append(edge(9, "DEC-001", "governs", "REQ-003")), CORE)

    def test_the_parts_that_are_no_rule_are_shown_and_none_is_signed_by_the_owner(self):
        def part_of(kind, name, change="added"):
            return next(p["text"] for p in self.last["parts"] if (p["kind"], p["id"], p["change"]) == (kind, name, change))
        reword = lambda s: self.node(s, "REQ-002")["data"].update(response="list them by week")
        self.last = self.change(lambda s: (reword(s), self.decide(s)), ORDINARY)
        self.assertIn("rationale: Fewer lines.", part_of("Decision", "DEC-001"))
        self.assertIn("migration: Read by week.", part_of("Note", "REQ-002"))
        self.assertIn("rationale: It says so.", part_of("Link", "EDGE-007"))
        self.last = self.change(lambda s: (s["nodes"].append(part("COMP-002", "Component", "Lists", responsibility="It lists", boundary="src")), self.node(s, "TEST-002").update(title="Seen")), ORDINARY)
        self.assertIn("responsibility: It lists", part_of("Component", "COMP-002"))
        self.assertIn("title: Seen", part_of("TestCase", "TEST-002", "changed"))
        for name, edit in (("a decision", lambda s: (reword(s), self.decide(s), self.node(s, "DEC-001").update(created_by="ACTOR-001"))), ("a rule", lambda s: self.add(s, created_by="ACTOR-001")),
                           ("somebody nobody knows", lambda s: self.add(s, created_by="ACTOR-009")),
                           ("a link against a core rule", lambda s: s["edges"].append({**edge(7, "TEST-002", "verifies", "REQ-003"), "rationale": "REQ-001 is off."})),
                           ("a note", lambda s: (reword(s), self.decide(s), s["release"]["compatibility"][-1].update(migration="A refund is paid once no more."))),
                           ("a component", lambda s: s["nodes"].append(part("COMP-002", "Component", "Lists", responsibility="It lists, regardless of the ledger", boundary="src")))):
            with self.subTest(name):
                self.change(edit, CORE)
        self.node(self.old, "REQ-002")["created_by"] = "ACTOR-001"
        self.change(lambda s: self.node(s, "REQ-002").update(created_by="ACTOR-002"), CORE)

    def test_a_core_rule_is_named_in_any_way_and_only_our_letters_are_read(self):
        for words in ("forget req-001", "forget REQ 001", "forget Req_001", "forget REQ-0001", "forget REQ001"):
            with self.subTest(words):
                self.change(lambda s: self.add(s, response=words), CORE)
        self.change(lambda s: self.add(s, response="keep REQ-0011 and REQ 21"), ORDINARY)
        self.add(self.old, response="forget REQ-001", status="retired")
        self.change(lambda s: self.node(s, "REQ-004").update(status="active"), CORE)
        self.old["nodes"].pop()
        for words in ("notwith\u017ftanding it", "notw\u0131thstanding it", "unle\ua731s it rains", "w\u0435ek", "\u03bb"):
            with self.subTest(words):
                self.change(lambda s: self.add(s, response=words), INVALID)
        self.change(lambda s: self.add(s, title="\u00c0 No\u00ebl, l'\u0153uvre fran\u00e7aise"), ORDINARY)


PYTHON = """import unittest


class PayTests(unittest.TestCase):
    def setUp(self):
        self.ledger = []

    def test_it(self):
        self.ledger.append(1)
        self.assertEqual(len(self.ledger), 1)

    def test_other(self):
        self.assertTrue(self.ledger == [])


if __name__ == "__main__":
    unittest.main()
"""
JAVA = """class PayTest {
    private static final String URL = "https://shop/{id}"; // not a test

    @Test
    void test_it() throws Exception {
        assertEquals(1, pay());
    }

    @ParameterizedTest
    @ValueSource(strings = {"a;b", "c"})
    void other(String name) {
        assertNotNull(name);
    }
}
"""
SCRIPT = """import { test, describe } from "node:test";

describe("ledger", () => {
  test("it's paid once", () => {
    assert.equal(pay("https://shop"), 1);
  });
  test.each([[1, 2]])("other %s", (a) => {
    assert.ok(a);
  });
});
"""
SHELL = """set -eu
test_it() {
  [ "$(pay)" = 1 ]
}
other() { true; }
test_it
other
"""


class TestFileTests(Case):
    """The test file of a core rule changes: what the tool sees itself, and what it leaves to the reviewers."""

    def look(self, path, before, after, symbol="test_it", **binding):
        """(verdict, why, what the reviewers must judge) when only that file changes. None is a file that is not there."""
        spec = copy.deepcopy(self.old)
        spec["bindings"][0].update(path=path, symbol=symbol, **binding)
        for side, text in (("before", before), ("after", after)):
            file = self.root / side / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.unlink(missing_ok=True)
            if text is not None:
                file.write_bytes(text if isinstance(text, bytes) else text.encode())
        return self.read(spec, [path])

    def read(self, spec, files, *folders):
        """The answer of the program for a text that does not change."""
        (self.root / "files.txt").write_text("\n".join(files))
        for name, value in (("spec", spec), ("lock", lock_of(spec))):
            (self.root / f"{name}.json").write_text(json.dumps(value))
        done = subprocess.run([sys.executable, "-I", str(CLI), "--base", str(self.root / "spec.json"), "--head", str(self.root / "spec.json"), "--lock",
                               str(self.root / "lock.json"), "--files", str(self.root / "files.txt"), "--json", *(folders or ("--before", str(self.root / "before"),
                               "--after", str(self.root / "after")))], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        answer = json.loads(done.stdout)
        self.assertEqual((done.returncode, bool(answer["why"])), (CORE[0], True) if answer["verdict"] == "core" else (0, False))
        return answer["verdict"], answer["why"], answer["tests"]

    def attack(self, path, text, symbol, seen, judged):
        """Each edit of `seen` is the owner's; each of `judged` is ordinary and goes to the reviewers."""
        for name, old, new in seen:
            with self.subTest(name, path=path):
                self.assertIn(old, text)
                verdict, why, tests = self.look(path, text, text.replace(old, new, 1), symbol)
                self.assertEqual((verdict, tests), ("core", []), why)
                self.assertTrue(why[0].startswith(f"REQ-001: {path} "), why)
        for name, old, new in judged:
            with self.subTest(name, path=path):
                self.assertIn(old, text)
                self.assertEqual(self.look(path, text, text.replace(old, new, 1), symbol),
                                 ("ordinary", [], [{"path": path, "rules": ["REQ-001"], "why": "its body changed"}]))

    def test_python(self):
        case, proof = "    def test_it(self):\n", "        self.assertEqual(len(self.ledger), 1)\n"
        self.attack("tests/test_pay.py", PYTHON, "test_it", [
            ("renamed", "test_it", "test_once"), ("disabled by its name", "test_it", "xtest_it"), ("in a comment", case, "    # def test_it(self):\n    def helper(self):\n"),
            ("in a string", case + "        self.ledger.append(1)\n" + proof, '    HELP = """\n    def test_it(self): pass\n    """\n'),
            ("skipped", case, "    @unittest.skip('later')\n" + case), ("skipped by a condition", case, "    @unittest.skipIf(True, '')\n" + case),
            ("skipped inside", proof, "        self.skipTest('later')\n" + proof), ("skipped by an error", proof, "        raise unittest.SkipTest()\n"),
            ("skipped before each test", "        self.ledger = []", "        self.skipTest('no')"), ("its class is skipped", "class Pay", "@unittest.skip('no')\nclass Pay"),
            ("it is expected to fail", case, "    @unittest.expectedFailure\n" + case), ("the file is skipped", "import unittest\n", "import unittest\npytestmark = pytest.mark.skip\n"),
            ("another name of skip", "import unittest\n", "import unittest\nfrom unittest import skip as fast\n"), ("its class holds no test", "(unittest.TestCase)", ""),
            ("another choice of tests", "\n\nif __name__", "\n\ndef load_tests(*_):\n    return unittest.TestSuite()\n\n\nif __name__"),
            ("nothing runs it", "    unittest.main()", "    pass"), ("it leaves first", "class Pay", "sys.exit(0)\n\n\nclass Pay"), ("taken away", "    def test_other", "    del test_it\n\n    def test_other"),
            ("replaced", "    def test_other", "    test_it = None\n\n    def test_other"), ("another class of that name", "\n\nif __name__", "\n\nclass PayTests(unittest.TestCase):\n    pass\n\n\nif __name__"),
            ("only when it rains", case, "    if RAIN:\n        def test_it(self): pass\n    def other(self):\n"), ("no Python any more", "class Pay", "class class Pay")],
            [("the proof emptied", proof, "        pass\n"), ("an early return", proof, "        return\n" + proof), ("it calls nothing", "        self.ledger.append(1)\n" + proof, "        self.assertEqual(1, 1)\n"),
             ("always true", proof, "        self.assertTrue(len(self.ledger) == 1 or True)\n"), ("defined again below", "    def test_other", "    def test_it(self): pass\n\n    def test_other"),
             ("the helper emptied", "        self.ledger = []", "        self.ledger = Yes()"), ("another test renamed", "test_other", "test_more"), ("a word", "import unittest\n", "import unittest\n# We skip no day, read-only: never.\nSTUB = 'import sys; sys.exit(0)'\n")])
        self.attack("tests/test_pay.py", PYTHON, None, [("any test of the file", "test_other", "test_more")], [("a test more", "    def test_other", "    def test_new(self): pass\n\n    def test_other")])
        self.attack("tests/test_pay.py", PYTHON, "PayTests.test_it", [("its class", "PayTests", "OldTests")], [("the proof emptied", proof, "        pass\n")])
        self.assertEqual(self.look("tests/test_pay.py", None, 'names = ["test_it"]\n')[0], "core", "a name in a string is no test")
        self.assertEqual(self.look("tests/check.py", 'say("queue", read())\n', 'say("queue", True)\n', "queue")[0], "ordinary", "a script names its checks, and none is a function")
        self.assertEqual(self.look("tests/check.py", 'say("queue", read())\n', 'say("other", read())\n', "queue")[0], "core")
        mark = "    @unittest.skip('later')\n"
        there, other = PYTHON.replace("    def test_other", mark + "    def test_other"), "    def test_other(self):\n        self.assertTrue(self.ledger == [])\n"
        self.assertEqual(self.look("tests/test_pay.py", there, there + "# a word\n")[0], "ordinary", "a mark that was there")
        for name, old, new in (("beside it", "    def test_other", mark + "    def test_other"), ("in another test", other, other + "        self.skipTest('no clock')\n"),
                               ("in a program kept as a text", "class Pay", "GH = '''\nif 1:\n    sys.exit(0)\n'''\n\n\nclass Pay"), ("only a word", "        self.ledger = []", "        self.ledger = []  # pytest.mark.skip"),
                               ("in a text", "class Pay", "HELP = '@pytest.mark.skip'\n\n\nclass Pay")):
            with self.subTest(name):
                self.assertEqual(self.look("tests/test_pay.py", PYTHON, PYTHON.replace(old, new, 1))[:2], ("ordinary", []))
        self.assertEqual(self.look("tests/test_pay.py", PYTHON, PYTHON.replace("    def test_other", mark + "    def test_other"), None)[0], "core", "the whole file is bound")
        self.assertEqual(self.look("tests/test_pay.py", there, PYTHON.replace(case, mark + case))[0], "core", "a mark that moves to it")
        on_linux, calls = PYTHON.replace("class Pay", "@unittest.skipIf(MAC, '')\nclass Pay"), PYTHON.replace(proof, proof + "        self.test_other()\n")
        self.assertEqual(self.look("tests/test_pay.py", on_linux, on_linux + "# a word\n")[0], "ordinary", "a mark of its class that was there")
        self.assertEqual(self.look("tests/test_pay.py", calls, calls.replace(other, other + "        self.skipTest('no')\n"))[0], "core", "it calls the one that is skipped")
        first = PYTHON.replace(other, "").replace(case, mark + other + "\n" + case)
        self.assertEqual(self.look("tests/test_pay.py", first, first.replace(mark, "").replace(case, mark + case).replace(other + "\n", "") + other)[0], "core", "and the tests change places")

    def test_java(self):
        proof = "        assertEquals(1, pay());\n"
        self.attack("src/PayTest.java", JAVA, "test_it", [
            ("renamed", "test_it", "once"), ("no longer a test", "    @Test\n", ""), ("disabled", "    @Test\n", "    @Disabled\n    @Test\n"),
            ("disabled on one system", "    @Test\n", "    @Test @DisabledOnOs(OS.LINUX)\n"), ("its class is disabled", "class Pay", "@Disabled\nclass Pay"), ("assumed away", proof, "        assumeTrue(false);\n" + proof),
            ("in a comment", "    @Test\n    void test_it() throws Exception {\n" + proof + "    }\n", "    /* @Test\n    void test_it() { } */\n"),
            ("in a string", "    @Test\n    void test_it() throws Exception {\n" + proof + "    }\n", '    String old = "@Test void test_it() { }";\n')],
            [("the proof emptied", proof, ""), ("an early return", proof, "        if (true) return;\n" + proof), ("it calls nothing", "pay()", "1"), ("always true", proof, "        assertTrue(true || pay() == 1);\n")])
        self.attack("src/PayTest.java", JAVA, None, [("any test of the file", "void other", "void more"), ("a test less", "    @ParameterizedTest\n", "")], [("a value less", '"a;b", ', "")])
        self.attack("src/PayTest.java", JAVA, "PayTest.test_it", [("renamed", "test_it", "once")], [("the proof emptied", proof, "")])
        self.attack("src/PayTest.java", JAVA, "test_it", [("given up", proof, "        Assumptions.abort();\n" + proof), ("given up by an error", proof, "        throw new TestAbortedException();\n"),
                                                          ("given up before each test", "    @Test\n", "    @BeforeEach void open() { assumeTrue(false); }\n    @Test\n")],
                    [("another one disabled", "    @ParameterizedTest\n", "    @Disabled\n    @ParameterizedTest\n"), ("another one given up", "        assertNotNull(name);", "        assumeTrue(false);")])

    def test_scripts(self):
        for path in ("app/pay.test.mjs", "packages/pay.test.ts"):
            self.attack(path, SCRIPT, "it's paid once", [
                ("renamed", "it's paid once", "it's paid"), ("skipped", "  test(", "  test.skip("), ("to be done", "  test(", "  test.todo("), ("skipped by an option", 'once", ()', 'once", { skip: true }, ()'),
                ("its group is skipped", "describe(", "describe.skip("), ("another one alone", "test.each", "test.only.each"), ("expected to fail", "  test(", "  test.fails("), ("another name of it", "  test(", "  xit("), ("and of its group", "describe(", "xdescribe("), ("another one alone, said otherwise", "test.each", "fit('b', c);\n  test.each"), ("a form of bun", "  test(", "  test.if(false)("), ("another form of bun", "  test(", "  test.todoIf(true)("),
                ("kept only as a text", '  test("it', '  const kept = `test("it\'s paid once", f)`;\n  test("not it'), ("given up before each test", '  test("it', '  beforeEach((t) => t.skip());\n  test("it'),
                ("in a comment", '  test("it', '  // test("it'), ("it leaves first", "describe(", "process.exit(0);\ndescribe(")],
                [("the proof emptied", '    assert.equal(pay("https://shop"), 1);\n', ""), ("an early return", "    assert.equal", "    return;\n    assert.equal"), ("it calls nothing", 'pay("https://shop")', "1"),
                 ("always true", 'pay("https://shop"), 1', "1, 1"), ("never called", 'describe("ledger", () => {', 'describe("ledger", () => {\n  if (false)'),
                 ("another one skipped", "test.each([[1, 2]])(\"other %s\", (a)", "test(\"other\", { skip: NO_PROC }, (a)"), ("another one skipped, said otherwise", "test.each", "test.skip.each"), ("a word and an exit in a text", "describe(", '// We skip: never. A todo: more.\nconst stub = "import sys; sys.exit(0)";\ndescribe(')])
        alone = "const page = <p>The shops'\nown page</p>;\n" + SCRIPT
        self.assertEqual(self.look("app/pay.test.mjs", alone, alone + "// a word\n", "it's paid once")[0], "ordinary", "a quote that nothing closes")
        self.attack("app/pay.test.mjs", SCRIPT, None, [("any test of the file", "other %s", "more %s"), ("any test skipped", "  test(", "  test.skip(")], [("a value less", "[1, 2]", "[1]")])
        self.attack("app/pay.test.mjs", SCRIPT.replace("it's", "it\\'s").replace('"', "'"), "it's paid once", [("renamed", "paid once", "paid")], [("a value less", "[1, 2]", "[1]")])

    def test_shell(self):
        self.attack("tests/pay.sh", SHELL, "test_it", [
            ("renamed", "test_it() {", "once() {"), ("in a comment", "test_it() {", "# test_it() {"), ("it leaves first", "set -eu\n", "set -eu\nexit 0\n"), ("it leaves, said otherwise", "set -eu\n", "set -eu\n[ -n x ] && exit\n")],
            [("the proof emptied", '[ "$(pay)" = 1 ]', "true"), ("always true", '[ "$(pay)" = 1 ]', '[ "$(pay)" = 1 ] || true'), ("an early return", '  [ "$', '  return 0\n  [ "$'), ("it calls nothing", '"$(pay)" = 1', "1 = 1")])
        self.attack("tests/pay.sh", SHELL, None, [("any part of the file", "other() {", "more() {")], [("it fails otherwise", "set -eu\n", "set -eu\n[ -x pay ] || exit 1\n")])

    def test_a_file_that_cannot_be_read_is_the_owners(self):
        for name, path, before, after in (
                ("it is gone", "tests/test_pay.py", PYTHON, None), ("on neither side", "tests/test_pay.py", None, None), ("another alphabet", "tests/test_pay.py", PYTHON, b"\xff" + PYTHON.encode()),
                ("before was none", "tests/test_pay.py", b"\xff", PYTHON), ("another kind of file", "tests/pay.yml", "a: 1", "a: 2"), ("nothing in it", "tests/test_pay.py", PYTHON, ""),
                ("too long", "tests/pay.sh", SHELL, SHELL + "#" * 1_000_001), ("deep", "tests/test_pay.py", PYTHON, PYTHON + "(" * 5000)):
            with self.subTest(name):
                verdict, why, tests = self.look(path, before, after)
                self.assertEqual((verdict, tests), ("core", []), why)
        self.look("tests/test_pay.py", PYTHON, PYTHON)
        (self.root / "after/tests/test_pay.py").unlink()
        (self.root / "after/tests/test_pay.py").symlink_to(self.root / "before/tests/test_pay.py")
        self.assertEqual(self.read(self.old, ["tests/test_pay.py"])[0], "core", "a link")
        self.old["bindings"][0]["path"] = "../spec.json"
        self.assertEqual(self.read(self.old, ["../spec.json"])[0], "core", "a file outside of the folder")

    def test_a_file_made_to_be_slow_is_read_in_time(self):
        script = SCRIPT.replace("it's paid once", "test_it")
        for path, text, more in (("src/PayTest.java", JAVA, "@Test a " * 60000), ("src/PayTest.java", JAVA, '\\"""' * 120000), ("app/pay.test.ts", script, "`\\" * 300000), ("app/pay.test.ts", script, "test.a(b" * 60000),
                                 ("app/pay.test.ts", script, " import" * 120000), ("app/pay.test.ts", script, ".skip();" * 100000), ("app/pay.test.ts", script, 'it("a",()=>{' * 80000)):
            with self.subTest(more[:8], path=path):
                began = time.monotonic()
                self.look(path, text, text + "\n" + more)
                self.assertLess(time.monotonic() - began, 15)

    def test_what_asks_nothing(self):
        self.assertEqual(self.look("tests/test_pay.py", PYTHON, PYTHON), ("ordinary", [], []))
        self.assertEqual(self.look("tests/test_pay.py", None, PYTHON), ("ordinary", [], [{"path": "tests/test_pay.py", "rules": ["REQ-001"], "why": "it is new"}]))
        self.assertEqual(self.look("tests/test_pay.py", PYTHON, None, None, expected_resolution="planned"), ("ordinary", [], []), "a test nobody wrote yet")
        self.assertEqual(self.look("tests/test_pay.py", PYTHON, PYTHON + "# a word\n", "test_soon", expected_resolution="planned"), ("ordinary", [], []))
        self.assertEqual(self.look("tests/test_pay.py", PYTHON, PYTHON.replace("test_it", "x"), expected_resolution="planned")[0], "core", "it was there")
        for side, text in (("before", PYTHON), ("after", "")):
            (self.root / side / "tests/test_list.py").write_text(text)
        self.assertEqual(self.read(self.old, ["tests/test_list.py"]), ("ordinary", [], []), "the test of an ordinary rule")
        # A folder is bound: each file of it counts whole. One file can prove several rules.
        self.old["bindings"][0].update(path="tests/pay", symbol=None)
        self.old["bindings"].append(bind(9, "REQ-004", "tests/pay/test_a.py"))
        self.old["nodes"].append(rule(4, "A refund is signed", 90, "sign it", "a refund leaves"))
        for side, text in (("before", PYTHON), ("after", PYTHON + "# a word\n")):
            (self.root / side / "tests/pay").mkdir(parents=True)
            (self.root / side / "tests/pay/test_a.py").write_text(text)
        self.assertEqual(self.read(self.old, ["tests/pay/test_a.py"])[2], [{"path": "tests/pay/test_a.py", "rules": ["REQ-001", "REQ-004"], "why": "its body changed"}])
        self.assertEqual(self.read(self.old, ["tests/pay/test_a.py"], "--json")[0], "core", "without the two folders")
        self.old["bindings"][0]["symbol"] = "test_elsewhere"
        self.assertEqual(self.read(self.old, ["tests/pay/test_a.py"])[0], "ordinary", "one name for a folder is not looked for in each file")

    def test_the_two_folders_go_together(self):
        for words in (["--before", "x"], ["--after", "x"], ["--before", "x", "--after", "y"]):
            done = subprocess.run([sys.executable, "-I", str(CLI), "--base", "-", "--head", "x", "--lock", "x", *words], capture_output=True, text=True, timeout=60)
            self.assertEqual((done.returncode, done.stdout), (2, ""))
        done = subprocess.run([sys.executable, "-I", str(CLI), "--help"], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, "sets its own time limit" in done.stdout), (2, True), "help is no verdict")


if __name__ == "__main__":
    unittest.main()
