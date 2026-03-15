import sys
import ctypes
import llvmlite.binding as llvm

from lexer import Lexer
from parser import Parser
from codegen import CodeGen

def print_int(val):
    print(val)
    return 0
    
def test():
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()

    with open("fun.zest", "r") as f:
        source = f.read()

    lexer = Lexer(source)
    parser = Parser(lexer.tokenize())
    ast = parser.parse()
    codegen = CodeGen()
    llvm_module = codegen.generate_code(ast)
    llvm_ir = str(llvm_module)
    
    target = llvm.Target.from_default_triple()
    target_machine = target.create_target_machine()
    backing_mod = llvm.parse_assembly("")
    engine = llvm.create_mcjit_compiler(backing_mod, target_machine)
    
    mod = llvm.parse_assembly(llvm_ir)
    mod.verify()
    engine.add_module(mod)
    engine.finalize_object()
    engine.run_static_constructors()

    print("Functions in module:")
    for func in mod.functions:
        print(f" - {func.name}")
        
    print_func_val = mod.get_function("print_int")
    engine.add_global_mapping(
        print_func_val, 
        ctypes.cast(ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int32)(print_int), ctypes.c_void_p).value
    )
    
    ptr = engine.get_function_address("main")
    print(f"Address of main: {ptr}")

if __name__ == '__main__':
    test()
