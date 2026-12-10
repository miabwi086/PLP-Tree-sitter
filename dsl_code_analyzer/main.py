"""
main.py - pipeline orchestrator CLI (mengikuti slide 'Struktur Proyek dan Integrasi Modul'
dan 'Mini Project: DSL-Based Automated Python Code Analyzer').

Urutan integrasi:
  1. Parse source Python -> CST (Tree-sitter)
  2. Extract information -> program_info
  3. Read & parse DSL rules -> parse tree (Lark)
  4. Interpret parse tree -> rule objects, evaluate vs program_info
  5. Generate report
"""
import argparse
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from treesitter.parser import read_source, parse_source
from treesitter.extractor import extract_info
from dsl.parser import DEFAULT_GRAMMAR_PATH, read_rules, parse_dsl
from dsl.interpreter import execute_rules, evaluate_all
from reports.result import generate_report


def run_pipeline(source_path, rules_path, grammar_path=DEFAULT_GRAMMAR_PATH, save_outputs=True):
    """Menjalankan pipeline analisis statis end-to-end dari file .py dan .dsl."""
    # 1. Parse Python
    source = read_source(source_path)
    cst = parse_source(source)

    # 2. Extract information
    program_info = extract_info(cst, source)

    # 3. Read and parse DSL
    dsl_code = read_rules(rules_path)
    dsl_tree = parse_dsl(dsl_code, grammar_path=grammar_path)

    # 4. Interpret and evaluate
    rules = execute_rules(dsl_tree)
    results = evaluate_all(rules, program_info)

    # 5. Generate report
    report_text = generate_report(results)

    if save_outputs:
        (BASE_DIR / "treesitter" / "program_info.json").write_text(
            json.dumps(program_info, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (BASE_DIR / "reports" / "dsl_results.json").write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (BASE_DIR / "reports" / "report.txt").write_text(report_text + "\n", encoding="utf-8")

    return {
        "program_info": program_info,
        "dsl_tree": dsl_tree,
        "rules": rules,
        "results": results,
        "report_text": report_text,
    }


def main():
    parser = argparse.ArgumentParser(
        description="DSL-Based Automated Python Code Analyzer (Tree-sitter + Lark)"
    )
    parser.add_argument(
        "source",
        nargs="?",
        default=str(BASE_DIR / "source" / "student_code.py"),
        help="Path ke file Python (.py) yang akan dianalisis",
    )
    parser.add_argument(
        "rules",
        nargs="?",
        default=str(BASE_DIR / "rules" / "assignment.dsl"),
        help="Path ke file aturan DSL (.dsl)",
    )
    parser.add_argument(
        "--grammar",
        default=str(DEFAULT_GRAMMAR_PATH),
        help="Path ke file grammar Lark (.lark)",
    )
    parser.add_argument(
        "--show-tree",
        action="store_true",
        help="Tampilkan parse tree DSL hasil Lark sebelum laporan",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Jangan timpa file output bawaan (program_info.json, dsl_results.json, report.txt)",
    )
    args = parser.parse_args()

    output = run_pipeline(
        source_path=args.source,
        rules_path=args.rules,
        grammar_path=args.grammar,
        save_outputs=not args.no_save,
    )
    if args.show_tree:
        print("=== Parse Tree DSL (Lark) ===")
        print(output["dsl_tree"].pretty())
    print(output["report_text"])


if __name__ == "__main__":
    main()
