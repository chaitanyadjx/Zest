import llvmlite.ir as ir
import llvmlite.binding as llvm
from ast_nodes import *

class CodeGen:
    def __init__(self):
        self.module = ir.Module(name="zest_module")
        
        # Define external types
        self.i16 = ir.IntType(16)
        self.i32 = ir.IntType(32)
        self.i64 = ir.IntType(64)
        self.dict_ptr = self.i32 # Dictionaries are represented as i32 IDs returned by our runtime
        
        # State
        self.builder: ir.IRBuilder = None
        self.func_symtab = {}
        
        # Current function context
        self.current_function = None
        self.local_symtab = {}
        
        # Add external runtime declarations
        
        # print_int(i32)
        print_ty = ir.FunctionType(self.i32, [self.i32])
        self.print_func = ir.Function(self.module, print_ty, name="print_int")
        self.func_symtab["print"] = self.print_func
        
        # dict_create() -> i32
        dict_create_ty = ir.FunctionType(self.i32, [])
        self.dict_create_func = ir.Function(self.module, dict_create_ty, name="dict_create")
        self.func_symtab["dict_create"] = self.dict_create_func
        
        # dict_set(i32, i32, i32) -> i32
        dict_set_ty = ir.FunctionType(self.i32, [self.i32, self.i32, self.i32])
        self.dict_set_func = ir.Function(self.module, dict_set_ty, name="dict_set")
        self.func_symtab["dict_set"] = self.dict_set_func
        
        # dict_get(i32, i32) -> i32
        dict_get_ty = ir.FunctionType(self.i32, [self.i32, self.i32])
        self.dict_get_func = ir.Function(self.module, dict_get_ty, name="dict_get")
        self.func_symtab["dict_get"] = self.dict_get_func

        # print_str(i8*) -> void  — prints a C string (no newline)
        i8_ptr = ir.PointerType(ir.IntType(8))
        print_str_ty = ir.FunctionType(ir.VoidType(), [i8_ptr])
        self.print_str_func = ir.Function(self.module, print_str_ty, name="print_str")
        self.func_symtab["print_str"] = self.print_str_func

        # dict_count(i32) -> i32   — number of keys in a dict
        dict_count_ty = ir.FunctionType(self.i32, [self.i32])
        self.dict_count_func = ir.Function(self.module, dict_count_ty, name="dict_count")

        # dict_key_at(i32, i32) -> i32  — nth key of a dict
        dict_key_at_ty = ir.FunctionType(self.i32, [self.i32, self.i32])
        self.dict_key_at_func = ir.Function(self.module, dict_key_at_ty, name="dict_key_at")
        
        # counter for unique global string names
        self._str_counter = 0
        self._block_counter = 0

    def _get_ir_type(self, type_decl: TypeDecl) -> ir.Type:
        if type_decl is None:
            return ir.VoidType()
        
        if type_decl.base_type == "int16":
            return self.i16
        elif type_decl.base_type == "int32":
            return self.i32
        elif type_decl.base_type == "int64":
            return self.i64
        elif type_decl.base_type == "dict":
            return self.dict_ptr
        else:
            raise ValueError(f"Unknown type: {type_decl.base_type}")

    def generate_code(self, node: ASTNode):
        if isinstance(node, Program):
            # Pre-declare all functions so we don't get DuplicateNameError when internal functions call them
            for func_node in node.functions:
                ret_type = self._get_ir_type(func_node.return_type)
                arg_types = [self._get_ir_type(arg_type) for _, arg_type in func_node.args]
                func_type = ir.FunctionType(ret_type, arg_types)
                
                # If we lazily defined it, reuse it, otherwise declare it
                try:
                    func = self.module.get_global(func_node.name)
                except KeyError:
                    func = ir.Function(self.module, func_type, name=func_node.name)
                    
                if func_node.is_exported:
                    func.linkage = 'external'
                self.func_symtab[func_node.name] = func

            for func in node.functions:
                self.generate_code(func)
            for stmt in node.statements:
                # We expect top-level statements like main() to be handled if we wanted
                # to run them directly or emit them somewhere.
                # In Zest, maybe we just want to compile the functions and then call main?
                # For `fun.zest` we have a `main()` call at the bottom.
                pass
            return self.module
            
        elif isinstance(node, ImportDecl):
            # To actually create the correct IR function signature for an imported
            # function, we would need a multi-pass compiler or a module symbol table.
            # For this toy JIT, we will lazily define them as i32(i32, ...)
            # when they are called, OR assume they are already defined by the JIT engine.
            # Actually, LLVM IR requires the declaration before use. Since we don't have
            # the AST of the imported module here, we will just declare them as taking 
            # varargs and returning i32. This works in a toy JIT on x86-64 mostly.
            # Or better, we can modify the compiler to share a global table of function signatures.
            pass
            
        elif isinstance(node, FunctionDecl):
            # Because we pre-declare in Program, just fetch it
            func = self.func_symtab[node.name]
            ret_type = self._get_ir_type(node.return_type)
            
            self.current_function = func
            self.local_symtab = {}
            
            # Name the arguments
            for i, (arg_name, _) in enumerate(node.args):
                func.args[i].name = arg_name
            
            # Create entry block
            block = func.append_basic_block(name="entry")
            self.builder = ir.IRBuilder(block)
            
            # Allocate space for arguments and store them
            for i, (arg_name, arg_type_decl) in enumerate(node.args):
                arg_ir_type = self._get_ir_type(arg_type_decl)
                ptr = self.builder.alloca(arg_ir_type, name=arg_name)
                self.builder.store(func.args[i], ptr)
                self.local_symtab[arg_name] = ptr
                
            # Generate body
            self.generate_code(node.body)
            
            # If function hasn't been terminated with a return yet, add one
            # Defaults to 0 for ints, void for void
            if not self.builder.block.is_terminated:
                if isinstance(ret_type, ir.IntType):
                    self.builder.ret(ir.Constant(ret_type, 0))
                else:
                    self.builder.ret_void()

        elif isinstance(node, Block):
            for stmt in node.statements:
                self.generate_code(stmt)

        elif isinstance(node, LetDecl):
            val = self.generate_code(node.value)
            type_val = self._get_ir_type(node.type_info)
            
            # Simple cast if types don't match (e.g., int literal to int16)
            if val.type != type_val:
                if isinstance(val.type, ir.IntType) and isinstance(type_val, ir.IntType):
                    if val.type.width < type_val.width:
                        # Extension
                        if node.type_info.is_signed:
                            val = self.builder.sext(val, type_val)
                        else:
                            val = self.builder.zext(val, type_val)
                    else:
                        # Truncation
                        val = self.builder.trunc(val, type_val)
                        
            ptr = self.builder.alloca(type_val, name=node.name)
            self.builder.store(val, ptr)
            self.local_symtab[node.name] = ptr

        elif isinstance(node, ReturnStmt):
            val = self.generate_code(node.value)
            # Ensure return type matches function signature
            expected_ret_type = self.current_function.function_type.return_type
            if val.type != expected_ret_type:
                if isinstance(val.type, ir.IntType) and isinstance(expected_ret_type, ir.IntType):
                    if val.type.width > expected_ret_type.width:
                        val = self.builder.trunc(val, expected_ret_type)
                    else:
                        val = self.builder.sext(val, expected_ret_type)
            self.builder.ret(val)

        elif isinstance(node, FunctionCall):
            func_name = node.name
            args = [self.generate_code(arg) for arg in node.args]
            
            if func_name not in self.func_symtab:
                # If we have proper module resolution, the AST of imported files
                # would be available. For now, since `main.py` links IR modules,
                # we just declare external functions using the types they're called with.
                # WARNING: This means the caller dictates the signature, which causes
                # undefined behavior if it doesn't match the callee exactly.
                # To fix this, we should pass a global symbol table into CodeGen.
                arg_types = [arg.type for arg in args]
                
                # Zest hardcodes all functions without explicit types to return i32
                gen_ty = ir.FunctionType(self.i32, arg_types)
                if hasattr(self, 'global_symtab') and func_name in self.global_symtab:
                    # If we have a global symtab passed down, use the real return type
                    gen_ty = self.global_symtab[func_name]
                    
                # Create if it doesn't exist to prevent DuplicateNameError
                try:
                    ext_func = self.module.get_global(func_name)
                except KeyError:
                    ext_func = ir.Function(self.module, gen_ty, name=func_name)
                    ext_func.linkage = 'external'
                
                self.func_symtab[func_name] = ext_func
            
            func = self.func_symtab[func_name]
            
            # Cast arguments to expected types
            cast_args = []
            for i, arg in enumerate(args):
                expected_type = func.type.pointee.args[i]
                if arg.type != expected_type:
                    if isinstance(arg.type, ir.IntType) and isinstance(expected_type, ir.IntType):
                        if arg.type.width > expected_type.width:
                            arg = self.builder.trunc(arg, expected_type)
                        else:
                            arg = self.builder.sext(arg, expected_type)
                cast_args.append(arg)
                
            ret_val = self.builder.call(func, cast_args)
            
            # Zest variables are all i32 by default in the parser if not specified.
            # Upcast the return value to i32 if the external function returns something smaller
            if isinstance(ret_val.type, ir.IntType) and ret_val.type.width < 32:
                ret_val = self.builder.sext(ret_val, self.i32)
                
            return ret_val

        elif isinstance(node, BinaryOp):
            lhs = self.generate_code(node.left)
            rhs = self.generate_code(node.right)
            
            # Upcast to matching types if needed
            if lhs.type != rhs.type:
                if isinstance(lhs.type, ir.IntType) and isinstance(rhs.type, ir.IntType):
                    max_width = max(lhs.type.width, rhs.type.width)
                    target_type = ir.IntType(max_width)
                    if lhs.type.width < max_width: lhs = self.builder.sext(lhs, target_type)
                    if rhs.type.width < max_width: rhs = self.builder.sext(rhs, target_type)
            
            if node.operator == '+':
                return self.builder.add(lhs, rhs, name="addtmp")
            elif node.operator == '-':
                return self.builder.sub(lhs, rhs, name="subtmp")
            elif node.operator == '*':
                return self.builder.mul(lhs, rhs, name="multmp")
            # Comparison operators → i1 result, then zext to i32 so it's usable everywhere
            elif node.operator == '==':
                return self.builder.zext(self.builder.icmp_signed('==', lhs, rhs), self.i32)
            elif node.operator == '!=':
                return self.builder.zext(self.builder.icmp_signed('!=', lhs, rhs), self.i32)
            elif node.operator == '<':
                return self.builder.zext(self.builder.icmp_signed('<', lhs, rhs), self.i32)
            elif node.operator == '>':
                return self.builder.zext(self.builder.icmp_signed('>', lhs, rhs), self.i32)
            elif node.operator == '<=':
                return self.builder.zext(self.builder.icmp_signed('<=', lhs, rhs), self.i32)
            elif node.operator == '>=':
                return self.builder.zext(self.builder.icmp_signed('>=', lhs, rhs), self.i32)
            else:
                raise ValueError(f"Unknown operator: {node.operator}")

        elif isinstance(node, DictLiteral):
            # 1. Call dict_create()
            dict_ptr = self.builder.call(self.dict_create_func, [])
            
            # 2. Add elements via dict_set()
            for key_node, val_node in node.elements:
                k = self.generate_code(key_node)
                v = self.generate_code(val_node)
                # Cast to i32 if needed since runtime expects i32
                if k.type != self.i32:
                    k = self.builder.trunc(k, self.i32) if k.type.width > 32 else self.builder.sext(k, self.i32)
                if v.type != self.i32:
                    v = self.builder.trunc(v, self.i32) if v.type.width > 32 else self.builder.sext(v, self.i32)
                    
                self.builder.call(self.dict_set_func, [dict_ptr, k, v])
                
            return dict_ptr
            
        elif isinstance(node, DictAccess):
            dict_expr = self.generate_code(node.dict_expr)
            key_expr = self.generate_code(node.key_expr)
            if key_expr.type != self.i32:
                key_expr = self.builder.trunc(key_expr, self.i32) if key_expr.type.width > 32 else self.builder.sext(key_expr, self.i32)
            return self.builder.call(self.dict_get_func, [dict_expr, key_expr])
            
        elif isinstance(node, DictAssign):
            dict_expr = self.generate_code(node.dict_expr)
            key_expr = self.generate_code(node.key_expr)
            val_expr = self.generate_code(node.value_expr)
            
            if key_expr.type != self.i32:
                key_expr = self.builder.trunc(key_expr, self.i32) if key_expr.type.width > 32 else self.builder.sext(key_expr, self.i32)
            if val_expr.type != self.i32:
                val_expr = self.builder.trunc(val_expr, self.i32) if val_expr.type.width > 32 else self.builder.sext(val_expr, self.i32)
                
            self.builder.call(self.dict_set_func, [dict_expr, key_expr, val_expr])
            return val_expr

        elif isinstance(node, IntLiteral):
            return ir.Constant(self.i32, node.value)

        elif isinstance(node, Identifier):
            if node.name not in self.local_symtab:
                raise ValueError(f"Unknown variable: {node.name}")
            ptr = self.local_symtab[node.name]
            return self.builder.load(ptr, name=node.name+"_val")

        elif isinstance(node, AssignStmt):
            # Re-assign an existing variable
            if node.name not in self.local_symtab:
                raise ValueError(f"Unknown variable in assignment: {node.name}")
            val = self.generate_code(node.value)
            ptr = self.local_symtab[node.name]
            target_ty = ptr.type.pointee
            if val.type != target_ty:
                if isinstance(val.type, ir.IntType) and isinstance(target_ty, ir.IntType):
                    val = self.builder.trunc(val, target_ty) if val.type.width > target_ty.width else self.builder.sext(val, target_ty)
            self.builder.store(val, ptr)

        # ── If / Else If / Else ───────────────────────────────────────────────
        elif isinstance(node, IfStmt):
            self._block_counter += 1
            n = self._block_counter

            # Evaluate condition: compare != 0
            cond_val = self.generate_code(node.condition)
            if cond_val.type != ir.IntType(1):
                cond_val = self.builder.icmp_signed('!=', cond_val, ir.Constant(cond_val.type, 0))

            func = self.current_function
            merge_bb = func.append_basic_block(f"if_merge_{n}")

            # Build all the branches in reverse so we have the "next" target
            # We build: then_bb → (elif_bbs...) → else_bb → merge_bb
            else_bb = merge_bb
            if node.else_block:
                else_bb = func.append_basic_block(f"else_{n}")

            # Build elif blocks in reverse
            elif_bbs = []
            for i, (elif_cond, elif_block) in enumerate(reversed(node.elif_clauses)):
                elif_bb = func.append_basic_block(f"elif_{n}_{len(node.elif_clauses)-1-i}")
                elif_bbs.insert(0, elif_bb)

            then_bb = func.append_basic_block(f"then_{n}")

            # Emit the top-level branch
            first_false_bb = elif_bbs[0] if elif_bbs else else_bb
            self.builder.cbranch(cond_val, then_bb, first_false_bb)

            # Emit then block
            self.builder.position_at_end(then_bb)
            self.generate_code(node.then_block)
            if not self.builder.block.is_terminated:
                self.builder.branch(merge_bb)

            # Emit elif blocks
            for i, (elif_cond, elif_block) in enumerate(node.elif_clauses):
                self.builder.position_at_end(elif_bbs[i])
                ev = self.generate_code(elif_cond)
                if ev.type != ir.IntType(1):
                    ev = self.builder.icmp_signed('!=', ev, ir.Constant(ev.type, 0))
                next_false = elif_bbs[i+1] if i+1 < len(elif_bbs) else else_bb
                elif_true_bb = func.append_basic_block(f"elif_body_{n}_{i}")
                self.builder.cbranch(ev, elif_true_bb, next_false)

                self.builder.position_at_end(elif_true_bb)
                self.generate_code(elif_block)
                if not self.builder.block.is_terminated:
                    self.builder.branch(merge_bb)

            # Emit else block
            if node.else_block:
                self.builder.position_at_end(else_bb)
                self.generate_code(node.else_block)
                if not self.builder.block.is_terminated:
                    self.builder.branch(merge_bb)

            self.builder.position_at_end(merge_bb)

        # ── C-style For Loop ──────────────────────────────────────────────────
        elif isinstance(node, ForLoop):
            self._block_counter += 1
            n = self._block_counter
            func = self.current_function

            # Emit init (LetDecl — allocates the loop variable)
            self.generate_code(node.init)

            # Create loop blocks
            cond_bb = func.append_basic_block(f"for_cond_{n}")
            body_bb = func.append_basic_block(f"for_body_{n}")
            post_bb = func.append_basic_block(f"for_post_{n}")
            after_bb = func.append_basic_block(f"for_after_{n}")

            self.builder.branch(cond_bb)

            # Condition check
            self.builder.position_at_end(cond_bb)
            cond_val = self.generate_code(node.condition)
            if cond_val.type != ir.IntType(1):
                cond_val = self.builder.icmp_signed('!=', cond_val, ir.Constant(cond_val.type, 0))
            self.builder.cbranch(cond_val, body_bb, after_bb)

            # Body
            self.builder.position_at_end(body_bb)
            self.generate_code(node.body)
            if not self.builder.block.is_terminated:
                self.builder.branch(post_bb)

            # Post step (e.g. x = x + 1)
            self.builder.position_at_end(post_bb)
            self.generate_code(node.post)
            if not self.builder.block.is_terminated:
                self.builder.branch(cond_bb)

            self.builder.position_at_end(after_bb)

        # ── For-in Loop (dict key iterator) ──────────────────────────────────
        elif isinstance(node, ForInLoop):
            self._block_counter += 1
            n = self._block_counter
            func = self.current_function

            dict_val = self.generate_code(node.dict_expr)

            # i = 0 (hidden index variable)
            idx_ptr = self.builder.alloca(self.i32, name=f"_forin_idx_{n}")
            self.builder.store(ir.Constant(self.i32, 0), idx_ptr)

            # count = dict_count(dict)
            count_val = self.builder.call(self.dict_count_func, [dict_val], name=f"_forin_count_{n}")
            count_ptr = self.builder.alloca(self.i32, name=f"_forin_count_ptr_{n}")
            self.builder.store(count_val, count_ptr)

            # Loop variable allocation
            key_ir_ty = self._get_ir_type(node.var_type)
            key_ptr = self.builder.alloca(key_ir_ty, name=node.var_name)
            self.local_symtab[node.var_name] = key_ptr

            cond_bb = func.append_basic_block(f"forin_cond_{n}")
            body_bb = func.append_basic_block(f"forin_body_{n}")
            post_bb = func.append_basic_block(f"forin_post_{n}")
            after_bb = func.append_basic_block(f"forin_after_{n}")

            self.builder.branch(cond_bb)

            # Condition: idx < count
            self.builder.position_at_end(cond_bb)
            idx_v = self.builder.load(idx_ptr, name="idx")
            cnt_v = self.builder.load(count_ptr, name="cnt")
            cond_val = self.builder.icmp_signed('<', idx_v, cnt_v)
            self.builder.cbranch(cond_val, body_bb, after_bb)

            # Body: load key = dict_key_at(dict, idx)
            self.builder.position_at_end(body_bb)
            idx_v2 = self.builder.load(idx_ptr, name="idx2")
            key_val = self.builder.call(self.dict_key_at_func, [dict_val, idx_v2])
            if key_ir_ty != self.i32:
                key_val = self.builder.trunc(key_val, key_ir_ty) if self.i32.width > key_ir_ty.width else self.builder.sext(key_val, key_ir_ty)
            self.builder.store(key_val, key_ptr)
            self.generate_code(node.body)
            if not self.builder.block.is_terminated:
                self.builder.branch(post_bb)

            # Post: idx = idx + 1
            self.builder.position_at_end(post_bb)
            idx_v3 = self.builder.load(idx_ptr)
            new_idx = self.builder.add(idx_v3, ir.Constant(self.i32, 1))
            self.builder.store(new_idx, idx_ptr)
            self.builder.branch(cond_bb)

            self.builder.position_at_end(after_bb)
            # Remove loop var from scope
            del self.local_symtab[node.var_name]

        elif isinstance(node, PrintfCall):
            # Emit each part of the f-string in sequence.
            # String segments -> global i8* constant -> call print_str
            # Identifier parts -> load variable -> call print_int
            for is_expr, part in node.parts:
                if not is_expr:
                    # Convert Python escape sequences (e.g. \n) in the string
                    text = part.encode('raw_unicode_escape').decode('unicode_escape')
                    encoded = (text + '\0').encode('utf8')
                    arr_ty = ir.ArrayType(ir.IntType(8), len(encoded))
                    # Unique global name
                    gname = f".str{self._str_counter}"
                    self._str_counter += 1
                    gvar = ir.GlobalVariable(self.module, arr_ty, name=gname)
                    gvar.global_constant = True
                    gvar.linkage = 'internal'
                    gvar.initializer = ir.Constant(arr_ty, bytearray(encoded))
                    # GEP to get i8* pointer to first element
                    zero = ir.Constant(ir.IntType(32), 0)
                    ptr = self.builder.gep(gvar, [zero, zero], inbounds=True)
                    self.builder.call(self.print_str_func, [ptr])
                else:
                    # It's an Identifier (or expression) — emit as print_int
                    val = self.generate_code(part)
                    # Upcast to i32 if needed
                    if isinstance(val.type, ir.IntType) and val.type.width != 32:
                        val = self.builder.sext(val, self.i32)
                    self.builder.call(self.print_func, [val])
            return None

        else:
            raise NotImplementedError(f"AST Node {type(node)} generation not implemented")

if __name__ == '__main__':
    from lexer import Lexer
    from parser import Parser
    
    with open("dict_test.zest", "r") as f:
        source = f.read()
        
    lexer = Lexer(source)
    parser = Parser(lexer.tokenize())
    ast = parser.parse()
    
    codegen = CodeGen()
    codegen.generate_code(ast)
    
    print(codegen.module)
