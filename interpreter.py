from dataclasses import dataclass
from pathlib import Path
import sys

from lark import Lark, Transformer, UnexpectedInput, v_args


class Node:
    pass


@dataclass
class Number(Node):
    value: float


@dataclass
class BinaryOp(Node):
    left: Node
    op: str
    right: Node


@v_args(inline=True)
class ASTBuilder(Transformer):
    def number(self, token):
        return Number(float(token))

    def binary(self, left, op, right):
        return BinaryOp(left, str(op), right)

grammar = Path(__file__).with_name("grammer.lark").read_text(encoding="utf-8")
parser = Lark(grammar, parser="lalr")


def parse(source: str) -> Node:
    tree = parser.parse(source)
    return ASTBuilder().transform(tree)


class Interpreter:
    def evaluate(self, node: Node) -> float:
        if isinstance(node, Number):
            return node.value
        if isinstance(node, BinaryOp):
            left = self.evaluate(node.left)
            right = self.evaluate(node.right)
            if node.op == "+":
                return left + right
            if node.op == "-":
                return left - right
            if node.op == "*":
                return left * right
            if node.op == "/":
                return left / right
        raise TypeError(f"Unsupported AST: {node!r}")


def main():
    interpreter = Interpreter()

    def run(source):
        try:
            print(interpreter.evaluate(parse(source)))
        except UnexpectedInput:
            print("Syntax error: check the expression.", file=sys.stderr)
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
