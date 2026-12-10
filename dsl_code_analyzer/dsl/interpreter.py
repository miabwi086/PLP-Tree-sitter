"""
Langkah 4 & 5 pipeline (slide 'Struktur Proyek dan Integrasi Modul'):
  4. Menginterpretasikan parse tree DSL menjadi daftar objek aturan Python
     (`execute_rules`).
  5. Mengevaluasi objek aturan terhadap `program_info` hasil ekstraksi CST
     Tree-sitter (`evaluate`, `evaluate_all`).
"""
import json
from pathlib import Path

from dsl.parser import DEFAULT_GRAMMAR_PATH, load_rules


def _format_rule_label(rule):
    if rule["type"] == "parameter_type":
        return f"parameter_type ({rule['param']}: {rule['expected']})"
    if rule["type"] == "return_type":
        return f"return_type ({rule['expected']})"
    if rule["type"] == "call_argument":
        return f"call_argument (#{rule['position']}: {rule['expected']})"
    return rule["type"]


def execute_rules(tree):
    """Menerjemahkan parse tree DSL (hasil Lark) menjadi daftar objek aturan
    Python -- bagian interpreter yang memberi makna operasional pada tiap node."""
    checks = []
    for check_stmt in tree.children:
        name_tok = check_stmt.children[0]
        func_name = str(name_tok)
        requirements = []
        for req in check_stmt.children[1:]:
            inner = req.children[0]
            if inner.data == "param_type_rule":
                pname, ptype = inner.children
                requirements.append({
                    "type": "parameter_type",
                    "param": str(pname),
                    "expected": str(ptype),
                })
            elif inner.data == "return_type_rule":
                (rtype,) = inner.children
                requirements.append({
                    "type": "return_type",
                    "expected": str(rtype),
                })
            elif inner.data == "call_arg_rule":
                pos_tok, type_tok = inner.children
                requirements.append({
                    "type": "call_argument",
                    "position": int(pos_tok),
                    "expected": str(type_tok),
                })
        checks.append({"function": func_name, "requirements": requirements})
    return checks


# Alias kompatibilitas dengan versi sebelumnya
tree_to_rule_objects = execute_rules


def evaluate(rule, func_name, program_info):
    """Rule evaluation engine -- bandingkan satu objek aturan dengan fakta pada
    program_info. Mengembalikan (status, detail)."""
    functions = program_info["functions"]
    # Jika NAME yang disebut di DSL adalah nama kelas (konstruktor), signature
    # parameter/return-nya ada di <Kelas>.__init__ pada program_info.
    lookup_name = func_name
    if func_name in program_info.get("classes", {}) and f"{func_name}.__init__" in functions:
        lookup_name = f"{func_name}.__init__"
    func_info = functions.get(lookup_name)

    if rule["type"] == "parameter_type":
        if func_info is None:
            return "ERROR", f"Fungsi '{func_name}' tidak ditemukan pada program_info."
        if rule["param"] not in func_info["params"]:
            return "ERROR", f"Parameter '{rule['param']}' tidak ditemukan pada '{func_name}'."
        actual = func_info["params"].get(rule["param"])
        if actual is None:
            return "FAIL", f"Parameter '{rule['param']}' belum memiliki anotasi tipe, diharapkan {rule['expected']}."
        if actual == rule["expected"]:
            return "PASS", f"Parameter '{rule['param']}' bertipe {actual}, sesuai."
        return "FAIL", f"Parameter '{rule['param']}' bertipe {actual}, diharapkan {rule['expected']}."

    if rule["type"] == "return_type":
        if func_info is None:
            return "ERROR", f"Fungsi '{func_name}' tidak ditemukan pada program_info."
        actual = func_info["return_type"]
        if actual is None:
            return "FAIL", f"Return type belum dianotasikan, diharapkan {rule['expected']}."
        if actual == rule["expected"]:
            return "PASS", f"Return type {actual}, sesuai."
        return "FAIL", f"Return type {actual}, diharapkan {rule['expected']}."

    if rule["type"] == "call_argument":
        matching_calls = [c for c in program_info["calls"] if c["callee"] == func_name]
        if not matching_calls:
            return "ERROR", f"Tidak ditemukan pemanggilan ke '{func_name}' pada source code."
        violations = []
        for c in matching_calls:
            idx = rule["position"] - 1
            if idx >= len(c["arg_types"]):
                violations.append(f"baris {c['line']}: argumen ke-{rule['position']} tidak ada")
                continue
            actual = c["arg_types"][idx]
            if actual != rule["expected"]:
                actual_str = actual if actual is not None else "UNKNOWN"
                strict_note = (
                    " (KETAT: INT != FLOAT)"
                    if {actual, rule["expected"]} == {"INT", "FLOAT"}
                    else ""
                )
                violations.append(
                    f"baris {c['line']}: argumen ke-{rule['position']} bertipe {actual_str}, "
                    f"diharapkan {rule['expected']}{strict_note}"
                )
        if violations:
            return "FAIL", "; ".join(violations)
        lines = ", ".join(str(c["line"]) for c in matching_calls)
        return "PASS", f"Semua pemanggilan (baris {lines}) argumen ke-{rule['position']} sesuai {rule['expected']}."

    return "ERROR", f"Jenis rule tidak dikenal: {rule['type']}"


def evaluate_all(checks, program_info):
    """Mengevaluasi seluruh blok CHECK terhadap program_info."""
    results = []
    for check in checks:
        func_name = check["function"]
        for rule in check["requirements"]:
            status, detail = evaluate(rule, func_name, program_info)
            results.append({
                "function": func_name,
                "rule": rule["type"],
                "rule_label": _format_rule_label(rule),
                "status": status,
                "detail": detail,
            })
    return results


# Alias kompatibilitas dengan versi sebelumnya
run_checks = evaluate_all


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent.parent
    program_info = json.loads((base_dir / "treesitter" / "program_info.json").read_text(encoding="utf-8"))

    tree = load_rules(base_dir / "rules" / "assignment.dsl", grammar_path=DEFAULT_GRAMMAR_PATH)
    print("=== Parse tree DSL (Lark) ===")
    print(tree.pretty())

    checks = execute_rules(tree)
    results = evaluate_all(checks, program_info)

    print("=== HASIL EVALUASI RULE DSL ===")
    for r in results:
        print(f"[{r['status']:5}] {r['function']:26} {r['rule_label']:32} -> {r['detail']}")

    passed = sum(1 for r in results if r["status"] == "PASS")
    total = len(results)
    print(f"\nFinal result: {passed}/{total} rules passed")

    (base_dir / "reports" / "dsl_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
