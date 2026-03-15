import re
from enum import Enum, auto
from dataclasses import dataclass
from typing import List, Optional

class TokenType(Enum):
    FUN = auto()
    LET = auto()
    RETURN = auto()
    PRINT = auto()
    PRINTF = auto()
    FOR = auto()
    IN = auto()
    IF = auto()
    ELSE = auto()
    TYPEDEF = auto()
    
    # Types
    INT_TYPE = auto()
    INT16_TYPE = auto()
    INT64_TYPE = auto()
    SIGNED = auto()
    UNSIGNED = auto()
    DICT = auto()
    
    # Modules
    IMPORT = auto()
    EXPORT = auto()
    FROM = auto()
    DEFAULT = auto()
    
    IDENTIFIER = auto()
    INT_LITERAL = auto()
    STRING_LITERAL = auto()
    
    EQUALS = auto()         # =
    EQEQ = auto()           # ==
    NEQ = auto()            # !=
    LT = auto()             # <
    GT = auto()             # >
    LE = auto()             # <=
    GE = auto()             # >=
    PLUS = auto()           # +
    MINUS = auto()          # -
    STAR = auto()           # *
    SLASH = auto()          # /
    BANG = auto()           # !
    ARROW = auto()          # =>
    LPAREN = auto()         # (
    RPAREN = auto()         # )
    LBRACE = auto()         # {
    RBRACE = auto()         # }
    LBRACKET = auto()       # [
    RBRACKET = auto()       # ]
    COLON = auto()          # :
    COMMA = auto()          # ,
    SEMICOLON = auto()      # ;
    EOF = auto()

@dataclass
class Token:
    type: TokenType
    value: str
    line: int
    column: int

class Lexer:
    KEYWORDS = {
        'fun': TokenType.FUN,
        'let': TokenType.LET,
        'return': TokenType.RETURN,
        'int32': TokenType.INT_TYPE,
        'int16': TokenType.INT16_TYPE,
        'int64': TokenType.INT64_TYPE,
        'print': TokenType.PRINT,
        'printf': TokenType.PRINTF,
        'for': TokenType.FOR,
        'in': TokenType.IN,
        'if': TokenType.IF,
        'else': TokenType.ELSE,
        'typedef': TokenType.TYPEDEF,
        'signed': TokenType.SIGNED,
        'unsigned': TokenType.UNSIGNED,
        'dict': TokenType.DICT,
        'import': TokenType.IMPORT,
        'export': TokenType.EXPORT,
        'from': TokenType.FROM,
        'default': TokenType.DEFAULT,
    }

    SYMBOLS = {
        '=>': TokenType.ARROW,
        '==': TokenType.EQEQ,
        '!=': TokenType.NEQ,
        '<=': TokenType.LE,
        '>=': TokenType.GE,
        '=': TokenType.EQUALS,
        '<': TokenType.LT,
        '>': TokenType.GT,
        '+': TokenType.PLUS,
        '-': TokenType.MINUS,
        '*': TokenType.STAR,
        '/': TokenType.SLASH,
        '(': TokenType.LPAREN,
        ')': TokenType.RPAREN,
        '{': TokenType.LBRACE,
        '}': TokenType.RBRACE,
        '[': TokenType.LBRACKET,
        ']': TokenType.RBRACKET,
        ':': TokenType.COLON,
        ',': TokenType.COMMA,
        ';': TokenType.SEMICOLON,
    }

    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.column = 1
        self.tokens: List[Token] = []

    def tokenize(self) -> List[Token]:
        while self.pos < len(self.source):
            char = self.source[self.pos]

            if char.isspace():
                if char == '\n':
                    self.line += 1
                    self.column = 1
                else:
                    self.column += 1
                self.pos += 1
                continue

            # Skip // line comments
            if char == '/' and self.pos + 1 < len(self.source) and self.source[self.pos + 1] == '/':
                while self.pos < len(self.source) and self.source[self.pos] != '\n':
                    self.pos += 1
                continue

            # Check Identifiers and Keywords
            if char.isalpha() or char == '_':
                start_pos = self.pos
                while self.pos < len(self.source) and (self.source[self.pos].isalnum() or self.source[self.pos] == '_'):
                    self.pos += 1
                value = self.source[start_pos:self.pos]
                token_type = self.KEYWORDS.get(value, TokenType.IDENTIFIER)
                self.tokens.append(Token(token_type, value, self.line, self.column))
                self.column += len(value)
                continue

            # Check integer literals
            if char.isdigit():
                start_pos = self.pos
                while self.pos < len(self.source) and self.source[self.pos].isdigit():
                    self.pos += 1
                value = self.source[start_pos:self.pos]
                self.tokens.append(Token(TokenType.INT_LITERAL, value, self.line, self.column))
                self.column += len(value)
                continue
                
            # Check string literals
            if char in ('"', "'"):
                quote_type = char
                self.pos += 1
                start_column = self.column
                self.column += 1
                start_pos = self.pos
                
                while self.pos < len(self.source) and self.source[self.pos] != quote_type:
                    if self.source[self.pos] == '\n':
                        self.line += 1
                        self.column = 1
                    else:
                        self.column += 1
                    self.pos += 1
                
                if self.pos >= len(self.source):
                    raise SyntaxError(f"Unterminated string literal at line {self.line}, column {start_column}")
                
                value = self.source[start_pos:self.pos]
                self.tokens.append(Token(TokenType.STRING_LITERAL, value, self.line, start_column))
                
                self.pos += 1
                self.column += 1
                continue

            # Check symbols
            matched_symbol = False
            for symbol, token_type in sorted(self.SYMBOLS.items(), key=lambda x: len(x[0]), reverse=True):
                if self.source.startswith(symbol, self.pos):
                    self.tokens.append(Token(token_type, symbol, self.line, self.column))
                    self.pos += len(symbol)
                    self.column += len(symbol)
                    matched_symbol = True
                    break
            
            if matched_symbol:
                continue

            raise SyntaxError(f"Unexpected character '{char}' at line {self.line}, column {self.column}")

        self.tokens.append(Token(TokenType.EOF, "", self.line, self.column))
        return self.tokens

if __name__ == '__main__':
    with open("fun.zest", "r") as f:
        source = f.read()
    lexer = Lexer(source)
    for token in lexer.tokenize():
        print(token)
