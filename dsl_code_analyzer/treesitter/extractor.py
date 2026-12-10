"""
Langkah 1 & 2 pipeline (sesuai slide 'Struktur Proyek dan Integrasi Modul'):
  1. Parsing source code Python memakai Tree-sitter -> CST (treesitter/parser.py).
  2. Traversal & ekstraksi informasi dari CST -> program_info (treesitter/extractor.py).

Berbeda dari contoh slide (fungsi tunggal calculate_area), di sini diekstrak
SELURUH fungsi & method pada source code, termasuk:
  - nama parameter beserta anotasi tipenya (int/float/str/kelas)
  - anotasi tipe return
  - setiap PEMANGGILAN fungsi/method beserta tipe argumen yang benar-benar
    dikirim saat dipanggil (dibaca dari literal, konstruktor, atau variabel lokal)
"""
import json
from pathlib import Path

from treesitter.parser import parse_source, read_source

SRC_PATH = Path(__file__).resolve().parent.parent / "source" / "student_code.py"


def extract_info(cst, source):
    """Mengekstrak metadata fungsi, kelas, dan pemanggilan dari CST Tree-sitter."""
    if isinstance(source, str):
        source = source.encode("utf-8")
    root = cst.root_node

    def text(node):
        return source[node.start_byte:node.end_byte].decode("utf-8")

    def type_of_annotation(ann_node):
        if ann_node is None:
            return None
        t = text(ann_node).strip()
        # Tipe primitif numerik/teks dinormalisasi jadi huruf besar (dipakai
        # langsung sebagai token TYPE di DSL). Nama kelas (mis. Product, Order)
        # dibiarkan apa adanya supaya tetap cocok dengan kunci di `classes`.
        return {
            "int": "INT",
            "float": "FLOAT",
            "str": "STR",
            "bool": "BOOL",
            "list": "LIST",
            "dict": "DICT",
        }.get(t, t)

    def collect_params(params_node):
        params = {}
        order = []
        if params_node is None:
            return params, order
        for child in params_node.children:
            if child.type == "identifier":
                name = text(child)
                if name != "self":
                    params[name] = None
                    order.append(name)
            elif child.type == "typed_parameter":
                name_node = child.children[0]
                type_node = child.child_by_field_name("type")
                name = text(name_node)
                if name != "self":
                    params[name] = type_of_annotation(type_node)
                    order.append(name)
            elif child.type == "typed_default_parameter":
                name_node = child.child_by_field_name("name")
                type_node = child.child_by_field_name("type")
                if name_node is not None:
                    name = text(name_node)
                    if name != "self":
                        params[name] = type_of_annotation(type_node)
                        order.append(name)
            elif child.type == "default_parameter":
                name_node = child.child_by_field_name("name")
                if name_node is not None:
                    name = text(name_node)
                    if name != "self":
                        params[name] = None
                        order.append(name)
        return params, order

    functions = {}  # qualified_name -> {"params": {...}, "param_order": [...], "return_type": ...}
    classes = {}    # class_name -> {"attrs": {...}}

    def literal_type(node, local_types, current_class):
        if node is None:
            return None
        t = node.type
        if t == "integer":
            return "INT"
        if t == "float":
            return "FLOAT"
        if t == "string":
            return "STR"
        if t in ("true", "false"):
            return "BOOL"
        if t == "identifier":
            return local_types.get(text(node))
        if t == "attribute":
            obj = node.child_by_field_name("object")
            attr = node.child_by_field_name("attribute")
            if obj is None or attr is None:
                return None
            obj_t = literal_type(obj, local_types, current_class)
            if obj_t is None and text(obj) == "self":
                obj_t = current_class
            if obj_t and obj_t in classes:
                return classes[obj_t]["attrs"].get(text(attr))
            return None
        if t == "call":
            fn = node.child_by_field_name("function")
            if fn is None:
                return None
            if fn.type == "identifier":
                fname = text(fn)
                if fname in classes:
                    return fname
                if fname in functions:
                    return functions[fname]["return_type"]
            elif fn.type == "attribute":
                obj = fn.child_by_field_name("object")
                mname_node = fn.child_by_field_name("attribute")
                if obj is None or mname_node is None:
                    return None
                mname = text(mname_node)
                obj_t = literal_type(obj, local_types, current_class)
                if obj_t is None and text(obj) == "self":
                    obj_t = current_class
                if obj_t and f"{obj_t}.{mname}" in functions:
                    return functions[f"{obj_t}.{mname}"]["return_type"]
            return None
        if t == "binary_operator":
            l_t = literal_type(node.children[0], local_types, current_class)
            r_t = literal_type(node.children[2], local_types, current_class)
            op = text(node.children[1])
            if op == "+" and l_t == "STR" and r_t == "STR":
                return "STR"
            if l_t in ("INT", "FLOAT") and r_t in ("INT", "FLOAT"):
                return "FLOAT" if "FLOAT" in (l_t, r_t) else "INT"
            return None
        return None

    def local_scope_types(body_node, params, current_class=None):
        """Melacak tipe variabel lokal dari anotasi atau ekspresi assignment."""
        scope = dict(params)

        def visit(node):
            if node.type == "assignment":
                left = node.child_by_field_name("left")
                right = node.child_by_field_name("right")
                ann_t = node.child_by_field_name("type")
                if left is not None and left.type == "identifier":
                    name = text(left)
                    if ann_t is not None:
                        scope[name] = type_of_annotation(ann_t)
                    elif name not in scope or scope[name] is None:
                        scope[name] = literal_type(right, scope, current_class) if right is not None else None
            for c in node.children:
                if c.type not in ("function_definition", "class_definition"):
                    visit(c)

        if body_node is not None:
            visit(body_node)
        return scope

    # ---- Pass 1: kumpulkan nama kelas ----
    for node in root.children:
        if node.type == "class_definition":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                classes[text(name_node)] = {"attrs": {}}

    # ---- Pass 2: kumpulkan signature semua fungsi & method ----
    for node in root.children:
        if node.type == "function_definition":
            fname = text(node.child_by_field_name("name"))
            params, order = collect_params(node.child_by_field_name("parameters"))
            ret = type_of_annotation(node.child_by_field_name("return_type"))
            functions[fname] = {"params": params, "param_order": order, "return_type": ret}
        elif node.type == "class_definition":
            cname = text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            if body is None:
                continue
            for member in body.children:
                if member.type != "function_definition":
                    continue
                mname = text(member.child_by_field_name("name"))
                params, order = collect_params(member.child_by_field_name("parameters"))
                ret = type_of_annotation(member.child_by_field_name("return_type"))
                qname = f"{cname}.{mname}"
                functions[qname] = {"params": params, "param_order": order, "return_type": ret}
                mbody = member.child_by_field_name("body")
                if mbody is not None:
                    def collect_self_attrs(n):
                        if n.type == "assignment":
                            left = n.child_by_field_name("left")
                            right = n.child_by_field_name("right")
                            if left is not None and left.type == "attribute":
                                obj = left.child_by_field_name("object")
                                if obj is not None and text(obj) == "self":
                                    attr = text(left.child_by_field_name("attribute"))
                                    inferred = literal_type(right, params, cname) if right is not None else None
                                    if attr not in classes[cname]["attrs"] or classes[cname]["attrs"][attr] is None:
                                        classes[cname]["attrs"][attr] = inferred
                        for c in n.children:
                            collect_self_attrs(c)

                    collect_self_attrs(mbody)

    # ---- Pass 3: kumpulkan semua titik panggil (calls) ----
    calls = []

    def walk_calls(node, local_types, current_class):
        if node is None:
            return
        if node.type == "call":
            fn = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")
            callee = None
            if fn is not None:
                if fn.type == "identifier":
                    callee = text(fn)
                elif fn.type == "attribute":
                    obj = fn.child_by_field_name("object")
                    mname_node = fn.child_by_field_name("attribute")
                    if obj is not None and mname_node is not None:
                        obj_t = literal_type(obj, local_types, current_class)
                        mname = text(mname_node)
                        if obj_t and obj_t in classes:
                            callee = f"{obj_t}.{mname}"
                        elif text(obj) == "self" and current_class:
                            callee = f"{current_class}.{mname}"
            if callee is not None and args_node is not None:
                arg_types = []
                for a in args_node.children:
                    if a.is_named:
                        arg_types.append(literal_type(a, local_types, current_class))
                calls.append({
                    "line": node.start_point[0] + 1,
                    "callee": callee,
                    "arg_types": arg_types,
                })
        for c in node.children:
            if c.type not in ("function_definition", "class_definition"):
                walk_calls(c, local_types, current_class)

    top_scope = local_scope_types(root, {})
    for node in root.children:
        if node.type == "function_definition":
            fname = text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            scope = local_scope_types(body, functions[fname]["params"])
            walk_calls(body, scope, None)
        elif node.type == "class_definition":
            cname = text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            if body is None:
                continue
            for member in body.children:
                if member.type != "function_definition":
                    continue
                mname = text(member.child_by_field_name("name"))
                qname = f"{cname}.{mname}"
                mbody = member.child_by_field_name("body")
                scope = local_scope_types(mbody, functions[qname]["params"], cname)
                walk_calls(mbody, scope, cname)
        else:
            walk_calls(node, top_scope, None)

    return {"functions": functions, "classes": classes, "calls": calls}


def extract(src_path=SRC_PATH):
    """Membaca file Python, mem-parse menjadi CST, lalu mengekstrak program_info."""
    source = read_source(src_path)
    cst = parse_source(source)
    return extract_info(cst, source)


if __name__ == "__main__":
    info = extract()
    out_path = Path(__file__).resolve().parent / "program_info.json"
    out_path.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(info, indent=2, ensure_ascii=False))
