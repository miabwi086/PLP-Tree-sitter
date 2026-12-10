"""
Langkah 1 pipeline (slide 'Struktur Proyek dan Integrasi Modul'):
  1. Membaca file source Python dan mem-parsing menjadi Concrete Syntax Tree (CST)
     menggunakan Tree-sitter.
"""
from pathlib import Path
from tree_sitter import Language, Parser
import tree_sitter_python as tspython

PYTHON_LANGUAGE = Language(tspython.language())
_PARSER = Parser(PYTHON_LANGUAGE)


def read_source(src_path):
    """Membaca file source Python sebagai bytes sesuai kebutuhan Tree-sitter."""
    return Path(src_path).read_bytes()


def parse_source(source):
    """Mem-parse bytes source Python menjadi objek Tree (CST) Tree-sitter."""
    if isinstance(source, str):
        source = source.encode("utf-8")
    return _PARSER.parse(source)
