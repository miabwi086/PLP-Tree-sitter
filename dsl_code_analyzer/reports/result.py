"""Generator laporan (mengikuti slide 'Generasi Laporan Hasil Analisis')."""
import json
from pathlib import Path


def generate_report(results):
    """Membentuk laporan teks berisi ringkasan PASS/FAIL/ERROR dan detail tiap rule."""
    passed = sum(1 for r in results if r["status"] == "PASS")
    total = len(results)
    lines = ["STATIC CODE ANALYSIS (DSL + Lark)", ""]
    for r in results:
        label = r.get("rule_label") or r["rule"]
        detail = r.get("detail", "")
        line = f"[{r['status']:5}] {r['function']:26} {label:32}"
        if detail:
            line += f" -> {detail}"
        lines.append(line)
    lines.append("")
    lines.append(f"Final result: {passed}/{total} rules passed")
    return "\n".join(lines)


if __name__ == "__main__":
    results_path = Path(__file__).resolve().parent / "dsl_results.json"
    results = json.loads(results_path.read_text(encoding="utf-8"))
    print(generate_report(results))
