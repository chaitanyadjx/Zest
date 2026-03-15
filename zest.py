"""
Zest Language Compiler & JIT Runner
Usage: python zest.py <file.zest>
"""
import sys
import ctypes
import traceback
import os
import llvmlite.binding as llvm
import llvmlite.ir as ir

def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    print("Uncaught exception", file=sys.stderr)
    traceback.print_exception(exc_type, exc_value, exc_traceback)

sys.excepthook = handle_exception

# Add compiler/ to the import path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "compiler"))

from lexer import Lexer
from parser import Parser
from codegen import CodeGen

# ──────────────────────────────────────────────────────────────────────────────
# JIT Engine
# ──────────────────────────────────────────────────────────────────────────────
def create_execution_engine():
    target = llvm.Target.from_default_triple()
    target_machine = target.create_target_machine()
    backing_mod = llvm.parse_assembly("")
    engine = llvm.create_mcjit_compiler(backing_mod, target_machine)
    return engine

# ──────────────────────────────────────────────────────────────────────────────
# Runtime callbacks (Python → LLVM)
# ──────────────────────────────────────────────────────────────────────────────
@ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32)
def print_int(val):
    print(val)
    return 0

@ctypes.CFUNCTYPE(None, ctypes.c_char_p)
def print_str(ptr):
    """Print a null-terminated C string with no newline."""
    if ptr:
        sys.stdout.write(ptr.decode('utf-8', errors='replace'))
        sys.stdout.flush()

# Dictionary storage
_DICT_STORAGE = {}
_NEXT_DICT_ID = 1

@ctypes.CFUNCTYPE(ctypes.c_int32)
def dict_create():
    global _NEXT_DICT_ID
    dict_id = _NEXT_DICT_ID
    _NEXT_DICT_ID += 1
    _DICT_STORAGE[dict_id] = {}
    return dict_id

@ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)
def dict_set(dict_id, key, value):
    if dict_id in _DICT_STORAGE:
        _DICT_STORAGE[dict_id][key] = value
    return 0

@ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)
def dict_get(dict_id, key):
    if dict_id in _DICT_STORAGE:
        return _DICT_STORAGE[dict_id].get(key, 0)
    return 0

@ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32)
def dict_count(dict_id):
    """Return number of keys in a dict."""
    if dict_id in _DICT_STORAGE:
        return len(_DICT_STORAGE[dict_id])
    return 0

@ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)
def dict_key_at(dict_id, index):
    """Return the nth key of a dict (insertion order via list)."""
    if dict_id in _DICT_STORAGE:
        keys = list(_DICT_STORAGE[dict_id].keys())
        if 0 <= index < len(keys):
            return keys[index]
    return 0

# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────
def main():
    if len(sys.argv) < 2:
        print("Usage: python zest.py <file.zest>")
        sys.exit(1)

    filename = sys.argv[1]
    # Support running from project root with examples/ prefix
    if not os.path.exists(filename) and os.path.exists(os.path.join("examples", filename)):
        filename = os.path.join("examples", filename)

    with open(filename, "r") as f:
        source = f.read()

    lexer = Lexer(source)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    ast = parser.parse()

    # Track compiled modules to avoid import loops
    compiled_modules = set()
    compiled_modules.add(os.path.abspath(filename))

    # Setup JIT
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()
    engine = create_execution_engine()

    def resolve_imports(program_ast, base_dir):
        """Flatten all imported ASTs into the main program's function list."""
        for imp in program_ast.imports:
            mod_path = imp.module_path.strip('"\'')
            full_path = os.path.join(base_dir, mod_path)

            if os.path.abspath(full_path) in compiled_modules:
                continue
            compiled_modules.add(os.path.abspath(full_path))

            with open(full_path, "r") as imp_f:
                imp_source = imp_f.read()

            imp_lexer = Lexer(imp_source)
            imp_parser = Parser(imp_lexer.tokenize())
            imp_ast = imp_parser.parse()

            # Recurse
            resolve_imports(imp_ast, os.path.dirname(full_path))

            # Merge functions into main AST
            program_ast.functions.extend(imp_ast.functions)

        # Clear processed imports so CodeGen doesn't re-visit them
        program_ast.imports = []

    resolve_imports(ast, os.path.dirname(os.path.abspath(filename)))

    # Compile merged AST → LLVM IR
    codegen = CodeGen()
    llvm_module = codegen.generate_code(ast)
    llvm_ir = str(llvm_module)

    main_mod = llvm.parse_assembly(llvm_ir)
    main_mod.verify()

    # Register Python runtime symbols
    global _C_BINDINGS
    _C_BINDINGS = []

    def register_symbol(name, cfunc_obj):
        _C_BINDINGS.append(cfunc_obj)
        addr = ctypes.cast(cfunc_obj, ctypes.c_void_p).value
        llvm.add_symbol(name, addr)

    register_symbol("print_int",  ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32)(print_int))
    register_symbol("print_str",  ctypes.CFUNCTYPE(None, ctypes.c_char_p)(print_str))
    register_symbol("dict_create",ctypes.CFUNCTYPE(ctypes.c_int32)(dict_create))
    register_symbol("dict_set",   ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)(dict_set))
    register_symbol("dict_get",   ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)(dict_get))
    register_symbol("dict_count", ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32)(dict_count))
    register_symbol("dict_key_at",ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)(dict_key_at))

    try:
        engine.add_module(main_mod)
    except Exception as e:
        print("Compilation error:", e, file=sys.stderr)
        sys.exit(1)

    engine.finalize_object()
    engine.run_static_constructors()

    # Keep JIT alive
    global _KEEP_ENGINE_ALIVE
    _KEEP_ENGINE_ALIVE = (engine, main_mod)

    func_ptr = engine.get_function_address("main")
    if not func_ptr:
        print("Error: 'main' function not found.", file=sys.stderr)
        sys.exit(1)

    # Determine if main returns void or int32
    main_ast = next((f for f in ast.functions if f.name == "main"), None)
    is_void = (main_ast.return_type is None) if main_ast else True

    if is_void:
        c_main = ctypes.CFUNCTYPE(None)(func_ptr)
        c_main()
        sys.exit(0)
    else:
        c_main = ctypes.CFUNCTYPE(ctypes.c_int32)(func_ptr)
        res = c_main()
        sys.exit(res)


if __name__ == "__main__":
    main()
