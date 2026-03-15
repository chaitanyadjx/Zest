from typing import List, Optional
from lexer import Token, TokenType
from ast_nodes import *

# Comparison operator token types
_COMPARISON_OPS = {
    TokenType.EQEQ: '==',
    TokenType.NEQ:  '!=',
    TokenType.LT:   '<',
    TokenType.GT:   '>',
    TokenType.LE:   '<=',
    TokenType.GE:   '>=',
}

class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0
        self._typedefs: dict = {}   # alias -> TypeDecl

    def current(self) -> Token:
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return self.tokens[-1]

    def peek(self, offset=1) -> Token:
        pos = self.pos + offset
        if pos < len(self.tokens):
            return self.tokens[pos]
        return self.tokens[-1]

    def advance(self) -> Token:
        token = self.current()
        self.pos += 1
        return token

    def consume(self, expected_type: TokenType, error_msg: str) -> Token:
        token = self.current()
        if token.type == expected_type:
            return self.advance()
        raise SyntaxError(
            f"{error_msg} at line {token.line}, col {token.column}. Found {token.type} ('{token.value}')"
        )

    # ──────────────────────────────────────────────────────────────────────────
    # Top-level parse
    # ──────────────────────────────────────────────────────────────────────────
    def parse(self) -> Program:
        imports = []
        functions = []
        statements = []
        typedefs = {}

        while self.current().type != TokenType.EOF:
            if self.current().type in (TokenType.FUN, TokenType.EXPORT):
                functions.append(self.parse_function_decl())
            elif self.current().type == TokenType.IMPORT:
                imports.append(self.parse_import_decl())
            elif self.current().type == TokenType.TYPEDEF:
                td = self.parse_typedef()
                typedefs[td.alias] = td.target_type
                self._typedefs[td.alias] = td.target_type
            else:
                statements.append(self.parse_statement())

        return Program(imports, functions, statements, typedefs)

    # ──────────────────────────────────────────────────────────────────────────
    # Type parsing
    # ──────────────────────────────────────────────────────────────────────────
    def parse_type(self) -> TypeDecl:
        is_signed = True

        if self.current().type == TokenType.UNSIGNED:
            is_signed = False
            self.advance()
        elif self.current().type == TokenType.SIGNED:
            is_signed = True
            self.advance()

        token = self.current()

        if token.type == TokenType.INT_TYPE:
            self.advance()
            return TypeDecl("int32", is_signed)
        elif token.type == TokenType.INT16_TYPE:
            self.advance()
            return TypeDecl("int16", is_signed)
        elif token.type == TokenType.INT64_TYPE:
            self.advance()
            return TypeDecl("int64", is_signed)
        elif token.type == TokenType.DICT:
            self.advance()
            key_type = TypeDecl("int32")
            val_type = TypeDecl("int32")
            # Optional generic parameters: dict<K, V>
            if self.current().type == TokenType.LT:
                self.advance()  # consume '<'
                key_type = self.parse_type()
                self.consume(TokenType.COMMA, "Expected ',' in dict type")
                val_type = self.parse_type()
                self.consume(TokenType.GT, "Expected '>' to close dict type")
            return TypeDecl("dict", is_signed, key_type, val_type)
        elif token.type == TokenType.IDENTIFIER:
            # typedef alias
            alias = token.value
            if alias in self._typedefs:
                self.advance()
                return self._typedefs[alias]
            raise SyntaxError(
                f"Unknown type alias '{alias}' at line {token.line}, col {token.column}"
            )
        else:
            raise SyntaxError(
                f"Expected a type at line {token.line}, col {token.column}. Found {token.type}"
            )

    # ──────────────────────────────────────────────────────────────────────────
    # Typedef
    # ──────────────────────────────────────────────────────────────────────────
    def parse_typedef(self) -> TypedefDecl:
        """typedef dict<int32, int32> = intdict;"""
        self.consume(TokenType.TYPEDEF, "Expected 'typedef'")
        target_type = self.parse_type()
        self.consume(TokenType.EQUALS, "Expected '=' in typedef")
        alias = self.consume(TokenType.IDENTIFIER, "Expected alias name in typedef").value
        self.consume(TokenType.SEMICOLON, "Expected ';' after typedef")
        return TypedefDecl(alias, target_type)

    # ──────────────────────────────────────────────────────────────────────────
    # Import / Export / Function
    # ──────────────────────────────────────────────────────────────────────────
    def parse_import_decl(self) -> ImportDecl:
        self.consume(TokenType.IMPORT, "Expected 'import'")
        self.consume(TokenType.LBRACE, "Expected '{' for import list")
        imported_names = []
        if self.current().type != TokenType.RBRACE:
            imported_names.append(
                self.consume(TokenType.IDENTIFIER, "Expected identifier").value
            )
            while self.current().type == TokenType.COMMA:
                self.advance()
                imported_names.append(
                    self.consume(TokenType.IDENTIFIER, "Expected identifier").value
                )
        self.consume(TokenType.RBRACE, "Expected '}'")
        self.consume(TokenType.FROM, "Expected 'from'")
        module_path = self.consume(TokenType.STRING_LITERAL, "Expected module path").value
        self.consume(TokenType.SEMICOLON, "Expected ';'")
        return ImportDecl(imported_names, module_path)

    def parse_function_decl(self) -> FunctionDecl:
        is_exported = False
        is_default_export = False
        if self.current().type == TokenType.EXPORT:
            is_exported = True
            self.advance()
            if self.current().type == TokenType.DEFAULT:
                is_default_export = True
                self.advance()

        self.consume(TokenType.FUN, "Expected 'fun'")
        name = self.consume(TokenType.IDENTIFIER, "Expected function name").value
        self.consume(TokenType.LPAREN, "Expected '('")

        args = []
        if self.current().type != TokenType.RPAREN:
            args.append(self.parse_arg_decl())
            while self.current().type == TokenType.COMMA:
                self.advance()
                args.append(self.parse_arg_decl())
        self.consume(TokenType.RPAREN, "Expected ')'")

        ret_type = None
        if self.current().type == TokenType.ARROW:
            self.advance()
            self.consume(TokenType.LPAREN, "Expected '(' for return type")
            ret_type = self.parse_type()
            self.consume(TokenType.RPAREN, "Expected ')' after return type")

        body = self.parse_block()
        return FunctionDecl(name, args, ret_type, body, is_exported, is_default_export)

    def parse_arg_decl(self) -> tuple:
        name = self.consume(TokenType.IDENTIFIER, "Expected argument name").value
        self.consume(TokenType.COLON, "Expected ':'")
        return (name, self.parse_type())

    # ──────────────────────────────────────────────────────────────────────────
    # Blocks & Statements
    # ──────────────────────────────────────────────────────────────────────────
    def parse_block(self) -> Block:
        self.consume(TokenType.LBRACE, "Expected '{'")
        statements = []
        while self.current().type not in (TokenType.RBRACE, TokenType.EOF):
            statements.append(self.parse_statement())
        self.consume(TokenType.RBRACE, "Expected '}'")
        return Block(statements)

    def parse_statement(self) -> ASTNode:
        tok = self.current()

        if tok.type == TokenType.LET:
            return self.parse_let_decl()
        elif tok.type == TokenType.RETURN:
            return self.parse_return_stmt()
        elif tok.type == TokenType.PRINT:
            return self.parse_print_stmt()
        elif tok.type == TokenType.PRINTF:
            return self.parse_printf_stmt()
        elif tok.type == TokenType.IF:
            return self.parse_if_stmt()
        elif tok.type == TokenType.FOR:
            return self.parse_for_stmt()
        else:
            # Expression statement: function call, dict access/assign, bare var assign
            expr = self.parse_expression()

            if self.current().type == TokenType.EQUALS:
                self.advance()
                val_expr = self.parse_expression()
                self.consume(TokenType.SEMICOLON, "Expected ';'")
                if isinstance(expr, DictAccess):
                    return DictAssign(expr.dict_expr, expr.key_expr, val_expr)
                elif isinstance(expr, Identifier):
                    return AssignStmt(expr.name, val_expr)
                else:
                    raise SyntaxError(
                        f"Invalid assignment target at line {tok.line}"
                    )

            self.consume(TokenType.SEMICOLON, "Expected ';'")
            return expr

    # ──────────────────────────────────────────────────────────────────────────
    # Simple statements
    # ──────────────────────────────────────────────────────────────────────────
    def parse_let_decl(self) -> LetDecl:
        self.consume(TokenType.LET, "Expected 'let'")
        name = self.consume(TokenType.IDENTIFIER, "Expected variable name").value
        self.consume(TokenType.COLON, "Expected ':'")
        type_info = self.parse_type()
        self.consume(TokenType.EQUALS, "Expected '='")
        val_expr = self.parse_expression()
        self.consume(TokenType.SEMICOLON, "Expected ';'")
        return LetDecl(name, type_info, val_expr)

    def parse_return_stmt(self) -> ReturnStmt:
        self.consume(TokenType.RETURN, "Expected 'return'")
        val_expr = self.parse_expression()
        self.consume(TokenType.SEMICOLON, "Expected ';'")
        return ReturnStmt(val_expr)

    def parse_print_stmt(self) -> FunctionCall:
        self.consume(TokenType.PRINT, "Expected 'print'")
        self.consume(TokenType.LPAREN, "Expected '('")
        arg = self.parse_expression()
        self.consume(TokenType.RPAREN, "Expected ')'")
        self.consume(TokenType.SEMICOLON, "Expected ';'")
        return FunctionCall("print", [arg])

    def parse_printf_stmt(self) -> PrintfCall:
        self.consume(TokenType.PRINTF, "Expected 'printf'")
        self.consume(TokenType.LPAREN, "Expected '('")
        fmt_token = self.consume(TokenType.STRING_LITERAL, "Expected format string")
        raw = fmt_token.value

        parts = []
        i = 0
        segment = ""
        while i < len(raw):
            if raw[i] == '$' and i + 1 < len(raw) and raw[i+1] == '{':
                if segment:
                    parts.append((False, segment))
                    segment = ""
                j = i + 2
                while j < len(raw) and raw[j] != '}':
                    j += 1
                var_name = raw[i+2:j]
                parts.append((True, Identifier(var_name)))
                i = j + 1
            else:
                segment += raw[i]
                i += 1
        segment += '\\n'
        parts.append((False, segment))

        self.consume(TokenType.RPAREN, "Expected ')'")
        self.consume(TokenType.SEMICOLON, "Expected ';'")
        return PrintfCall(parts)

    # ──────────────────────────────────────────────────────────────────────────
    # If / Else if / Else
    # ──────────────────────────────────────────────────────────────────────────
    def parse_if_stmt(self) -> IfStmt:
        self.consume(TokenType.IF, "Expected 'if'")
        self.consume(TokenType.LPAREN, "Expected '(' after if")
        condition = self.parse_expression()
        self.consume(TokenType.RPAREN, "Expected ')' after condition")
        then_block = self.parse_block()

        elif_clauses = []
        else_block = None

        while self.current().type == TokenType.ELSE:
            self.advance()  # consume 'else'
            if self.current().type == TokenType.IF:
                self.advance()  # consume 'if'
                self.consume(TokenType.LPAREN, "Expected '(' after else if")
                elif_cond = self.parse_expression()
                self.consume(TokenType.RPAREN, "Expected ')'")
                elif_block = self.parse_block()
                elif_clauses.append((elif_cond, elif_block))
            else:
                else_block = self.parse_block()
                break  # else must be last

        return IfStmt(condition, then_block, elif_clauses, else_block)

    # ──────────────────────────────────────────────────────────────────────────
    # For loops
    # ──────────────────────────────────────────────────────────────────────────
    def parse_for_stmt(self) -> ASTNode:
        """
        Two forms:
          for (int32 x = 0, x < 10, x = x + 1) {}    C-style
          for (int32 x) in d {}                        dict-iterator
        """
        self.consume(TokenType.FOR, "Expected 'for'")
        self.consume(TokenType.LPAREN, "Expected '(' after for")

        # Parse the initial type + name
        var_type = self.parse_type()
        var_name = self.consume(TokenType.IDENTIFIER, "Expected variable name in for").value

        # Decide which kind of for loop
        if self.current().type == TokenType.RPAREN:
            # for (type x) in dict {}
            self.consume(TokenType.RPAREN, "Expected ')'")
            self.consume(TokenType.IN, "Expected 'in' for dict iteration")
            dict_expr = self.parse_expression()
            body = self.parse_block()
            return ForInLoop(var_name, var_type, dict_expr, body)
        else:
            # for (type x = init, condition, post_assign) {}
            self.consume(TokenType.EQUALS, "Expected '=' for loop variable init")
            init_val = self.parse_expression()
            init = LetDecl(var_name, var_type, init_val)
            self.consume(TokenType.COMMA, "Expected ',' after for init")
            condition = self.parse_expression()
            self.consume(TokenType.COMMA, "Expected ',' after for condition")
            post = self.parse_for_post(var_name)
            self.consume(TokenType.RPAREN, "Expected ')' after for clauses")
            body = self.parse_block()
            return ForLoop(init, condition, post, body)

    def parse_for_post(self, expected_name: str) -> AssignStmt:
        """Parse the post step of a C-style for loop: `x = x + 1`"""
        name = self.consume(TokenType.IDENTIFIER, "Expected variable name in for post").value
        self.consume(TokenType.EQUALS, "Expected '=' in for post")
        val_expr = self.parse_expression()
        return AssignStmt(name, val_expr)

    # ──────────────────────────────────────────────────────────────────────────
    # Expressions  (comparisons → add/sub → mul/div → primary)
    # ──────────────────────────────────────────────────────────────────────────
    def parse_expression(self) -> ASTNode:
        """Lowest precedence: comparison operators."""
        left = self.parse_additive()
        if self.current().type in _COMPARISON_OPS:
            op = _COMPARISON_OPS[self.advance().type]
            right = self.parse_additive()
            return BinaryOp(left, op, right)
        return left

    def parse_additive(self) -> ASTNode:
        left = self.parse_multiplicative()
        while self.current().type in (TokenType.PLUS, TokenType.MINUS):
            op = self.advance().value
            right = self.parse_multiplicative()
            left = BinaryOp(left, op, right)
        return left

    def parse_multiplicative(self) -> ASTNode:
        left = self.parse_primary()
        while self.current().type in (TokenType.STAR, TokenType.SLASH):
            op = self.advance().value
            right = self.parse_primary()
            left = BinaryOp(left, op, right)
        return left

    def parse_primary(self) -> ASTNode:
        token = self.current()

        if token.type == TokenType.INT_LITERAL:
            self.advance()
            return IntLiteral(int(token.value))

        elif token.type == TokenType.STRING_LITERAL:
            self.advance()
            return StringLiteral(token.value)

        elif token.type == TokenType.LBRACE:
            return self.parse_dict_literal()

        elif token.type == TokenType.IDENTIFIER:
            name = token.value
            self.advance()
            if self.current().type == TokenType.LPAREN:
                # Function call
                self.advance()
                args = []
                if self.current().type != TokenType.RPAREN:
                    args.append(self.parse_expression())
                    while self.current().type == TokenType.COMMA:
                        self.advance()
                        args.append(self.parse_expression())
                self.consume(TokenType.RPAREN, "Expected ')' after args")
                return FunctionCall(name, args)
            elif self.current().type == TokenType.LBRACKET:
                # Dict access: d[key]
                self.advance()
                key_expr = self.parse_expression()
                self.consume(TokenType.RBRACKET, "Expected ']'")
                return DictAccess(Identifier(name), key_expr)
            else:
                return Identifier(name)

        elif token.type == TokenType.LPAREN:
            self.advance()
            expr = self.parse_expression()
            self.consume(TokenType.RPAREN, "Expected ')'")
            return expr

        else:
            raise SyntaxError(
                f"Unexpected token {token.type} ('{token.value}') at line {token.line}, col {token.column}"
            )

    # ──────────────────────────────────────────────────────────────────────────
    # Dict literal
    # ──────────────────────────────────────────────────────────────────────────
    def parse_dict_literal(self) -> DictLiteral:
        self.consume(TokenType.LBRACE, "Expected '{'")
        elements = []
        if self.current().type != TokenType.RBRACE:
            k = self.parse_expression()
            self.consume(TokenType.COLON, "Expected ':'")
            v = self.parse_expression()
            elements.append((k, v))
            while self.current().type == TokenType.COMMA:
                self.advance()
                if self.current().type == TokenType.RBRACE:
                    break
                k = self.parse_expression()
                self.consume(TokenType.COLON, "Expected ':'")
                v = self.parse_expression()
                elements.append((k, v))
        self.consume(TokenType.RBRACE, "Expected '}'")
        return DictLiteral(elements)
