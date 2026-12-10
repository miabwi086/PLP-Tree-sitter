"""
Langkah 3 & 4 pipeline (slide 'Struktur Proyek dan Integrasi Modul'):
  3. Membaca file aturan DSL (.dsl).
  4. Mem-parsing DSL menggunakan Lark berdasarkan grammar EBNF (grammar.lark)
     menjadi parse tree DSL.
"""
from pathlib import Path
from lark import Lark

DEFAULT_GRAMMAR_PATH = Path(__file__).resolve().parent / "grammar.lark"


def read_rules(dsl_path):
    """Membaca teks aturan dari file .dsl."""
    return Path(dsl_path).read_text(encoding="utf-8")


def parse_dsl(dsl_code, grammar_path=DEFAULT_GRAMMAR_PATH):
    """Mem-parse teks DSL menjadi parse tree Lark dengan algoritma LALR(1)."""
    grammar = Path(grammar_path).read_text(encoding="utf-8")
    parser = Lark(grammar, start="start", parser="lalr")
    return parser.parse(dsl_code)


def load_rules(dsl_path, grammar_path=DEFAULT_GRAMMAR_PATH):
    """Helper gabungan untuk membaca file .dsl lalu mem-parse-nya."""
    dsl_code = read_rules(dsl_path)
    return parse_dsl(dsl_code, grammar_path=grammar_path)
