# The wire contract: every command, topic and error code a client can rely on.
# contract.json is the record. A client in another repo (Slate, push-manager)
# breaks when an entry goes away, so a removal or a rename needs a new PROTOCOL.
# After adding a command, topic or error code on purpose, add it to the file.
import ast
import glob
import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from fakes import FakeSong  # noqa: E402
from PushHack import protocol, server  # noqa: E402
from PushHack import ns as namespaces  # noqa: E402
from PushHack.hub import Hub  # noqa: E402
from PushHack.registry import Registry  # noqa: E402

# Which argument of a call holds an error code.
CODE_ARG = {"bad": 0, "CommandError": 0, "err": 1, "to_int": 1, "to_float": 1}


def contract():
    with open(os.path.join(ROOT, "contract.json")) as f:
        return json.load(f)


def strings(node):
    return {n.value for n in ast.walk(node)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def codes_in_source():
    """The error codes the script can send, read from its source."""
    found = {json.loads(server.OLD_PROTOCOL_REPLY)["error"]}
    for path in glob.glob(os.path.join(ROOT, "PushHack", "**", "*.py"), recursive=True):
        with open(path) as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                name = getattr(n.func, "id", getattr(n.func, "attr", None))
                i = CODE_ARG.get(name)
                if i is not None and len(n.args) > i:
                    found |= strings(n.args[i])
            elif isinstance(n, ast.FunctionDef) and n.name in CODE_ARG:
                for d in n.args.defaults:
                    found |= strings(d)
            elif isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "code":
                if isinstance(n.value, ast.IfExp):
                    found |= strings(n.value.body) | strings(n.value.orelse)
            elif isinstance(n, ast.FunctionDef) and n.name == "load":
                for r in ast.walk(n):
                    if isinstance(r, ast.Return) and r.value is not None:
                        found |= strings(r.value)
    return found


class ContractTest(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.want = contract()
        self.sent = []
        self.hub = Hub(FakeSong, lambda c, t: self.sent.append(json.loads(t)))

    def test_protocol(self):
        self.assertEqual(protocol.PROTOCOL, self.want["protocol"])

    def test_commands(self):
        got = {}
        for ns, cmd in self.hub.registry._commands:
            got.setdefault(ns, []).append(cmd)
        self.assertEqual({k: sorted(v) for k, v in got.items()}, self.want["commands"])

    def test_builtins_answer(self):
        for cmd in self.want["builtin"]:
            self.sent = []
            self.hub.on_line("A", json.dumps({"id": 1, "cmd": cmd, "topics": []}).encode())
            self.assertTrue(self.sent[0]["ok"], cmd)

    def test_topics_and_their_intervals(self):
        reg = self.hub.registry
        self.assertEqual({t: reg.topic_every(t) for t in reg.topics()}, self.want["topics"])

    def test_error_codes(self):
        self.assertEqual(sorted(codes_in_source()), self.want["errors"])

    def test_error_codes_are_in_the_reference(self):
        with open(os.path.join(ROOT, "..", "docs", "pushhack-remote-script.md")) as f:
            text = f.read().split("## Error codes")[1].split("\n## ")[0]
        self.assertEqual([c for c in self.want["errors"] if "`%s`" % c not in text], [])


class LoadTest(unittest.TestCase):
    """One broken namespace must not take the others down."""

    def setUp(self):
        from PushHack.ns import modes
        self.modes, self.real = modes, modes.register
        self.addCleanup(setattr, modes, "register", self.real)
        self.logs = []

    def broken(self, reg):
        self.real(reg)
        reg.on_tick(lambda song: None)
        raise RuntimeError("broken")

    def test_the_rest_still_loads(self):
        good = Registry()
        self.assertEqual(namespaces.register_all(good), [])
        self.modes.register = self.broken
        reg = Registry()
        reg.log = self.logs.append
        self.assertEqual(namespaces.register_all(reg), ["modes"])
        self.assertEqual(set(good.namespaces()) - set(reg.namespaces()), {"modes"})
        self.assertNotIn("selection", reg.topics())
        self.assertEqual(len(reg.tick_fns()), len(good.tick_fns()))
        self.assertIn("modes", self.logs[0])

    def test_a_namespace_that_does_not_import(self):
        names = namespaces.NAMES
        self.addCleanup(setattr, namespaces, "NAMES", names)
        namespaces.NAMES = ("no_such_file",) + names
        reg = Registry()
        reg.log = self.logs.append
        self.assertEqual(namespaces.register_all(reg), ["no_such_file"])
        self.assertIsNotNone(reg.find_command("transport", "get"))


if __name__ == "__main__":
    unittest.main()
