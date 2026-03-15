from dataclasses import dataclass, field
from typing import List, Optional, Any

@dataclass
class ASTNode:
    pass

@dataclass
class IntLiteral(ASTNode):
    value: int

@dataclass
class StringLiteral(ASTNode):
    value: str

@dataclass
class PrintfCall(ASTNode):
    """printf("text ${var} more") — list of (is_expr, value)
    is_expr=False -> string segment, value is str
    is_expr=True  -> variable/expr to interpolate, value is ASTNode
    """
    parts: list  # List of (bool, str | ASTNode)

@dataclass
class Identifier(ASTNode):
    name: str

@dataclass
class BinaryOp(ASTNode):
    left: ASTNode
    operator: str  # '+', '-', '*', '/', '==', '!=', '<', '>', '<=', '>='
    right: ASTNode

@dataclass
class TypeDecl:
    base_type: str          # 'int32', 'int16', 'int64', 'dict'
    is_signed: bool = True
    key_type: Optional['TypeDecl'] = None   # for dict<K, V>
    val_type: Optional['TypeDecl'] = None

@dataclass
class TypedefDecl(ASTNode):
    """typedef dict<int32, int32> = mydict;"""
    alias: str
    target_type: TypeDecl

@dataclass
class LetDecl(ASTNode):
    name: str
    type_info: TypeDecl
    value: ASTNode

@dataclass
class AssignStmt(ASTNode):
    """x = expr;  (assignment to existing variable, not decl)"""
    name: str
    value: ASTNode

@dataclass
class ReturnStmt(ASTNode):
    value: ASTNode

@dataclass
class FunctionCall(ASTNode):
    name: str
    args: List[ASTNode]

@dataclass
class DictLiteral(ASTNode):
    elements: List[tuple]  # list of (key_node, val_node)

@dataclass
class DictAccess(ASTNode):
    dict_expr: ASTNode
    key_expr: ASTNode

@dataclass
class DictAssign(ASTNode):
    dict_expr: ASTNode
    key_expr: ASTNode
    value_expr: ASTNode

@dataclass
class Block(ASTNode):
    statements: List[ASTNode]

# ── Control Flow ──────────────────────────────────────────────────────────────

@dataclass
class IfStmt(ASTNode):
    """if (cond) { } else if (cond) { } else { }"""
    condition: ASTNode
    then_block: Block
    elif_clauses: List[tuple]   # List of (condition, Block)
    else_block: Optional[Block]

@dataclass
class ForLoop(ASTNode):
    """for (int32 x = 0, x < 10, x = x + 1) {}"""
    init: LetDecl           # variable declaration with init value
    condition: ASTNode      # loop condition expression
    post: ASTNode           # post-iteration statement (AssignStmt)
    body: Block

@dataclass
class ForInLoop(ASTNode):
    """for (int32 x) in d {}  — iterates over dict keys"""
    var_name: str
    var_type: TypeDecl
    dict_expr: ASTNode
    body: Block

# ── Functions & Modules ───────────────────────────────────────────────────────

@dataclass
class FunctionDecl(ASTNode):
    name: str
    args: List[tuple]       # List of (name, TypeDecl)
    return_type: Optional[TypeDecl]
    body: Block
    is_exported: bool = False
    is_default_export: bool = False

@dataclass
class ImportDecl(ASTNode):
    imported_names: List[str]
    module_path: str

@dataclass
class Program(ASTNode):
    imports: List[ImportDecl]
    functions: List[FunctionDecl]
    statements: List[ASTNode]
    typedefs: dict = field(default_factory=dict)  # alias -> TypeDecl
