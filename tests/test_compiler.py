import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import app
from source.tcdsl import (
    Lexer,
    Parser,
    SemanticAnalyzer,
    TACGenerator,
    TargetGenerator,
    VirtualMachine,
    compile_source,
)


TESTCASES = ROOT / "testcases"


class CompilerStageTests(unittest.TestCase):
    def test_lexer_records_positions_and_comments(self):
        tokens = Lexer("/* block */\nint x; // line\nx = 1.5;").tokenize()
        self.assertEqual(tokens[0].kind, "KW")
        self.assertEqual(tokens[0].value, "int")
        self.assertEqual((tokens[0].line, tokens[0].column), (2, 1))
        self.assertEqual(tokens[5].kind, "FLOAT_LIT")
        self.assertEqual(tokens[5].value, 1.5)

    def test_parser_builds_ast_with_precedence(self):
        tokens = Lexer("int x; x = 1 + 2 * 3;").tokenize()
        program = Parser(tokens).parse()
        self.assertEqual(len(program.statements), 2)
        expression = program.statements[1].expression
        self.assertEqual(expression.operator, "+")
        self.assertEqual(expression.right.operator, "*")

    def test_semantic_analysis_checks_scope_and_types(self):
        source = "int x; { float x; x = 2; } x = true;"
        tokens = Lexer(source).tokenize()
        program = Parser(tokens).parse()
        analyzer = SemanticAnalyzer()
        analyzer.analyze(program)
        self.assertEqual(len(analyzer.symbols.symbols), 2)
        self.assertTrue(any("cannot assign bool to int" in str(error) for error in analyzer.errors))

    def test_tac_target_and_vm_execute(self):
        source = "int x; x = 20 * 2; print(x);"
        result = compile_source(source, run=True)
        self.assertTrue(result["ok"])
        self.assertIn("t1 = 40", result["phases"]["optimized"])
        self.assertIn("PUSH 40", result["phases"]["target"])
        self.assertEqual(result["phases"]["vm"], "40")
        self.assertEqual(result["parity"], "IDENTICAL")

    def test_optimizer_preserves_while_loop_output(self):
        source = (TESTCASES / "V5_while_loop.tcl").read_text(encoding="utf-8")
        result = compile_source(source, run=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["phases"]["vm"], "3\n2\n1")
        self.assertEqual(result["parity"], "IDENTICAL")

    def test_runtime_input_exhaustion_is_explicit(self):
        result = compile_source("int x; read(x); print(x);", run=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["stoppedAt"], "runtime")
        self.assertIn("input exhausted", result["errors"][0])

    def test_read_invalidates_constant_propagation(self):
        result = compile_source("int x; x=1; read(x); print(x);", inputs=["7"], run=True)
        self.assertTrue(result["ok"], result["errors"])
        self.assertEqual(result["phases"]["vm"], "7")
        self.assertEqual(result["parity"], "IDENTICAL")


class CompilerPhaseTests(unittest.TestCase):
    def test_all_valid_report_programs(self):
        cases = {
            "V1_constant_timing.tcl": "10",
            "V2_signal_sequence.tcl": "[LIGHT] NORTH -> GREEN",
            "V3_constant_folding.tcl": "40",
            "V4_if_else.tcl": "[LIGHT] EAST -> GREEN",
            "V5_while_loop.tcl": "3\n2\n1",
            "V6_float_wait.tcl": "[WAIT] 5.0",
        }
        for filename, expected in cases.items():
            with self.subTest(filename=filename):
                source = (TESTCASES / filename).read_text(encoding="utf-8")
                result = compile_source(source, run=True)
                self.assertTrue(result["ok"], result["errors"])
                self.assertIn(expected, result["phases"]["vm"])
                self.assertEqual(result["parity"], "IDENTICAL")

    def test_read_comments_and_logical_operators(self):
        source = (TESTCASES / "V7_read_and_comments.tcl").read_text(encoding="utf-8")
        result = compile_source(source, inputs=["12"], run=True)
        self.assertTrue(result["ok"], result["errors"])
        self.assertEqual(
            result["events"],
            [
                {"kind": "light", "direction": "SOUTH", "colour": "GREEN"},
                {"kind": "wait", "duration": 12},
            ],
        )

    def test_invalid_programs_stop_at_expected_phase(self):
        cases = {
            "E1_unknown_character.tcl": "lexical",
            "E2_missing_semicolon.tcl": "syntax",
            "E3_undeclared_variable.tcl": "semantic",
            "E4_bool_to_int.tcl": "semantic",
            "E5_negative_wait.tcl": "semantic",
            "E6_division_by_zero.tcl": "semantic",
        }
        for filename, expected_phase in cases.items():
            with self.subTest(filename=filename):
                source = (TESTCASES / filename).read_text(encoding="utf-8")
                result = compile_source(source, run=True)
                self.assertFalse(result["ok"])
                self.assertEqual(result["stoppedAt"], expected_phase)
                self.assertTrue(result["errors"])
                self.assertIn("not generated", result["phases"]["target"])


class FlaskApiTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_health_endpoint(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["compiler"], "TCDSL")

    def test_compile_endpoint_returns_real_phase_results(self):
        response = self.client.post(
            "/api/compile",
            json={"source": "int x; x=2+3; print(x);", "inputs": [], "run": True},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["phases"]["vm"], "5")
        self.assertIn("PUSH 5", payload["phases"]["target"])

    def test_compile_endpoint_validates_payload(self):
        response = self.client.post("/api/compile", json={"source": 7})
        self.assertEqual(response.status_code, 400)
        self.assertIn("source", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
