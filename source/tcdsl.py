#!/usr/bin/env python3
"""TCDSL compiler and educational stack-machine virtual machine."""

from __future__ import annotations

import argparse
import copy
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


KEYWORDS = {
    "int": "KW",
    "float": "KW",
    "bool": "KW",
    "if": "KW",
    "else": "KW",
    "while": "KW",
    "print": "KW",
    "read": "KW",
    "light": "KW",
    "wait": "KW",
    "true": "KW",
    "false": "KW",
}
DIRECTIONS = {"NORTH", "SOUTH", "EAST", "WEST"}
COLOURS = {"RED", "YELLOW", "GREEN"}
TYPES = {"int", "float", "bool"}
STATEMENT_START = {
    "int",
    "float",
    "bool",
    "if",
    "while",
    "{",
    "light",
    "wait",
    "print",
    "read",
}


@dataclass(frozen=True)
class Token:
    kind: str
    value: Any
    line: int
    column: int

    def __str__(self) -> str:
        return f"{self.kind}({self.value}) @{self.line}:{self.column}"


@dataclass(frozen=True)
class CompilerError(Exception):
    phase: str
    message: str
    line: int
    column: int | None = None

    def __str__(self) -> str:
        location = f"line {self.line}"
        if self.column is not None:
            location += f", col {self.column}"
        return f"{self.phase.title()} Error [{location}]: {self.message}"


class Lexer:
    def __init__(self, source: str) -> None:
        self.source = source
        self.index = 0
        self.line = 1
        self.column = 1
        self.errors: list[CompilerError] = []

    def tokenize(self) -> list[Token]:
        tokens: list[Token] = []
        while not self._at_end():
            char = self._peek()
            if char in " \t\r\n":
                self._advance()
                continue
            if self._starts_with("//"):
                self._skip_line_comment()
                continue
            if self._starts_with("/*"):
                if not self._skip_block_comment():
                    break
                continue
            if char.isdigit():
                tokens.append(self._scan_number())
                continue
            if char.isalpha() or char == "_":
                tokens.append(self._scan_identifier())
                continue
            if self._starts_with(("==", "!=", "<=", ">=", "&&", "||")):
                value = self.source[self.index : self.index + 2]
                tokens.append(Token("OP", value, self.line, self.column))
                self._advance()
                self._advance()
                continue
            if char in "+-=<>*!/":
                tokens.append(Token("OP", char, self.line, self.column))
                self._advance()
                continue
            if char in "(){} ,;".replace(" ", ""):
                tokens.append(Token("SEP", char, self.line, self.column))
                self._advance()
                continue
            if char in "&|":
                self.errors.append(
                    CompilerError(
                        "lexical",
                        f"'{char}' must be written as '{char}{char}'",
                        self.line,
                        self.column,
                    )
                )
                self._advance()
                continue
            self.errors.append(
                CompilerError(
                    "lexical",
                    f"unknown character {char!r}",
                    self.line,
                    self.column,
                )
            )
            self._advance()
        tokens.append(Token("EOF", "", self.line, self.column))
        return tokens

    def _at_end(self) -> bool:
        return self.index >= len(self.source)

    def _peek(self, offset: int = 0) -> str:
        position = self.index + offset
        return self.source[position] if position < len(self.source) else "\0"

    def _starts_with(self, choices: str | tuple[str, ...]) -> bool:
        if isinstance(choices, str):
            return self.source.startswith(choices, self.index)
        return any(self.source.startswith(choice, self.index) for choice in choices)

    def _advance(self) -> str:
        char = self._peek()
        self.index += 1
        if char == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return char

    def _skip_line_comment(self) -> None:
        while not self._at_end() and self._peek() != "\n":
            self._advance()

    def _skip_block_comment(self) -> bool:
        start_line, start_column = self.line, self.column
        self._advance()
        self._advance()
        while not self._at_end() and not self._starts_with("*/"):
            self._advance()
        if self._at_end():
            self.errors.append(
                CompilerError(
                    "lexical",
                    "unterminated block comment",
                    start_line,
                    start_column,
                )
            )
            return False
        self._advance()
        self._advance()
        return True

    def _scan_number(self) -> Token:
        start, line, column = self.index, self.line, self.column
        while self._peek().isdigit():
            self._advance()
        kind = "INT_LIT"
        value: int | float
        if self._peek() == ".":
            kind = "FLOAT_LIT"
            self._advance()
            if not self._peek().isdigit():
                self.errors.append(
                    CompilerError(
                        "lexical",
                        "malformed float literal; expected digits after '.'",
                        line,
                        column,
                    )
                )
                value = float(self.source[start : self.index])
            else:
                while self._peek().isdigit():
                    self._advance()
                value = float(self.source[start : self.index])
        else:
            value = int(self.source[start : self.index])
        if self._peek().isalpha() or self._peek() == "_":
            invalid_start = self.index
            while self._peek().isalnum() or self._peek() == "_":
                self._advance()
            self.errors.append(
                CompilerError(
                    "lexical",
                    "invalid identifier beginning with a digit",
                    line,
                    column,
                )
            )
            return Token("INVALID", self.source[start:invalid_start], line, column)
        return Token(kind, value, line, column)

    def _scan_identifier(self) -> Token:
        start, line, column = self.index, self.line, self.column
        while self._peek().isalnum() or self._peek() == "_":
            self._advance()
        text = self.source[start : self.index]
        if text in KEYWORDS:
            return Token("KW", text, line, column)
        if text in DIRECTIONS:
            return Token("DIR", text, line, column)
        if text in COLOURS:
            return Token("COLOR", text, line, column)
        return Token("ID", text, line, column)


@dataclass
class Expr:
    line: int
    column: int
    type: str | None = None
    constant: Any = None
    is_constant: bool = False
    conversion: str | None = None


@dataclass
class Literal(Expr):
    value: Any = None


@dataclass
class Variable(Expr):
    name: str = ""


@dataclass
class Unary(Expr):
    operator: str = ""
    operand: Expr | None = None


@dataclass
class Binary(Expr):
    operator: str = ""
    left: Expr | None = None
    right: Expr | None = None


@dataclass
class Statement:
    line: int
    column: int


@dataclass
class Program(Statement):
    statements: list[Statement] = field(default_factory=list)


@dataclass
class Declaration(Statement):
    name: str = ""
    var_type: str = ""
    initializer: Expr | None = None


@dataclass
class Assignment(Statement):
    name: str = ""
    expression: Expr | None = None


@dataclass
class IfStatement(Statement):
    condition: Expr | None = None
    then_branch: Statement | None = None
    else_branch: Statement | None = None


@dataclass
class WhileStatement(Statement):
    condition: Expr | None = None
    body: Statement | None = None


@dataclass
class Block(Statement):
    statements: list[Statement] = field(default_factory=list)


@dataclass
class LightStatement(Statement):
    direction: str = ""
    colour: str = ""


@dataclass
class WaitStatement(Statement):
    expression: Expr | None = None


@dataclass
class PrintStatement(Statement):
    expression: Expr | None = None


@dataclass
class ReadStatement(Statement):
    name: str = ""


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.index = 0
        self.errors: list[CompilerError] = []

    def parse(self) -> Program:
        statements: list[Statement] = []
        while not self._check("EOF"):
            try:
                statements.append(self._statement())
            except CompilerError as error:
                self.errors.append(error)
                self._synchronize()
        return Program(1, 1, statements)

    def _statement(self) -> Statement:
        if self._check_kw("int", "float", "bool"):
            return self._declaration()
        if self._check("ID"):
            return self._assignment()
        if self._check_kw("if"):
            return self._if_statement()
        if self._check_kw("while"):
            return self._while_statement()
        if self._check_sep("{"):
            return self._block()
        if self._check_kw("light"):
            return self._light_statement()
        if self._check_kw("wait"):
            return self._wait_statement()
        if self._check_kw("print"):
            return self._print_statement()
        if self._check_kw("read"):
            return self._read_statement()
        token = self._current()
        raise CompilerError(
            "syntax",
            f"unexpected token {token.value!r} at start of statement",
            token.line,
            token.column,
        )

    def _declaration(self) -> Declaration:
        type_token = self._advance()
        name = self._expect("ID", "expected variable name after type")
        initializer = None
        if self._match_op("="):
            initializer = self._expression()
        self._expect_sep(";", "expected ';' after declaration")
        return Declaration(type_token.line, type_token.column, name.value, type_token.value, initializer)

    def _assignment(self) -> Assignment:
        name = self._advance()
        self._expect_op("=", "expected '=' after variable name")
        expression = self._expression()
        self._expect_sep(";", "expected ';' after assignment")
        return Assignment(name.line, name.column, name.value, expression)

    def _if_statement(self) -> IfStatement:
        keyword = self._advance()
        self._expect_sep("(", "expected '(' after 'if'")
        condition = self._expression()
        self._expect_sep(")", "expected ')' after if condition")
        then_branch = self._statement()
        else_branch = None
        if self._match_kw("else"):
            else_branch = self._statement()
        return IfStatement(keyword.line, keyword.column, condition, then_branch, else_branch)

    def _while_statement(self) -> WhileStatement:
        keyword = self._advance()
        self._expect_sep("(", "expected '(' after 'while'")
        condition = self._expression()
        self._expect_sep(")", "expected ')' after while condition")
        body = self._statement()
        return WhileStatement(keyword.line, keyword.column, condition, body)

    def _block(self) -> Block:
        opening = self._advance()
        statements: list[Statement] = []
        while not self._check_sep("}") and not self._check("EOF"):
            try:
                statements.append(self._statement())
            except CompilerError as error:
                self.errors.append(error)
                self._synchronize()
        self._expect_sep("}", "expected '}' after block")
        return Block(opening.line, opening.column, statements)

    def _light_statement(self) -> LightStatement:
        keyword = self._advance()
        self._expect_sep("(", "expected '(' after 'light'")
        direction = self._expect("DIR", "expected direction in light()")
        self._expect_sep(",", "expected ',' after direction")
        colour = self._expect("COLOR", "expected signal colour in light()")
        self._expect_sep(")", "expected ')' after colour")
        self._expect_sep(";", "expected ';' after light()")
        return LightStatement(keyword.line, keyword.column, direction.value, colour.value)

    def _wait_statement(self) -> WaitStatement:
        keyword = self._advance()
        self._expect_sep("(", "expected '(' after 'wait'")
        expression = self._expression()
        self._expect_sep(")", "expected ')' after wait expression")
        self._expect_sep(";", "expected ';' after wait()")
        return WaitStatement(keyword.line, keyword.column, expression)

    def _print_statement(self) -> PrintStatement:
        keyword = self._advance()
        self._expect_sep("(", "expected '(' after 'print'")
        expression = self._expression()
        self._expect_sep(")", "expected ')' after print expression")
        self._expect_sep(";", "expected ';' after print()")
        return PrintStatement(keyword.line, keyword.column, expression)

    def _read_statement(self) -> ReadStatement:
        keyword = self._advance()
        self._expect_sep("(", "expected '(' after 'read'")
        name = self._expect("ID", "expected variable name in read()")
        self._expect_sep(")", "expected ')' after variable name")
        self._expect_sep(";", "expected ';' after read()")
        return ReadStatement(keyword.line, keyword.column, name.value)

    def _expression(self) -> Expr:
        return self._logical_or()

    def _logical_or(self) -> Expr:
        expression = self._logical_and()
        while self._match_op("||"):
            operator = self._previous()
            expression = Binary(
                operator.line,
                operator.column,
                operator=operator.value,
                left=expression,
                right=self._logical_and(),
            )
        return expression

    def _logical_and(self) -> Expr:
        expression = self._equality()
        while self._match_op("&&"):
            operator = self._previous()
            expression = Binary(
                operator.line,
                operator.column,
                operator=operator.value,
                left=expression,
                right=self._equality(),
            )
        return expression

    def _equality(self) -> Expr:
        expression = self._relation()
        while self._match_op("==", "!="):
            operator = self._previous()
            expression = Binary(
                operator.line,
                operator.column,
                operator=operator.value,
                left=expression,
                right=self._relation(),
            )
        return expression

    def _relation(self) -> Expr:
        expression = self._additive()
        while self._match_op("<", ">", "<=", ">="):
            operator = self._previous()
            expression = Binary(
                operator.line,
                operator.column,
                operator=operator.value,
                left=expression,
                right=self._additive(),
            )
        return expression

    def _additive(self) -> Expr:
        expression = self._term()
        while self._match_op("+", "-"):
            operator = self._previous()
            expression = Binary(
                operator.line,
                operator.column,
                operator=operator.value,
                left=expression,
                right=self._term(),
            )
        return expression

    def _term(self) -> Expr:
        expression = self._unary()
        while self._match_op("*", "/"):
            operator = self._previous()
            expression = Binary(
                operator.line,
                operator.column,
                operator=operator.value,
                left=expression,
                right=self._unary(),
            )
        return expression

    def _unary(self) -> Expr:
        if self._match_op("-", "!"):
            operator = self._previous()
            return Unary(
                operator.line,
                operator.column,
                operator=operator.value,
                operand=self._unary(),
            )
        return self._primary()

    def _primary(self) -> Expr:
        token = self._current()
        if self._match("INT_LIT", "FLOAT_LIT"):
            value = self._previous()
            kind = "int" if value.kind == "INT_LIT" else "float"
            return Literal(
                value.line,
                value.column,
                type=kind,
                value=value.value,
                is_constant=True,
                constant=value.value,
            )
        if self._match_kw("true", "false"):
            value = self._previous()
            return Literal(
                value.line,
                value.column,
                type="bool",
                value=value.value == "true",
                is_constant=True,
                constant=value.value == "true",
            )
        if self._match("ID"):
            value = self._previous()
            return Variable(value.line, value.column, name=value.value)
        if self._match_sep("("):
            expression = self._expression()
            self._expect_sep(")", "expected ')' after expression")
            return expression
        raise CompilerError(
            "syntax",
            f"expected expression, got {token.value!r}",
            token.line,
            token.column,
        )

    def _current(self) -> Token:
        return self.tokens[self.index]

    def _previous(self) -> Token:
        return self.tokens[self.index - 1]

    def _advance(self) -> Token:
        if not self._check("EOF"):
            self.index += 1
        return self._previous()

    def _check(self, *kinds: str) -> bool:
        return self._current().kind in kinds

    def _check_kw(self, *values: str) -> bool:
        return self._check("KW") and self._current().value in values

    def _check_sep(self, *values: str) -> bool:
        return self._check("SEP") and self._current().value in values

    def _match(self, *kinds: str) -> bool:
        if self._check(*kinds):
            self._advance()
            return True
        return False

    def _match_kw(self, *values: str) -> bool:
        if self._check_kw(*values):
            self._advance()
            return True
        return False

    def _match_op(self, *values: str) -> bool:
        if self._check("OP") and self._current().value in values:
            self._advance()
            return True
        return False

    def _match_sep(self, *values: str) -> bool:
        if self._check_sep(*values):
            self._advance()
            return True
        return False

    def _expect(self, kind: str, message: str) -> Token:
        if not self._check(kind):
            token = self._current()
            raise CompilerError("syntax", message, token.line, token.column)
        return self._advance()

    def _expect_op(self, value: str, message: str) -> Token:
        if not self._match_op(value):
            token = self._current()
            raise CompilerError("syntax", message, token.line, token.column)
        return self._previous()

    def _expect_sep(self, value: str, message: str) -> Token:
        if not self._match_sep(value):
            token = self._current()
            raise CompilerError("syntax", message, token.line, token.column)
        return self._previous()

    def _synchronize(self) -> None:
        while not self._check("EOF"):
            if self._previous().kind == "SEP" and self._previous().value == ";":
                return
            if self._check_sep("}") or self._check_kw(*STATEMENT_START):
                return
            if self._check("ID") and self._current().value not in TYPES:
                return
            self._advance()


@dataclass
class Symbol:
    name: str
    var_type: str
    scope_id: int
    level: int
    address: int
    line: int
    mangled_name: str
    initialized: bool = False


class SymbolTable:
    def __init__(self) -> None:
        self.scopes: list[dict[str, Symbol]] = [{}]
        self.scope_id = 0
        self.next_address = 0
        self.symbols: list[Symbol] = []

    def enter_scope(self) -> None:
        self.scope_id += 1
        self.scopes.append({})

    def leave_scope(self) -> None:
        if len(self.scopes) > 1:
            self.scopes.pop()

    def declare(self, name: str, var_type: str, line: int) -> Symbol:
        scope = self.scopes[-1]
        if name in scope:
            raise CompilerError(
                "semantic",
                f"variable '{name}' is already declared in this scope",
                line,
            )
        level = len(self.scopes) - 1
        symbol = Symbol(
            name=name,
            var_type=var_type,
            scope_id=self.scope_id,
            level=level,
            address=self.next_address,
            line=line,
            mangled_name=f"{name}@{self.scope_id}",
            initialized=False,
        )
        self.next_address += 1
        scope[name] = symbol
        self.symbols.append(symbol)
        return symbol

    def lookup(self, name: str) -> Symbol | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def mark_initialized(self, name: str) -> Symbol | None:
        symbol = self.lookup(name)
        if symbol:
            symbol.initialized = True
        return symbol


class SemanticAnalyzer:
    def __init__(self) -> None:
        self.symbols = SymbolTable()
        self.errors: list[CompilerError] = []
        self.warnings: list[CompilerError] = []
        self._warned: set[str] = set()

    def analyze(self, program: Program) -> Program:
        for statement in program.statements:
            self._statement(statement)
        return program

    def _statement(self, statement: Statement) -> None:
        if isinstance(statement, Declaration):
            symbol = self.symbols.declare(statement.name, statement.var_type, statement.line)
            if statement.initializer:
                expression_type = self._expression(statement.initializer)
                self._check_assignment(statement.var_type, expression_type, statement.name, statement.line)
                symbol.initialized = True
        elif isinstance(statement, Assignment):
            symbol = self.symbols.lookup(statement.name)
            if symbol is None:
                self._error(statement.line, statement.column, f"undeclared variable '{statement.name}'")
            else:
                expression_type = self._expression(statement.expression)
                self._check_assignment(symbol.var_type, expression_type, statement.name, statement.line)
                symbol.initialized = True
        elif isinstance(statement, IfStatement):
            condition_type = self._expression(statement.condition)
            if condition_type != "bool":
                self._error(statement.line, statement.column, "condition of 'if' must be bool")
            self._statement(statement.then_branch)
            if statement.else_branch:
                self._statement(statement.else_branch)
        elif isinstance(statement, WhileStatement):
            condition_type = self._expression(statement.condition)
            if condition_type != "bool":
                self._error(statement.line, statement.column, "condition of 'while' must be bool")
            self._statement(statement.body)
        elif isinstance(statement, Block):
            self.symbols.enter_scope()
            for child in statement.statements:
                self._statement(child)
            self.symbols.leave_scope()
        elif isinstance(statement, WaitStatement):
            expression_type = self._expression(statement.expression)
            if expression_type not in {"int", "float"}:
                self._error(statement.line, statement.column, "wait duration must be numeric")
            if statement.expression and statement.expression.is_constant:
                if statement.expression.constant <= 0:
                    self._error(statement.line, statement.column, "constant wait duration must be positive")
        elif isinstance(statement, PrintStatement):
            self._expression(statement.expression)
        elif isinstance(statement, ReadStatement):
            symbol = self.symbols.lookup(statement.name)
            if symbol is None:
                self._error(statement.line, statement.column, f"undeclared variable '{statement.name}'")
            else:
                symbol.initialized = True

    def _expression(self, expression: Expr | None) -> str:
        if expression is None:
            return "unknown"
        if isinstance(expression, Literal):
            return expression.type or "unknown"
        if isinstance(expression, Variable):
            symbol = self.symbols.lookup(expression.name)
            if symbol is None:
                self._error(expression.line, expression.column, f"undeclared variable '{expression.name}'")
                expression.type = "unknown"
                return "unknown"
            if not symbol.initialized and expression.name not in self._warned:
                self.warnings.append(
                    CompilerError(
                        "semantic",
                        f"variable '{expression.name}' may be read before initialization",
                        expression.line,
                        expression.column,
                    )
                )
                self._warned.add(expression.name)
            expression.type = symbol.var_type
            return symbol.var_type
        if isinstance(expression, Unary):
            operand_type = self._expression(expression.operand)
            if expression.operator == "!":
                if operand_type != "bool":
                    self._error(expression.line, expression.column, "'!' requires a bool operand")
                expression.type = "bool"
                if expression.operand and expression.operand.is_constant:
                    expression.constant = not expression.operand.constant
                    expression.is_constant = True
                return "bool"
            if operand_type not in {"int", "float"}:
                self._error(expression.line, expression.column, "unary '-' requires a numeric operand")
                expression.type = "unknown"
                return "unknown"
            expression.type = operand_type
            if expression.operand and expression.operand.is_constant:
                expression.constant = -expression.operand.constant
                expression.is_constant = True
            return operand_type
        if isinstance(expression, Binary):
            left_type = self._expression(expression.left)
            right_type = self._expression(expression.right)
            operator = expression.operator
            if operator in {"+", "-", "*", "/"}:
                if left_type not in {"int", "float"} or right_type not in {"int", "float"}:
                    self._error(expression.line, expression.column, f"operator '{operator}' requires numeric operands")
                    expression.type = "unknown"
                    return "unknown"
                expression.type = "float" if "float" in {left_type, right_type} else "int"
                if operator == "/" and expression.right and expression.right.is_constant:
                    if expression.right.constant == 0:
                        self._error(expression.line, expression.column, "division by zero (constant divisor)")
            elif operator in {"<", ">", "<=", ">="}:
                if left_type not in {"int", "float"} or right_type not in {"int", "float"}:
                    self._error(expression.line, expression.column, f"operator '{operator}' requires numeric operands")
                expression.type = "bool"
            elif operator in {"==", "!="}:
                compatible = (
                    left_type in {"int", "float"} and right_type in {"int", "float"}
                ) or (left_type == right_type == "bool")
                if not compatible:
                    self._error(expression.line, expression.column, f"operator '{operator}' requires compatible operands")
                expression.type = "bool"
            elif operator in {"&&", "||"}:
                if left_type != "bool" or right_type != "bool":
                    self._error(expression.line, expression.column, f"operator '{operator}' requires bool operands")
                expression.type = "bool"
            self._evaluate_constant(expression)
            return expression.type or "unknown"
        return "unknown"

    def _evaluate_constant(self, expression: Binary) -> None:
        if not expression.left or not expression.right:
            return
        if not expression.left.is_constant or not expression.right.is_constant:
            return
        left, right = expression.left.constant, expression.right.constant
        operator = expression.operator
        operations = {
            "+": lambda: left + right,
            "-": lambda: left - right,
            "*": lambda: left * right,
            "/": lambda: left / right,
            "<": lambda: left < right,
            ">": lambda: left > right,
            "<=": lambda: left <= right,
            ">=": lambda: left >= right,
            "==": lambda: left == right,
            "!=": lambda: left != right,
            "&&": lambda: left and right,
            "||": lambda: left or right,
        }
        try:
            expression.constant = operations[operator]()
            expression.is_constant = True
        except ZeroDivisionError:
            expression.is_constant = False

    def _check_assignment(self, target_type: str, expression_type: str, name: str, line: int) -> None:
        if target_type == expression_type:
            return
        if target_type == "float" and expression_type == "int":
            return
        self._error(line, None, f"cannot assign {expression_type} to {target_type} variable '{name}'")

    def _error(self, line: int, column: int | None, message: str) -> None:
        self.errors.append(CompilerError("semantic", message, line, column))


@dataclass
class Instruction:
    op: str
    arg1: Any = None
    arg2: Any = None
    result: Any = None
    line: int = 0

    def format(self) -> str:
        if self.op == "label":
            return f"{self.arg1}:"
        if self.op == "goto":
            return f"goto {self.arg1}"
        if self.op == "ifFalse":
            return f"ifFalse {self.arg1} goto {self.arg2}"
        if self.op == "light":
            return f"light({self.arg1}, {self.arg2})"
        if self.op == "wait":
            return f"wait {self.arg1}"
        if self.op == "read":
            return f"read {self.arg1} [{self.arg2}]"
        if self.op == "print":
            return f"print {self.arg1}"
        if self.op == "halt":
            return "halt"
        if self.op == "copy":
            return f"{self.result} = {self.arg1}"
        if self.op == "unary":
            return f"{self.result} = {self.arg1}{self.arg2}"
        if self.op == "convert":
            return f"{self.result} = itof {self.arg1}"
        if self.op in {"+", "-", "*", "/", "<", ">", "<=", ">=", "==", "!=", "&&", "||"}:
            return f"{self.result} = {self.arg1} {self.op} {self.arg2}"
        return str(self)


class TACGenerator:
    def __init__(self, symbols: SymbolTable) -> None:
        self.symbols = symbols
        self.instructions: list[Instruction] = []
        self.temp_count = 0
        self.label_count = 0

    def generate(self, program: Program) -> list[Instruction]:
        for statement in program.statements:
            self._statement(statement)
        self.instructions.append(Instruction("halt", line=0))
        return self.instructions

    def _statement(self, statement: Statement) -> None:
        if isinstance(statement, Declaration):
            if statement.initializer:
                value = self._expression(statement.initializer)
                self._store(statement.name, value, statement.initializer)
        elif isinstance(statement, Assignment):
            value = self._expression(statement.expression)
            symbol = self._find_symbol(statement.name)
            self._store(statement.name, value, statement.expression, symbol.var_type if symbol else None)
        elif isinstance(statement, IfStatement):
            condition = self._expression(statement.condition)
            else_label = self._new_label()
            end_label = self._new_label()
            self.instructions.append(Instruction("ifFalse", condition, else_label, line=statement.line))
            self._statement(statement.then_branch)
            if statement.else_branch:
                self.instructions.append(Instruction("goto", end_label, line=statement.line))
            self.instructions.append(Instruction("label", else_label, line=statement.line))
            if statement.else_branch:
                self._statement(statement.else_branch)
                self.instructions.append(Instruction("label", end_label, line=statement.line))
        elif isinstance(statement, WhileStatement):
            start_label = self._new_label()
            end_label = self._new_label()
            self.instructions.append(Instruction("label", start_label, line=statement.line))
            condition = self._expression(statement.condition)
            self.instructions.append(Instruction("ifFalse", condition, end_label, line=statement.line))
            self._statement(statement.body)
            self.instructions.append(Instruction("goto", start_label, line=statement.line))
            self.instructions.append(Instruction("label", end_label, line=statement.line))
        elif isinstance(statement, Block):
            for child in statement.statements:
                self._statement(child)
        elif isinstance(statement, LightStatement):
            self.instructions.append(
                Instruction("light", statement.direction, statement.colour, line=statement.line)
            )
        elif isinstance(statement, WaitStatement):
            value = self._expression(statement.expression)
            self.instructions.append(Instruction("wait", value, line=statement.line))
        elif isinstance(statement, PrintStatement):
            value = self._expression(statement.expression)
            self.instructions.append(Instruction("print", value, line=statement.line))
        elif isinstance(statement, ReadStatement):
            symbol = self._find_symbol(statement.name)
            self.instructions.append(
                Instruction("read", statement.name, symbol.var_type if symbol else "int", line=statement.line)
            )

    def _expression(self, expression: Expr | None) -> Any:
        if isinstance(expression, Literal):
            return expression.value
        if isinstance(expression, Variable):
            return expression.name
        if isinstance(expression, Unary):
            operand = self._expression(expression.operand)
            temporary = self._new_temp()
            self.instructions.append(
                Instruction("unary", expression.operator, operand, temporary, line=expression.line)
            )
            return temporary
        if isinstance(expression, Binary):
            left = self._expression(expression.left)
            right = self._expression(expression.right)
            temporary = self._new_temp()
            self.instructions.append(
                Instruction(expression.operator, left, right, temporary, line=expression.line)
            )
            return temporary
        return None

    def _store(
        self,
        name: str,
        value: Any,
        expression: Expr | None,
        target_type: str | None = None,
    ) -> None:
        if target_type is None:
            symbol = self._find_symbol(name)
            target_type = symbol.var_type if symbol else None
        if expression and expression.type == "int" and target_type == "float":
            temporary = self._new_temp()
            self.instructions.append(Instruction("convert", value, result=temporary, line=expression.line))
            value = temporary
        self.instructions.append(Instruction("copy", value, result=name, line=expression.line if expression else 0))

    def _new_temp(self) -> str:
        self.temp_count += 1
        return f"t{self.temp_count}"

    def _new_label(self) -> str:
        self.label_count += 1
        return f"L{self.label_count}"

    def _find_symbol(self, name: str) -> Symbol | None:
        return self.symbols.lookup(name)


class Optimizer:
    def __init__(self) -> None:
        self.log: list[str] = []

    def optimize(self, instructions: list[Instruction]) -> list[Instruction]:
        result = list(instructions)
        result = self._constant_fold_and_propagate(result)
        result = self._simplify_algebra(result)
        result = self._simplify_branches(result)
        result = self._coalesce_temps(result)
        result = self._remove_unused_temps(result)
        return result

    def _constant_fold_and_propagate(
        self, instructions: list[Instruction]
    ) -> list[Instruction]:
        constants: dict[str, Any] = {}
        result: list[Instruction] = []
        operations = {
            "+": lambda a, b: a + b,
            "-": lambda a, b: a - b,
            "*": lambda a, b: a * b,
            "/": lambda a, b: a / b,
            "<": lambda a, b: a < b,
            ">": lambda a, b: a > b,
            "<=": lambda a, b: a <= b,
            ">=": lambda a, b: a >= b,
            "==": lambda a, b: a == b,
            "!=": lambda a, b: a != b,
            "&&": lambda a, b: bool(a and b),
            "||": lambda a, b: bool(a or b),
        }
        for instruction in instructions:
            if instruction.op in {"label", "goto", "ifFalse"}:
                constants.clear()
            if instruction.op == "copy":
                value = constants.get(instruction.arg1, instruction.arg1)
                instruction.arg1 = value
                if isinstance(value, (int, float, bool)):
                    constants[instruction.result] = value
                else:
                    constants.pop(instruction.result, None)
                result.append(instruction)
            elif instruction.op in {
                "+",
                "-",
                "*",
                "/",
                "<",
                ">",
                "<=",
                ">=",
                "==",
                "!=",
                "&&",
                "||",
            }:
                instruction.arg1 = constants.get(instruction.arg1, instruction.arg1)
                instruction.arg2 = constants.get(instruction.arg2, instruction.arg2)
                if isinstance(instruction.arg1, (int, float, bool)) and isinstance(
                    instruction.arg2, (int, float, bool)
                ):
                    try:
                        value = operations[instruction.op](instruction.arg1, instruction.arg2)
                    except ZeroDivisionError:
                        result.append(instruction)
                        continue
                    old = instruction.format()
                    instruction.op = "copy"
                    instruction.arg1 = value
                    instruction.arg2 = None
                    constants[instruction.result] = value
                    self.log.append(f"Constant folded: {old} -> {instruction.format()}")
                else:
                    constants.pop(instruction.result, None)
                result.append(instruction)
            elif instruction.op == "unary":
                instruction.arg2 = constants.get(instruction.arg2, instruction.arg2)
                if isinstance(instruction.arg2, (int, float, bool)):
                    value = -instruction.arg2 if instruction.arg1 == "-" else not instruction.arg2
                    old = instruction.format()
                    instruction.op = "copy"
                    instruction.arg1 = value
                    instruction.arg2 = None
                    constants[instruction.result] = value
                    self.log.append(f"Constant folded: {old} -> {instruction.format()}")
                else:
                    constants.pop(instruction.result, None)
                result.append(instruction)
            elif instruction.op == "convert":
                instruction.arg1 = constants.get(instruction.arg1, instruction.arg1)
                if isinstance(instruction.arg1, (int, float)) and not isinstance(instruction.arg1, bool):
                    instruction.op = "copy"
                    instruction.arg1 = float(instruction.arg1)
                    constants[instruction.result] = float(instruction.arg1)
                else:
                    constants.pop(instruction.result, None)
                result.append(instruction)
            elif instruction.op == "ifFalse":
                instruction.arg1 = constants.get(instruction.arg1, instruction.arg1)
                result.append(instruction)
            elif instruction.op == "read":
                constants.pop(instruction.arg1, None)
                result.append(instruction)
            elif instruction.op in {"wait", "print"}:
                instruction.arg1 = constants.get(instruction.arg1, instruction.arg1)
                result.append(instruction)
            else:
                result.append(instruction)
        return result

    def _simplify_algebra(self, instructions: list[Instruction]) -> list[Instruction]:
        result: list[Instruction] = []
        for instruction in instructions:
            if instruction.op in {
                "+",
                "-",
                "*",
                "/",
                "<",
                ">",
                "<=",
                ">=",
                "==",
                "!=",
                "&&",
                "||",
            }:
                left, right = instruction.arg1, instruction.arg2
                original_op = instruction.op
                if original_op in {"+", "-"} and right == 0:
                    self.log.append(f"Algebraic simplification: {left} {original_op} 0 -> {left}")
                    instruction.op = "copy"
                    instruction.arg1 = left
                    instruction.arg2 = None
                elif original_op == "*" and right == 1:
                    self.log.append(f"Algebraic simplification: {left} * 1 -> {left}")
                    instruction.op = "copy"
                    instruction.arg1 = left
                    instruction.arg2 = None
                elif original_op == "*" and right == 2:
                    self.log.append(f"Strength reduction: {left} * 2 -> {left} + {left}")
                    instruction.arg1 = left
                    instruction.arg2 = left
                    instruction.op = "+"
            result.append(instruction)
        return result

    def _simplify_branches(self, instructions: list[Instruction]) -> list[Instruction]:
        result: list[Instruction] = []
        for instruction in instructions:
            if instruction.op == "ifFalse" and isinstance(instruction.arg1, bool):
                if instruction.arg1:
                    self.log.append(f"Branch simplified: ifFalse true goto {instruction.arg2} -> removed")
                    continue
                self.log.append(f"Branch simplified: ifFalse false goto {instruction.arg2} -> goto")
                result.append(Instruction("goto", instruction.arg2, line=instruction.line))
            else:
                result.append(instruction)
        return result

    def _coalesce_temps(self, instructions: list[Instruction]) -> list[Instruction]:
        result: list[Instruction] = []
        index = 0
        while index < len(instructions):
            instruction = instructions[index]
            if (
                instruction.op
                in {
                    "+",
                    "-",
                    "*",
                    "/",
                    "<",
                    ">",
                    "<=",
                    ">=",
                    "==",
                    "!=",
                    "&&",
                    "||",
                    "unary",
                    "copy",
                    "convert",
                }
                and re.fullmatch(r"t\d+", instruction.result or "")
                and index + 1 < len(instructions)
            ):
                following = instructions[index + 1]
                if (
                    following.op == "copy"
                    and following.arg1 == instruction.result
                    and not re.fullmatch(r"t\d+", following.result or "")
                    and self._count_references(instructions, instruction.result) == 1
                ):
                    instruction.result = following.result
                    result.append(instruction)
                    self.log.append(
                        f"Temporary coalesced: {instruction.result} into {following.result}"
                    )
                    index += 2
                    continue
            if (
                instruction.op == "copy"
                and isinstance(instruction.arg1, str)
                and re.fullmatch(r"t\d+", instruction.arg1)
                and index > 0
                and instructions[index - 1].result == instruction.arg1
            ):
                # The producer was already coalesced into this copy.
                index += 1
                continue
            result.append(instruction)
            index += 1
        return result

    def _remove_unused_temps(self, instructions: list[Instruction]) -> list[Instruction]:
        result = list(instructions)
        changed = True
        while changed:
            changed = False
            references = {
                operand
                for instruction in result
                for operand in (instruction.arg1, instruction.arg2)
                if isinstance(operand, str)
            }
            for instruction in list(result):
                if (
                    instruction.op
                    in {
                        "+",
                        "-",
                        "*",
                        "/",
                        "<",
                        ">",
                        "<=",
                        ">=",
                        "==",
                        "!=",
                        "&&",
                        "||",
                        "unary",
                        "copy",
                        "convert",
                    }
                    and re.fullmatch(r"t\d+", instruction.result or "")
                    and instruction.result not in references
                ):
                    result.remove(instruction)
                    changed = True
                    self.log.append(f"Dead temporary removed: {instruction.result}")
                    break
        return result

    @staticmethod
    def _count_references(instructions: list[Instruction], name: str) -> int:
        return sum(
            1
            for instruction in instructions
            for operand in (instruction.arg1, instruction.arg2)
            if operand == name
        )


@dataclass
class TargetInstruction:
    op: str
    arg1: Any = None
    arg2: Any = None

    def format(self) -> str:
        if self.arg2 is not None:
            return f"{self.op} {self.arg1}, {self.arg2}"
        if self.arg1 is not None:
            return f"{self.op} {self.arg1}"
        return self.op


class TargetGenerator:
    def __init__(self, symbols: list[Symbol]) -> None:
        self.symbols = symbols

    def generate(self, instructions: list[Instruction]) -> tuple[list[TargetInstruction], dict[str, int]]:
        names = [symbol.name for symbol in self.symbols]
        for instruction in instructions:
            if instruction.result and isinstance(instruction.result, str):
                names.append(instruction.result)
        memory: dict[str, int] = {}
        for name in names:
            if name not in memory:
                memory[name] = len(memory)
        target: list[TargetInstruction] = []
        for instruction in instructions:
            if instruction.op == "label":
                target.append(TargetInstruction("LABEL", instruction.arg1))
            elif instruction.op == "goto":
                target.append(TargetInstruction("JMP", instruction.arg1))
            elif instruction.op == "ifFalse":
                target.append(self._push(instruction.arg1, memory))
                target.append(TargetInstruction("JZ", instruction.arg2))
            elif instruction.op == "copy":
                target.append(self._push(instruction.arg1, memory))
                target.append(TargetInstruction("STORE", memory[instruction.result]))
            elif instruction.op == "convert":
                target.append(self._push(instruction.arg1, memory))
                target.append(TargetInstruction("ITOF"))
                target.append(TargetInstruction("STORE", memory[instruction.result]))
            elif instruction.op == "unary":
                target.append(self._push(instruction.arg2, memory))
                target.append(TargetInstruction("NEG" if instruction.arg1 == "-" else "NOT"))
                target.append(TargetInstruction("STORE", memory[instruction.result]))
            elif instruction.op in {
                "+",
                "-",
                "*",
                "/",
                "<",
                ">",
                "<=",
                ">=",
                "==",
                "!=",
                "&&",
                "||",
            }:
                target.append(self._push(instruction.arg1, memory))
                target.append(self._push(instruction.arg2, memory))
                target.append(TargetInstruction(self._binary_opcode(instruction.op)))
                target.append(TargetInstruction("STORE", memory[instruction.result]))
            elif instruction.op == "light":
                target.append(TargetInstruction("LIGHT", instruction.arg1, instruction.arg2))
            elif instruction.op == "wait":
                target.append(self._push(instruction.arg1, memory))
                target.append(TargetInstruction("WAIT"))
            elif instruction.op == "read":
                target.append(TargetInstruction({"int": "READI", "float": "READF", "bool": "READB"}[instruction.arg2]))
                target.append(TargetInstruction("STORE", memory[instruction.arg1]))
            elif instruction.op == "print":
                target.append(self._push(instruction.arg1, memory))
                target.append(TargetInstruction("PRINT"))
            elif instruction.op == "halt":
                target.append(TargetInstruction("HALT"))
        return target, memory

    @staticmethod
    def _push(value: Any, memory: dict[str, int]) -> TargetInstruction:
        if isinstance(value, str) and value in memory:
            return TargetInstruction("LOAD", memory[value])
        return TargetInstruction("PUSH", value)

    @staticmethod
    def _binary_opcode(operator: str) -> str:
        return {
            "+": "ADD",
            "-": "SUB",
            "*": "MUL",
            "/": "DIV",
            "<": "LT",
            ">": "GT",
            "<=": "LE",
            ">=": "GE",
            "==": "EQ",
            "!=": "NE",
            "&&": "AND",
            "||": "OR",
        }[operator]


class RuntimeErrorTCDSL(Exception):
    pass


class VirtualMachine:
    def __init__(self, instructions: list[TargetInstruction], inputs: Iterable[Any], max_steps: int = 100000) -> None:
        self.instructions = instructions
        self.inputs = list(inputs)
        self.input_index = 0
        self.max_steps = max_steps
        self.memory: dict[int, Any] = {}
        self.stack: list[Any] = []
        self.output: list[str] = []
        self.events: list[dict[str, Any]] = []
        self.labels = {
            instruction.arg1: index
            for index, instruction in enumerate(instructions)
            if instruction.op == "LABEL"
        }

    def run(self) -> tuple[list[str], list[dict[str, Any]]]:
        pc = 0
        steps = 0
        while pc < len(self.instructions):
            steps += 1
            if steps > self.max_steps:
                raise RuntimeErrorTCDSL("maximum instruction-step count exceeded")
            instruction = self.instructions[pc]
            op = instruction.op
            if op == "PUSH":
                self.stack.append(instruction.arg1)
            elif op == "LOAD":
                if instruction.arg1 not in self.memory:
                    raise RuntimeErrorTCDSL(f"uninitialized memory address {instruction.arg1}")
                self.stack.append(self.memory[instruction.arg1])
            elif op == "STORE":
                self.memory[instruction.arg1] = self._pop()
            elif op in {"ADD", "SUB", "MUL", "DIV", "LT", "GT", "LE", "GE", "EQ", "NE", "AND", "OR"}:
                right, left = self._pop(), self._pop()
                self.stack.append(self._binary(op, left, right))
            elif op in {"NEG", "NOT", "ITOF"}:
                value = self._pop()
                if op == "NEG":
                    self.stack.append(-value)
                elif op == "NOT":
                    self.stack.append(not value)
                else:
                    self.stack.append(float(value))
            elif op == "JMP":
                pc = self._label(instruction.arg1)
                continue
            elif op == "JZ":
                if not self._pop():
                    pc = self._label(instruction.arg1)
                    continue
            elif op == "LIGHT":
                event = {"kind": "light", "direction": instruction.arg1, "colour": instruction.arg2}
                self.events.append(event)
                self.output.append(f"[LIGHT] {instruction.arg1} -> {instruction.arg2}")
            elif op == "WAIT":
                duration = self._pop()
                self.events.append({"kind": "wait", "duration": duration})
                self.output.append(f"[WAIT] {duration}")
            elif op in {"READI", "READF", "READB"}:
                self.stack.append(self._read(op))
            elif op == "PRINT":
                self.output.append(str(self._pop()))
            elif op == "HALT":
                break
            elif op == "LABEL":
                pass
            else:
                raise RuntimeErrorTCDSL(f"unknown target instruction '{op}'")
            pc += 1
        return self.output, self.events

    def _pop(self) -> Any:
        if not self.stack:
            raise RuntimeErrorTCDSL("stack underflow")
        return self.stack.pop()

    def _binary(self, op: str, left: Any, right: Any) -> Any:
        if op == "ADD":
            return left + right
        if op == "SUB":
            return left - right
        if op == "MUL":
            return left * right
        if op == "DIV":
            if right == 0:
                raise RuntimeErrorTCDSL("division by zero")
            return left / right
        comparisons = {
            "LT": left < right,
            "GT": left > right,
            "LE": left <= right,
            "GE": left >= right,
            "EQ": left == right,
            "NE": left != right,
            "AND": bool(left and right),
            "OR": bool(left or right),
        }
        return comparisons[op]

    def _label(self, label: str) -> int:
        if label not in self.labels:
            raise RuntimeErrorTCDSL(f"unknown label '{label}'")
        return self.labels[label]

    def _read(self, op: str) -> Any:
        if self.input_index >= len(self.inputs):
            raise RuntimeErrorTCDSL(f"input exhausted while reading {op[4:].lower()} value")
        value = self.inputs[self.input_index]
        self.input_index += 1
        try:
            if op == "READI":
                return int(value)
            if op == "READF":
                return float(value)
            if isinstance(value, bool):
                return value
            normalized = str(value).strip().lower()
            if normalized in {"true", "1"}:
                return True
            if normalized in {"false", "0"}:
                return False
            raise ValueError
        except (TypeError, ValueError):
            raise RuntimeErrorTCDSL(f"invalid {op[4:].lower()} input {value!r}") from None


def ast_text(program: Program) -> str:
    lines = ["Program"]

    def expression_text(expression: Expr | None, prefix: str) -> None:
        if isinstance(expression, Literal):
            lines.append(f"{prefix}Lit({expression.value} : {expression.type})")
        elif isinstance(expression, Variable):
            lines.append(f"{prefix}Var {expression.name}")
        elif isinstance(expression, Unary):
            lines.append(f"{prefix}UnaryOp {expression.operator}")
            expression_text(expression.operand, prefix + "    ")
        elif isinstance(expression, Binary):
            lines.append(f"{prefix}BinOp {expression.operator}")
            expression_text(expression.left, prefix + "    ")
            expression_text(expression.right, prefix + "    ")

    def statement_text(statement: Statement, prefix: str) -> None:
        if isinstance(statement, Declaration):
            lines.append(f"{prefix}Decl {statement.name} : {statement.var_type}")
            if statement.initializer:
                expression_text(statement.initializer, prefix + "    ")
        elif isinstance(statement, Assignment):
            lines.append(f"{prefix}Assign {statement.name}")
            expression_text(statement.expression, prefix + "    ")
        elif isinstance(statement, IfStatement):
            lines.append(f"{prefix}If")
            lines.append(prefix + "    Cond:")
            expression_text(statement.condition, prefix + "        ")
            lines.append(prefix + "    Then:")
            statement_text(statement.then_branch, prefix + "        ")
            if statement.else_branch:
                lines.append(prefix + "    Else:")
                statement_text(statement.else_branch, prefix + "        ")
        elif isinstance(statement, WhileStatement):
            lines.append(f"{prefix}While")
            lines.append(prefix + "    Cond:")
            expression_text(statement.condition, prefix + "        ")
            lines.append(prefix + "    Body:")
            statement_text(statement.body, prefix + "        ")
        elif isinstance(statement, Block):
            lines.append(f"{prefix}Block ({len(statement.statements)} stmts)")
            for child in statement.statements:
                statement_text(child, prefix + "    ")
        elif isinstance(statement, LightStatement):
            lines.append(f"{prefix}Light {statement.direction}, {statement.colour}")
        elif isinstance(statement, WaitStatement):
            lines.append(f"{prefix}Wait")
            expression_text(statement.expression, prefix + "    ")
        elif isinstance(statement, PrintStatement):
            lines.append(f"{prefix}Print")
            expression_text(statement.expression, prefix + "    ")
        elif isinstance(statement, ReadStatement):
            lines.append(f"{prefix}Read {statement.name}")

    for statement in program.statements:
        statement_text(statement, "|-- ")
    return "\n".join(lines)


def token_text(tokens: list[Token]) -> str:
    return "\n".join(str(token) for token in tokens)


def semantic_text(analyzer: SemanticAnalyzer) -> str:
    lines: list[str] = []
    lines.extend(str(error) for error in analyzer.errors)
    lines.extend(f"Warning: {error}" for error in analyzer.warnings)
    if not analyzer.errors and not analyzer.warnings:
        lines.append("No semantic errors or warnings.")
    lines.append("")
    lines.append("Name           Type     Scope  Lvl  Addr  Init   Mangled")
    for symbol in analyzer.symbols.symbols:
        lines.append(
            f"{symbol.name:<14} {symbol.var_type:<8} {symbol.scope_id:<6} "
            f"{symbol.level:<4} {symbol.address:<5} {str(symbol.initialized).lower():<6} "
            f"{symbol.mangled_name}"
        )
    return "\n".join(lines)


def tac_text(instructions: list[Instruction]) -> str:
    return "\n".join(f"{index:02}: {instruction.format()}" for index, instruction in enumerate(instructions))


def target_text(instructions: list[TargetInstruction], memory: dict[str, int]) -> str:
    lines = [f"Memory map: {memory}", ""]
    lines.extend(f"{index:02}: {instruction.format()}" for index, instruction in enumerate(instructions))
    return "\n".join(lines)


def _not_generated(phase: str, reason: str) -> str:
    return f"({phase} not generated. {reason}.)"


def compile_source(
    source: str,
    inputs: Iterable[Any] | None = None,
    run: bool = False,
) -> dict[str, Any]:
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    lexical_errors = lexer.errors
    if lexical_errors:
        errors = [str(error) for error in lexical_errors]
        return {
            "ok": False,
            "stoppedAt": "lexical",
            "summary": "Compilation stopped during lexical analysis.",
            "warnings": [],
            "errors": errors,
            "phases": {
                "tokens": token_text(tokens),
                "ast": _not_generated("AST", "lexical analysis failed"),
                "semantic": _not_generated("Symbol table", "lexical analysis failed"),
                "tac": _not_generated("TAC", "lexical analysis failed"),
                "optimized": _not_generated("Optimized TAC", "lexical analysis failed"),
                "target": _not_generated("Target code", "lexical analysis failed"),
                "vm": _not_generated("Virtual machine output", "lexical analysis failed"),
            },
            "events": [],
            "parity": "—",
        }

    parser = Parser(tokens)
    program = parser.parse()
    if parser.errors:
        errors = [str(error) for error in parser.errors]
        return {
            "ok": False,
            "stoppedAt": "syntax",
            "summary": "Compilation stopped during syntax analysis.",
            "warnings": [],
            "errors": errors,
            "phases": {
                "tokens": token_text(tokens),
                "ast": "\n".join(errors),
                "semantic": _not_generated("Symbol table", "syntax analysis failed"),
                "tac": _not_generated("TAC", "syntax analysis failed"),
                "optimized": _not_generated("Optimized TAC", "syntax analysis failed"),
                "target": _not_generated("Target code", "syntax analysis failed"),
                "vm": _not_generated("Virtual machine output", "syntax analysis failed"),
            },
            "events": [],
            "parity": "—",
        }

    analyzer = SemanticAnalyzer()
    analyzer.analyze(program)
    if analyzer.errors:
        errors = [str(error) for error in analyzer.errors]
        return {
            "ok": False,
            "stoppedAt": "semantic",
            "summary": "Compilation stopped during semantic analysis.",
            "warnings": [str(error) for error in analyzer.warnings],
            "errors": errors,
            "phases": {
                "tokens": token_text(tokens),
                "ast": ast_text(program),
                "semantic": semantic_text(analyzer),
                "tac": _not_generated("TAC", "semantic analysis failed"),
                "optimized": _not_generated("Optimized TAC", "semantic analysis failed"),
                "target": _not_generated("Target code", "semantic analysis failed"),
                "vm": _not_generated("Virtual machine output", "semantic analysis failed"),
            },
            "events": [],
            "parity": "—",
        }

    generator = TACGenerator(analyzer.symbols)
    raw_tac = generator.generate(program)
    optimizer = Optimizer()
    optimized_tac = optimizer.optimize(copy.deepcopy(raw_tac))
    target_generator = TargetGenerator(analyzer.symbols.symbols)
    target, memory = target_generator.generate(optimized_tac)
    raw_target, _ = target_generator.generate(raw_tac)
    input_values = list(inputs or [])

    vm_output = "Virtual machine not executed. Press Run to execute the compiled program."
    events: list[dict[str, Any]] = []
    parity = "NOT RUN"
    runtime_errors: list[str] = []
    if run:
        try:
            vm = VirtualMachine(target, input_values)
            output, events = vm.run()
            raw_vm = VirtualMachine(raw_target, input_values)
            raw_output, raw_events = raw_vm.run()
            parity = "IDENTICAL" if output == raw_output and events == raw_events else "DIFFERENT"
            vm_output = "\n".join(output)
            if parity != "IDENTICAL":
                runtime_errors.append(
                    "Optimizer parity check failed: optimized and unoptimized execution differ."
                )
        except RuntimeErrorTCDSL as error:
            runtime_errors.append(f"Runtime Error: {error}")
            vm_output = "\n".join(runtime_errors)

    optimization_log = "\n".join(f"- {entry}" for entry in optimizer.log) or "(No transformations triggered.)"
    optimized_listing = f"{tac_text(optimized_tac)}\n\n--- Optimization log ---\n{optimization_log}"
    if runtime_errors:
        return {
            "ok": False,
            "stoppedAt": "runtime",
            "summary": "Compilation succeeded, but execution failed.",
            "warnings": [str(error) for error in analyzer.warnings],
            "errors": runtime_errors,
            "phases": {
                "tokens": token_text(tokens),
                "ast": ast_text(program),
                "semantic": semantic_text(analyzer),
                "tac": tac_text(raw_tac),
                "optimized": optimized_listing,
                "target": target_text(target, memory),
                "vm": vm_output,
            },
            "events": events,
            "parity": parity,
        }

    return {
        "ok": True,
        "stoppedAt": "none",
        "summary": "Compilation succeeded." + (" Execution completed." if run else ""),
        "warnings": [str(error) for error in analyzer.warnings],
        "errors": [],
        "phases": {
            "tokens": token_text(tokens),
            "ast": ast_text(program),
            "semantic": semantic_text(analyzer),
            "tac": tac_text(raw_tac),
            "optimized": optimized_listing,
            "target": target_text(target, memory),
            "vm": vm_output,
        },
        "events": events,
        "parity": parity,
    }


def _print_result(result: dict[str, Any], no_run: bool) -> None:
    print("=== TOKENS ===")
    print(result["phases"]["tokens"])
    print("\n=== AST ===")
    print(result["phases"]["ast"])
    print("\n=== SEMANTIC ANALYSIS ===")
    print(result["phases"]["semantic"])
    if result["stoppedAt"] != "none":
        print("\n=== ERRORS ===")
        print("\n".join(result["errors"]))
        return
    print("\n=== THREE-ADDRESS CODE ===")
    print(result["phases"]["tac"])
    print("\n=== OPTIMIZED TAC ===")
    print(result["phases"]["optimized"])
    print("\n=== TARGET CODE ===")
    print(result["phases"]["target"])
    if not no_run:
        print("\n=== VIRTUAL MACHINE OUTPUT ===")
        print(result["phases"]["vm"])
        print(f"\nOptimizer parity: {result['parity']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile and execute a TCDSL program.")
    parser.add_argument("source", type=Path, help="path to a .tcl source file")
    parser.add_argument(
        "--input",
        nargs="*",
        default=[],
        help="input values supplied in read() order",
    )
    parser.add_argument("--no-run", action="store_true", help="stop after target-code generation")
    args = parser.parse_args(argv)
    try:
        source = args.source.read_text(encoding="utf-8")
    except OSError as error:
        parser.error(str(error))
    result = compile_source(source, args.input, run=not args.no_run)
    _print_result(result, args.no_run)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
