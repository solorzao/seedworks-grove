"""Two people who work on one program can give the same name to two things. Python takes the later one without a word, and whatever goes by the
earlier one is wrong from then on."""
import ast
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def given(tree):
    """The names that a program gives at its top level, each with its line. A name made out of itself, such as `A = A + B`, goes on and is no second one."""
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node.name, node.lineno
        elif isinstance(node, ast.Assign):
            used = {one.id for one in ast.walk(node.value) if isinstance(one, ast.Name)}
            for target in node.targets:
                yield from ((one.id, node.lineno) for one in ast.walk(target) if isinstance(one, ast.Name) and isinstance(one.ctx, ast.Store) and one.id not in used)


class NamesTests(unittest.TestCase):
    def test_no_program_gives_one_name_to_two_things(self):
        for folder in ("tools", "hooks", "dashboard", "tests"):
            for file in sorted((REPO / folder).glob("*.py")):
                with self.subTest(f"{folder}/{file.name}"):
                    lines = {}
                    for name, line in given(ast.parse(file.read_text(encoding="utf-8"))):
                        lines.setdefault(name, []).append(line)
                    self.assertEqual({name: at for name, at in lines.items() if len(at) > 1 and name != "_"}, {})


if __name__ == "__main__":
    unittest.main()
