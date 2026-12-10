import sys
import unittest
from pathlib import Path

from lark import Tree
from lark.exceptions import LarkError

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from treesitter.parser import read_source, parse_source
from treesitter.extractor import extract_info
from dsl.parser import DEFAULT_GRAMMAR_PATH, read_rules, parse_dsl
from dsl.interpreter import execute_rules, evaluate_all
from main import run_pipeline


class TestStaticAnalyzerPipeline(unittest.TestCase):
    def test_treesitter_parse(self):
        source = read_source(BASE_DIR / "source" / "student_code.py")
        cst = parse_source(source)
        self.assertEqual(cst.root_node.type, "module")
        self.assertFalse(cst.root_node.has_error)

    def test_cst_extractor(self):
        source = read_source(BASE_DIR / "source" / "student_code.py")
        cst = parse_source(source)
        info = extract_info(cst, source)

        self.assertIn("Order.calculate_tax", info["functions"])
        self.assertEqual(info["functions"]["Order.calculate_tax"]["params"]["tax_rate"], "FLOAT")
        self.assertEqual(info["functions"]["Order.calculate_tax"]["return_type"], "FLOAT")

        calls_by_line = {c["line"]: c for c in info["calls"]}
        for line in (48, 52, 94, 95, 97, 99, 100, 102, 106):
            self.assertIn(line, calls_by_line, f"Call pada baris {line} harus terekstrak")

        self.assertEqual(calls_by_line[52]["callee"], "Order.calculate_tax")
        self.assertEqual(calls_by_line[52]["arg_types"], ["STR"])
        self.assertEqual(calls_by_line[94]["callee"], "Product")
        self.assertEqual(calls_by_line[94]["arg_types"], ["INT", "STR", "INT"])
        self.assertEqual(calls_by_line[99]["callee"], "Order.add_item")
        self.assertEqual(calls_by_line[99]["arg_types"], ["Product", "INT"])
        self.assertEqual(calls_by_line[102]["callee"], "OrderService.process_order")
        self.assertEqual(calls_by_line[102]["arg_types"], ["Order", "INT"])

    def test_lark_parser_valid_and_invalid(self):
        valid_code = read_rules(BASE_DIR / "rules" / "assignment.dsl")
        tree = parse_dsl(valid_code, grammar_path=DEFAULT_GRAMMAR_PATH)
        self.assertIsInstance(tree, Tree)
        self.assertEqual(tree.data, "start")

        invalid_code = read_rules(BASE_DIR / "rules" / "invalid_syntax.dsl")
        with self.assertRaises(LarkError):
            parse_dsl(invalid_code, grammar_path=DEFAULT_GRAMMAR_PATH)

    def test_interpreter_rule_objects(self):
        dsl_code = read_rules(BASE_DIR / "rules" / "test_numeric.dsl")
        tree = parse_dsl(dsl_code, grammar_path=DEFAULT_GRAMMAR_PATH)
        checks = execute_rules(tree)
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0]["function"], "hitung_diskon")
        self.assertEqual(len(checks[0]["requirements"]), 5)
        self.assertEqual(checks[0]["requirements"][0], {
            "type": "parameter_type",
            "param": "harga",
            "expected": "FLOAT",
        })

    def test_evaluator_four_variations(self):
        rules_path = BASE_DIR / "rules" / "test_numeric.dsl"
        cases_dir = BASE_DIR / "source" / "test_cases"

        # 1. Program benar -> semua PASS
        res_valid = run_pipeline(cases_dir / "valid_numeric.py", rules_path, save_outputs=False)
        self.assertTrue(all(r["status"] == "PASS" for r in res_valid["results"]))

        # 2. Parameter salah -> parameter_type (harga: FLOAT) FAIL
        res_param = run_pipeline(cases_dir / "wrong_param_type.py", rules_path, save_outputs=False)
        param_statuses = [r["status"] for r in res_param["results"] if r["rule"] == "parameter_type"]
        self.assertEqual(param_statuses, ["FAIL", "PASS"])

        # 3. Return type salah -> return_type FAIL
        res_ret = run_pipeline(cases_dir / "wrong_return_type.py", rules_path, save_outputs=False)
        ret_statuses = [r["status"] for r in res_ret["results"] if r["rule"] == "return_type"]
        self.assertEqual(ret_statuses, ["FAIL"])

        # 4. Call argument salah -> kedua call_argument FAIL
        res_call = run_pipeline(cases_dir / "wrong_call_arg_type.py", rules_path, save_outputs=False)
        call_statuses = [r["status"] for r in res_call["results"] if r["rule"] == "call_argument"]
        self.assertEqual(call_statuses, ["FAIL", "FAIL"])

    def test_end_to_end_student_code(self):
        out = run_pipeline(
            BASE_DIR / "source" / "student_code.py",
            BASE_DIR / "rules" / "assignment.dsl",
            save_outputs=False,
        )
        results = out["results"]
        self.assertEqual(len(results), 14)
        passed = [r for r in results if r["status"] == "PASS"]
        failed = [r for r in results if r["status"] == "FAIL"]
        self.assertEqual(len(passed), 11)
        self.assertEqual(len(failed), 3)

        failed_funcs = {r["function"]: r for r in failed}
        self.assertEqual(set(failed_funcs.keys()), {
            "Order.calculate_tax",
            "Product",
            "OrderService.process_order",
        })
        self.assertNotIn("INT != FLOAT", failed_funcs["Order.calculate_tax"]["detail"])
        self.assertIn("INT != FLOAT", failed_funcs["Product"]["detail"])
        self.assertIn("INT != FLOAT", failed_funcs["OrderService.process_order"]["detail"])


if __name__ == "__main__":
    unittest.main()
