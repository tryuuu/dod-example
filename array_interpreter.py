from array import array
from dataclasses import dataclass, field
from enum import IntEnum
import re
import sys


class Tag(IntEnum):
    NUMBER = 0
    ADD = 1
    SUBTRACT = 2
    MULTIPLY = 3
    DIVIDE = 4
    LPAREN = 5
    RPAREN = 6
    EOF = 7


SYMBOLS = {
    "+": Tag.ADD,
    "-": Tag.SUBTRACT,
    "*": Tag.MULTIPLY,
    "/": Tag.DIVIDE,
    "(": Tag.LPAREN,
    ")": Tag.RPAREN,
}
NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


@dataclass
class TokenList:
    tags: array = field(default_factory=lambda: array("B"))
    starts: array = field(default_factory=lambda: array("I"))
    ends: array = field(default_factory=lambda: array("I"))

    def add(self, tag: Tag, start: int, end: int):
        self.tags.append(tag)
        self.starts.append(start)
        self.ends.append(end)


@dataclass
class NodeList:
    tags: array = field(default_factory=lambda: array("B"))
    main_tokens: array = field(default_factory=lambda: array("I"))
    lhs: array = field(default_factory=lambda: array("I"))
    rhs: array = field(default_factory=lambda: array("I"))

    def add(self, tag: Tag, main_token: int, lhs: int = 0, rhs: int = 0) -> int:
        index = len(self.tags)
        self.tags.append(tag)
        self.main_tokens.append(main_token)
        self.lhs.append(lhs)
        self.rhs.append(rhs)
        return index


@dataclass
class Ast:
    source: str
    tokens: TokenList
    nodes: NodeList
    root: int


def tokenize(source: str) -> TokenList:
    tokens = TokenList()
    position = 0
    while position < len(source):
        char = source[position]
        if char in " \t\f\r\n":
            position += 1
            continue
        match = NUMBER.match(source, position)
        if match:
            tokens.add(Tag.NUMBER, position, match.end())
            position = match.end()
        elif char in SYMBOLS:
            tokens.add(SYMBOLS[char], position, position + 1)
            position += 1
        else:
            raise SyntaxError(f"Unexpected character at position {position}: {char!r}")
    tokens.add(Tag.EOF, len(source), len(source))
    return tokens


class Parser:
    def __init__(self, source: str):
        self.source = source
        self.tokens = tokenize(source)
        self.tok_i = 0
        self.nodes = NodeList()

    def expect(self, tag: Tag) -> int:
        if self.tokens.tags[self.tok_i] != tag:
            position = self.tokens.starts[self.tok_i]
            raise SyntaxError(f"Expected {tag.name} at position {position}.")
        index = self.tok_i
        self.tok_i += 1
        return index

    def parse(self) -> Ast:
        root = self.expr()
        self.expect(Tag.EOF)
        return Ast(self.source, self.tokens, self.nodes, root)

    def expr(self) -> int:
        left = self.term()
        while self.tokens.tags[self.tok_i] in (Tag.ADD, Tag.SUBTRACT):
            token = self.tok_i
            self.tok_i += 1
            right = self.term()
            left = self.nodes.add(self.tokens.tags[token], token, left, right)
        return left

    def term(self) -> int:
        left = self.atom()
        while self.tokens.tags[self.tok_i] in (Tag.MULTIPLY, Tag.DIVIDE):
            token = self.tok_i
            self.tok_i += 1
            right = self.atom()
            left = self.nodes.add(self.tokens.tags[token], token, left, right)
        return left

    def atom(self) -> int:
        if self.tokens.tags[self.tok_i] == Tag.LPAREN:
            self.tok_i += 1
            node = self.expr()
            self.expect(Tag.RPAREN)
            return node
        token = self.expect(Tag.NUMBER)
        return self.nodes.add(Tag.NUMBER, token)


def parse(source: str) -> Ast:
    return Parser(source).parse()


class Interpreter:
    def evaluate(self, ast: Ast, node_index: int = None) -> float:
        if node_index is None:
            node_index = ast.root
        tag = ast.nodes.tags[node_index]
        if tag == Tag.NUMBER:
            token = ast.nodes.main_tokens[node_index]
            start = ast.tokens.starts[token]
            end = ast.tokens.ends[token]
            return float(ast.source[start:end])
        left = self.evaluate(ast, ast.nodes.lhs[node_index])
        right = self.evaluate(ast, ast.nodes.rhs[node_index])
        if tag == Tag.ADD:
            return left + right
        if tag == Tag.SUBTRACT:
            return left - right
        if tag == Tag.MULTIPLY:
            return left * right
        if tag == Tag.DIVIDE:
            return left / right
        raise TypeError(f"Unsupported AST tag: {tag!r}")


def main():
    interpreter = Interpreter()

    def run(source):
        try:
            print(interpreter.evaluate(parse(source)))
        except SyntaxError as error:
            print(f"Syntax error: {error}", file=sys.stderr)
            return 1
        except ZeroDivisionError:
            print("Calculation error: division by zero.", file=sys.stderr)
            return 1
        return 0

    if len(sys.argv) > 1:
        return run(" ".join(sys.argv[1:]))

    while True:
        try:
            source = input(">>> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if source in {"exit", "quit"}:
            return 0
        if source:
            run(source)


if __name__ == "__main__":
    sys.exit(main())
