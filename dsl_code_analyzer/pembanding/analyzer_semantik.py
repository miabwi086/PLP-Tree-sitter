from pathlib import Path
import tree_sitter_python as tspython
from tree_sitter import Language, Parser

BASE_DIR = Path(__file__).resolve().parent
TARGET_FILE = BASE_DIR.parent / "source" / "student_code.py"
OUT_FILE = BASE_DIR / "hasil_analyzer.txt"

PY_LANGUAGE = Language(tspython.language())
parser = Parser(PY_LANGUAGE)

BUILTINS = {
    "int", "float", "str", "list", "dict", "bool", "None", "True", "False",
    "print", "ValueError", "range", "len", "__name__", "__main__",
}


class SymbolTable:
    def __init__(self):
        self.classes = {}       # class_name -> {"attrs": {name: type}, "methods": {name: sig}}
        self.functions = {}     # func_name -> {"params": [(name, type)], "return_type": type}
        self.list_elem_hints = {}  # (class_name, attr) -> elem_type


def extract_type_text(type_node):
    if type_node is None:
        return "any"
    return type_node.text.decode().strip()


def parse_parameters(params_node):
    params = []
    if params_node is None:
        return params
    for child in params_node.named_children:
        if child.type == "identifier":
            params.append((child.text.decode(), "any"))
        elif child.type == "typed_parameter":
            ident = next((c for c in child.named_children if c.type == "identifier"), None)
            tp = child.child_by_field_name("type")
            if ident is not None:
                params.append((ident.text.decode(), extract_type_text(tp)))
    return params


def infer_literal_or_basic_type(node, local_types, symtab, current_class=None):
    if node is None:
        return "any"
    t = node.type
    if t == "integer":
        return "int"
    if t == "float":
        return "float"
    if t in ("string", "concatenated_string"):
        return "str"
    if t in ("true", "false"):
        return "bool"
    if t == "none":
        return "None"
    if t == "list":
        return "list"
    if t == "dictionary":
        return "dict"
    if t == "identifier":
        name = node.text.decode()
        if name == "self" and current_class:
            return current_class
        return local_types.get(name, "any")
    if t == "attribute":
        obj_node = node.child_by_field_name("object")
        attr_node = node.child_by_field_name("attribute")
        if obj_node and attr_node:
            obj_type = infer_literal_or_basic_type(obj_node, local_types, symtab, current_class)
            attr_name = attr_node.text.decode()
            if obj_type in symtab.classes:
                return symtab.classes[obj_type]["attrs"].get(attr_name, "any")
        return "any"
    if t == "call":
        fn_node = node.child_by_field_name("function")
        if fn_node and fn_node.type == "identifier":
            fn_name = fn_node.text.decode()
            if fn_name in symtab.classes:
                return fn_name
            if fn_name in symtab.functions:
                return symtab.functions[fn_name]["return_type"]
        elif fn_node and fn_node.type == "attribute":
            obj_node = fn_node.child_by_field_name("object")
            attr_node = fn_node.child_by_field_name("attribute")
            if obj_node and attr_node:
                obj_type = infer_literal_or_basic_type(obj_node, local_types, symtab, current_class)
                m_name = attr_node.text.decode()
                if obj_type in symtab.classes and m_name in symtab.classes[obj_type]["methods"]:
                    return symtab.classes[obj_type]["methods"][m_name]["return_type"]
        return "any"
    if t == "binary_operator":
        left = infer_literal_or_basic_type(node.child_by_field_name("left"), local_types, symtab, current_class)
        right = infer_literal_or_basic_type(node.child_by_field_name("right"), local_types, symtab, current_class)
        if left == "str" or right == "str":
            return "str"
        if "float" in (left, right):
            return "float"
        if left == "int" and right == "int":
            return "int"
        return "any"
    return "any"


def tahap1_kumpulkan_simbol(root):
    symtab = SymbolTable()
    for node in root.named_children:
        if node.type == "class_definition":
            cls_name = node.child_by_field_name("name").text.decode()
            symtab.classes[cls_name] = {"attrs": {}, "methods": {}}
            body = node.child_by_field_name("body")
            for item in body.named_children:
                if item.type == "function_definition":
                    m_name = item.child_by_field_name("name").text.decode()
                    params = parse_parameters(item.child_by_field_name("parameters"))
                    ret = extract_type_text(item.child_by_field_name("return_type"))
                    symtab.classes[cls_name]["methods"][m_name] = {"params": params, "return_type": ret}

                    if m_name == "__init__":
                        param_map = dict(params)
                        m_body = item.child_by_field_name("body")
                        for stmt in m_body.named_children:
                            if stmt.type == "expression_statement" and stmt.named_children:
                                expr = stmt.named_children[0]
                                if expr.type == "assignment":
                                    left = expr.child_by_field_name("left")
                                    right = expr.child_by_field_name("right")
                                    if left and left.type == "attribute":
                                        obj = left.child_by_field_name("object")
                                        attr = left.child_by_field_name("attribute")
                                        if obj and obj.text == b"self" and attr:
                                            attr_type = infer_literal_or_basic_type(right, param_map, symtab, cls_name)
                                            symtab.classes[cls_name]["attrs"][attr.text.decode()] = attr_type
                    else:
                        # Deteksi elemen list pada self.orders.append(order)
                        local_map = dict(params)
                        m_body = item.child_by_field_name("body")
                        for stmt in m_body.named_children:
                            if stmt.type == "expression_statement" and stmt.named_children:
                                e = stmt.named_children[0]
                                if e.type == "assignment":
                                    l_n = e.child_by_field_name("left")
                                    r_n = e.child_by_field_name("right")
                                    if l_n and l_n.type == "identifier":
                                        local_map[l_n.text.decode()] = infer_literal_or_basic_type(r_n, local_map, symtab, cls_name)
                                elif e.type == "call":
                                    fn = e.child_by_field_name("function")
                                    args = e.child_by_field_name("arguments")
                                    if fn and fn.type == "attribute" and fn.child_by_field_name("attribute").text == b"append":
                                        target_obj = fn.child_by_field_name("object")
                                        if target_obj and target_obj.type == "attribute" and target_obj.child_by_field_name("object").text == b"self":
                                            list_attr = target_obj.child_by_field_name("attribute").text.decode()
                                            if args and args.named_children:
                                                elem_t = infer_literal_or_basic_type(args.named_children[0], local_map, symtab, cls_name)
                                                if elem_t != "any":
                                                    symtab.list_elem_hints[(cls_name, list_attr)] = elem_t

        elif node.type == "function_definition":
            fn_name = node.child_by_field_name("name").text.decode()
            params = parse_parameters(node.child_by_field_name("parameters"))
            ret = extract_type_text(node.child_by_field_name("return_type"))
            symtab.functions[fn_name] = {"params": params, "return_type": ret}
    return symtab


def iter_subtree(node):
    yield node
    for ch in node.named_children:
        yield from iter_subtree(ch)


def is_value_identifier(ident_node):
    parent = ident_node.parent
    if parent is None:
        return False
    if parent.type == "attribute" and parent.child_by_field_name("attribute") == ident_node:
        return False
    if parent.type in ("typed_parameter", "type", "function_definition", "class_definition", "keyword_argument"):
        if parent.type == "keyword_argument" and parent.child_by_field_name("value") == ident_node:
            return True
        if parent.type == "typed_parameter" or parent.type == "type":
            return False
        if parent.child_by_field_name("name") == ident_node:
            return False
    if parent.type in ("assignment", "augmented_assignment") and parent.child_by_field_name("left") == ident_node:
        return False
    if parent.type == "for_statement" and parent.child_by_field_name("left") == ident_node:
        return False
    return True


def analyze_function_body(fn_node, fn_label, params, return_type, symtab, current_class, findings):
    local_types = dict(params)
    if current_class:
        local_types["self"] = current_class

    body = fn_node.child_by_field_name("body")
    if body is None:
        return

    # Kumpulkan binding lokal dan periksa secara berurutan pada pohon
    def walk_stmt(node):
        if node is None:
            return
        if node.type in ("expression_statement", "block", "else_clause"):
            for ch in node.named_children:
                walk_stmt(ch)
            return

        if node.type in ("if_statement", "elif_clause"):
            walk_expr(node.child_by_field_name("condition"))
            walk_stmt(node.child_by_field_name("consequence"))
            walk_stmt(node.child_by_field_name("alternative"))
            return

        if node.type == "assignment":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            walk_expr(right)
            if left and left.type == "identifier":
                local_types[left.text.decode()] = infer_literal_or_basic_type(right, local_types, symtab, current_class)
            return

        if node.type == "augmented_assignment":
            walk_expr(node.child_by_field_name("right"))
            walk_expr(node.child_by_field_name("left"))
            return

        if node.type == "for_statement":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            walk_expr(right)
            elem_type = "any"
            if right and right.type == "attribute":
                obj = right.child_by_field_name("object")
                attr = right.child_by_field_name("attribute")
                if obj and obj.text == b"self" and attr and current_class:
                    elem_type = symtab.list_elem_hints.get((current_class, attr.text.decode()), "any")
            elif right and right.type == "identifier":
                iter_name = right.text.decode()
                # Cocokkan elemen list bernama jamak dengan nama class (mis. products -> Product)
                for cls_name in symtab.classes:
                    if iter_name.lower().startswith(cls_name.lower()):
                        elem_type = cls_name
            if left and left.type == "identifier":
                local_types[left.text.decode()] = elem_type
            walk_stmt(node.child_by_field_name("body"))
            return

        if node.type == "return_statement":
            expr = node.named_children[0] if node.named_children else None
            if expr is not None:
                walk_expr(expr)
                actual_ret = infer_literal_or_basic_type(expr, local_types, symtab, current_class)
                if return_type != "any" and actual_ret != "any" and actual_ret != return_type:
                    if not (return_type == "float" and actual_ret == "int"):
                        findings["tahap4"].append(
                            f"[TYPE ERROR - RETURN] Baris {node.start_point[0] + 1} ({fn_label}): "
                            f"Fungsi beranotasi return '-> {return_type}' tetapi mengembalikan ekspresi bertipe '{actual_ret}' ({expr.text.decode()})."
                        )
            return

        for ch in node.named_children:
            walk_expr(ch)

    def walk_expr(node):
        if node is None:
            return
        if node.type == "identifier" and is_value_identifier(node):
            name = node.text.decode()
            if name not in local_types and name not in symtab.classes and name not in symtab.functions and name not in BUILTINS:
                findings["tahap2"].append(
                    f"[SCOPE ERROR] Baris {node.start_point[0] + 1} ({fn_label}): "
                    f"Variabel '{name}' tidak terdefinisi di scope lokal, class, maupun global."
                )

        if node.type == "attribute":
            obj_node = node.child_by_field_name("object")
            attr_node = node.child_by_field_name("attribute")
            if obj_node and attr_node:
                obj_type = infer_literal_or_basic_type(obj_node, local_types, symtab, current_class)
                attr_name = attr_node.text.decode()
                if obj_type in symtab.classes:
                    cls_info = symtab.classes[obj_type]
                    if attr_name not in cls_info["attrs"] and attr_name not in cls_info["methods"]:
                        tersedia = ", ".join(cls_info["attrs"].keys())
                        findings["tahap3"].append(
                            f"[ATTRIBUTE ERROR] Baris {node.start_point[0] + 1} ({fn_label}): "
                            f"Objek '{obj_node.text.decode()}' bertipe '{obj_type}' tidak memiliki atribut '{attr_name}' (tersedia: {tersedia})."
                        )

        if node.type == "binary_operator":
            left_n = node.child_by_field_name("left")
            right_n = node.child_by_field_name("right")
            lt = infer_literal_or_basic_type(left_n, local_types, symtab, current_class)
            rt = infer_literal_or_basic_type(right_n, local_types, symtab, current_class)
            if (lt == "str" and rt in ("int", "float")) or (rt == "str" and lt in ("int", "float")):
                findings["tahap4"].append(
                    f"[TYPE ERROR - OPERASI BINER] Baris {node.start_point[0] + 1} ({fn_label}): "
                    f"Operasi '{node.text.decode()}' menggabungkan tipe '{lt}' dan '{rt}' yang tidak kompatibel."
                )

        if node.type == "call":
            fn_node_call = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")
            target_params = None
            target_label = ""
            if fn_node_call and fn_node_call.type == "identifier":
                fname = fn_node_call.text.decode()
                if fname in symtab.classes and "__init__" in symtab.classes[fname]["methods"]:
                    target_params = [p for p in symtab.classes[fname]["methods"]["__init__"]["params"] if p[0] != "self"]
                    target_label = fname
                elif fname in symtab.functions:
                    target_params = symtab.functions[fname]["params"]
                    target_label = fname
            elif fn_node_call and fn_node_call.type == "attribute":
                obj_n = fn_node_call.child_by_field_name("object")
                attr_n = fn_node_call.child_by_field_name("attribute")
                if obj_n and attr_n:
                    ot = infer_literal_or_basic_type(obj_n, local_types, symtab, current_class)
                    mn = attr_n.text.decode()
                    if ot in symtab.classes and mn in symtab.classes[ot]["methods"]:
                        target_params = [p for p in symtab.classes[ot]["methods"][mn]["params"] if p[0] != "self"]
                        target_label = f"{ot}.{mn}"

            if target_params and args_node:
                arg_nodes = [c for c in args_node.named_children]
                for (p_name, p_type), arg_n in zip(target_params, arg_nodes):
                    if p_type == "any":
                        continue
                    a_type = infer_literal_or_basic_type(arg_n, local_types, symtab, current_class)
                    if a_type != "any" and a_type != p_type:
                        if p_type == "float" and a_type == "int":
                            findings["numeric_note"].append(
                                f"[NUMERIC NOTE] Baris {arg_n.start_point[0] + 1} ({fn_label}): "
                                f"Pemanggilan '{target_label}' mengirim literal int '{arg_n.text.decode()}' ke parameter '{p_name}: float'."
                            )
                        else:
                            findings["tahap4"].append(
                                f"[TYPE ERROR - ARGUMEN] Baris {arg_n.start_point[0] + 1} ({fn_label}): "
                                f"Pemanggilan '{node.text.decode()}' mengirim tipe '{a_type}' ke parameter '{p_name}: {p_type}'."
                            )

        for ch in node.named_children:
            walk_expr(ch)

    for stmt in body.named_children:
        walk_stmt(stmt)


def main():
    tree = parser.parse(TARGET_FILE.read_bytes())
    root = tree.root_node

    symtab = tahap1_kumpulkan_simbol(root)
    findings = {"tahap2": [], "tahap3": [], "tahap4": [], "numeric_note": []}

    for node in root.named_children:
        if node.type == "class_definition":
            cls_name = node.child_by_field_name("name").text.decode()
            for item in node.child_by_field_name("body").named_children:
                if item.type == "function_definition":
                    m_name = item.child_by_field_name("name").text.decode()
                    sig = symtab.classes[cls_name]["methods"][m_name]
                    analyze_function_body(item, f"{cls_name}.{m_name}", sig["params"], sig["return_type"], symtab, cls_name, findings)
        elif node.type == "function_definition":
            fn_name = node.child_by_field_name("name").text.decode()
            sig = symtab.functions[fn_name]
            analyze_function_body(node, fn_name, sig["params"], sig["return_type"], symtab, None, findings)

    lines = []
    lines.append("=== TAHAP 1: TABEL SIMBOL CLASS & FUNGSI DARI CST ===")
    for cls_name, info in symtab.classes.items():
        attrs = ", ".join(f"{k}:{v}" for k, v in info["attrs"].items())
        lines.append(f"- Class {cls_name} | Atribut: {{{attrs}}}")

    lines.append("\n=== TAHAP 2: PEMERIKSAAN SCOPE VARIABEL ===")
    lines.extend(findings["tahap2"] or ["Tidak ada error scope."])

    lines.append("\n=== TAHAP 3: PEMERIKSAAN ATRIBUT OBJEK ===")
    lines.extend(findings["tahap3"] or ["Tidak ada error atribut."])

    lines.append("\n=== TAHAP 4: PEMERIKSAAN TIPE DATA (ARGUMEN, OPERASI, RETURN) ===")
    lines.extend(findings["tahap4"] or ["Tidak ada error tipe."])

    lines.append("\n=== CATATAN TIPE NUMERIK KETAT (int vs float) ===")
    lines.extend(findings["numeric_note"] or ["Tidak ada perbedaan int vs float."])

    total_err = len(findings["tahap2"]) + len(findings["tahap3"]) + len(findings["tahap4"])
    lines.append(f"\nRingkasan: {total_err} error semantik ditemukan | {len(findings['numeric_note'])} catatan literal int->float")

    output_text = "\n".join(lines)
    OUT_FILE.write_text(output_text + "\n", encoding="utf-8")
    print(output_text)


if __name__ == "__main__":
    main()

