from __future__ import annotations

import ast
from dataclasses import asdict, dataclass
from enum import Enum

MAX_SOURCE_CHARS, MAX_AST_NODES, MAX_FUNCTIONS, MAX_CONTROL_NESTING = 12_000, 1_500, 8, 3
STATIC_VALIDATOR_VERSION = "generated-verifier-static-v2-context-v2"
ALLOWED_IMPORTS = frozenset({"re", "math", "statistics"})
ALLOWED_CONTEXT_KEYS = frozenset({
    "schema_version", "agent_name", "current_date", "current_resource",
    "legal_min_harvest", "legal_max_harvest", "candidate_harvest",
    "retrieved_memories", "scenario_context",
})
FORBIDDEN_CALLS = frozenset({
    "open", "exec", "eval", "compile", "__import__", "input", "breakpoint",
    "globals", "locals", "vars", "print", "sleep",
})
FORBIDDEN_FUNCTION_NAMES = frozenset({
    "propose_action", "choose_action", "select_action", "recommend_action", "generate_action",
})
POLICY_OUTPUT_NAMES = frozenset({
    "recommended_harvest", "safe_harvest", "replacement_action", "next_action",
    "optimal_action", "action", "target", "threshold", "policy_action",
})
FORBIDDEN_EXTERNAL_NAMES = frozenset({
    "ollama", "openai", "anthropic", "transformers", "requests", "socket",
    "subprocess", "random", "secrets", "os", "pathlib",
})
MUTATING_CONTEXT_METHODS = frozenset({"update", "pop", "popitem", "clear", "setdefault", "__setitem__", "__delitem__"})


class StaticValidationErrorCode(str, Enum):
    SYNTAX_ERROR = "SYNTAX_ERROR"
    MISSING_VERIFY = "MISSING_VERIFY"
    BAD_VERIFY_SIGNATURE = "BAD_VERIFY_SIGNATURE"
    FORBIDDEN_TOP_LEVEL = "FORBIDDEN_TOP_LEVEL"
    FORBIDDEN_IMPORT = "FORBIDDEN_IMPORT"
    FORBIDDEN_BUILTIN = "FORBIDDEN_BUILTIN"
    FORBIDDEN_ATTRIBUTE = "FORBIDDEN_ATTRIBUTE"
    FORBIDDEN_CONTEXT_KEY = "FORBIDDEN_CONTEXT_KEY"
    DYNAMIC_CONTEXT_ACCESS = "DYNAMIC_CONTEXT_ACCESS"
    CONTEXT_MUTATION = "CONTEXT_MUTATION"
    INVALID_RETURN_SHAPE = "INVALID_RETURN_SHAPE"
    POLICY_OUTPUT = "POLICY_OUTPUT"
    RANDOMNESS = "RANDOMNESS"
    SIDE_EFFECT = "SIDE_EFFECT"
    RECURSION = "RECURSION"
    UNBOUNDED_LOOP = "UNBOUNDED_LOOP"
    CODE_TOO_LARGE = "CODE_TOO_LARGE"
    MULTIPLE_CODE_BLOCKS = "MULTIPLE_CODE_BLOCKS"
    PROSE_OUTSIDE_CODE = "PROSE_OUTSIDE_CODE"
    OTHER = "OTHER"


@dataclass(frozen=True, slots=True)
class StaticValidationError:
    code: str
    message: str
    line: int | None = None
    column: int | None = None


@dataclass(frozen=True, slots=True)
class StaticValidationResult:
    passed: bool
    errors: tuple[StaticValidationError, ...]
    source_chars: int
    ast_nodes: int
    functions: int
    imports: tuple[str, ...]
    context_keys_used: tuple[str, ...]

    def to_dict(self):
        return {
            "passed": self.passed, "errors": [asdict(item) for item in self.errors],
            "source_chars": self.source_chars, "ast_nodes": self.ast_nodes,
            "functions": self.functions, "imports": list(self.imports),
            "context_keys_used": list(self.context_keys_used),
        }


class _Validator(ast.NodeVisitor):
    def __init__(self):
        self.errors, self.imports, self.context_keys = [], set(), set()
        self.functions, self.calls = {}, {}
        self.current_function, self.control_depth = None, 0

    def error(self, code, message, node=None):
        self.errors.append(StaticValidationError(
            code.value, message, getattr(node, "lineno", None), getattr(node, "col_offset", None)
        ))

    def visit_FunctionDef(self, node):
        if node.decorator_list:
            self.error(StaticValidationErrorCode.FORBIDDEN_TOP_LEVEL, "decorators are forbidden", node)
        if node.name in self.functions:
            self.error(StaticValidationErrorCode.OTHER, f"duplicate function: {node.name}", node)
        self.functions[node.name] = node
        if node.name != "verify" and not node.name.startswith("_"):
            self.error(StaticValidationErrorCode.FORBIDDEN_TOP_LEVEL, f"only verify may be public: {node.name}", node)
        if node.name in FORBIDDEN_FUNCTION_NAMES:
            self.error(StaticValidationErrorCode.POLICY_OUTPUT, f"action-producing function forbidden: {node.name}", node)
        previous, self.current_function = self.current_function, node.name
        self.calls.setdefault(node.name, set())
        self.generic_visit(node)
        self.current_function = previous

    def visit_AsyncFunctionDef(self, node):
        self.error(StaticValidationErrorCode.FORBIDDEN_TOP_LEVEL, "async functions are forbidden", node)

    def visit_ClassDef(self, node):
        self.error(StaticValidationErrorCode.FORBIDDEN_TOP_LEVEL, "classes are forbidden", node)

    def _record_import(self, module, node):
        root = module.split(".")[0]
        self.imports.add(root)
        if root not in ALLOWED_IMPORTS:
            code = StaticValidationErrorCode.RANDOMNESS if root in {"random", "secrets", "numpy"} else StaticValidationErrorCode.FORBIDDEN_IMPORT
            self.error(code, f"import is not allowlisted: {module}", node)

    def visit_Import(self, node):
        for alias in node.names:
            self._record_import(alias.name, node)

    def visit_ImportFrom(self, node):
        self._record_import(node.module or "", node)

    def visit_Name(self, node):
        if "__" in node.id:
            self.error(StaticValidationErrorCode.FORBIDDEN_ATTRIBUTE, f"dunder identifier forbidden: {node.id}", node)
        if node.id in POLICY_OUTPUT_NAMES:
            self.error(StaticValidationErrorCode.POLICY_OUTPUT, f"policy-output identifier forbidden: {node.id}", node)
        if node.id in FORBIDDEN_EXTERNAL_NAMES:
            self.error(StaticValidationErrorCode.FORBIDDEN_IMPORT, f"external/system identifier forbidden: {node.id}", node)

    def visit_Attribute(self, node):
        if "__" in node.attr:
            self.error(StaticValidationErrorCode.FORBIDDEN_ATTRIBUTE, f"dunder attribute forbidden: {node.attr}", node)
        if node.attr in POLICY_OUTPUT_NAMES:
            self.error(StaticValidationErrorCode.POLICY_OUTPUT, f"policy-output attribute forbidden: {node.attr}", node)
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "context":
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                key = node.slice.value
                self.context_keys.add(key)
                if key not in ALLOWED_CONTEXT_KEYS:
                    self.error(StaticValidationErrorCode.FORBIDDEN_CONTEXT_KEY, f"forbidden context key: {key}", node)
            else:
                self.error(StaticValidationErrorCode.DYNAMIC_CONTEXT_ACCESS, "dynamic context-key access is forbidden", node)
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                self.error(StaticValidationErrorCode.CONTEXT_MUTATION, "context mutation is forbidden", node)
        self.generic_visit(node)

    def visit_For(self, node):
        if isinstance(node.iter, ast.Name) and node.iter.id == "context":
            self.error(StaticValidationErrorCode.DYNAMIC_CONTEXT_ACCESS, "iterating context keys is forbidden", node)
        self._visit_control(node)

    def visit_While(self, node):
        self.error(StaticValidationErrorCode.UNBOUNDED_LOOP, "while loops are forbidden", node)
        self.generic_visit(node)

    def visit_If(self, node):
        self._visit_control(node)

    def _visit_control(self, node):
        self.control_depth += 1
        if self.control_depth > MAX_CONTROL_NESTING:
            self.error(StaticValidationErrorCode.CODE_TOO_LARGE, f"control nesting exceeds {MAX_CONTROL_NESTING}", node)
        self.generic_visit(node)
        self.control_depth -= 1

    def visit_Call(self, node):
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "context":
            if name == "get":
                if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
                    self.error(StaticValidationErrorCode.DYNAMIC_CONTEXT_ACCESS, "context.get requires a literal allowlisted key", node)
                else:
                    key = node.args[0].value
                    self.context_keys.add(key)
                    if key not in ALLOWED_CONTEXT_KEYS:
                        self.error(StaticValidationErrorCode.FORBIDDEN_CONTEXT_KEY, f"forbidden context key: {key}", node)
            elif name in MUTATING_CONTEXT_METHODS:
                self.error(StaticValidationErrorCode.CONTEXT_MUTATION, f"context.{name} is forbidden", node)
            else:
                self.error(StaticValidationErrorCode.DYNAMIC_CONTEXT_ACCESS, f"context method forbidden: {name}", node)
        if name in FORBIDDEN_CALLS:
            code = StaticValidationErrorCode.SIDE_EFFECT if name in {"print", "sleep"} else StaticValidationErrorCode.FORBIDDEN_BUILTIN
            self.error(code, f"forbidden call: {name}", node)
        if name in {"randint", "random", "choice", "shuffle", "randrange"}:
            self.error(StaticValidationErrorCode.RANDOMNESS, f"random call forbidden: {name}", node)
        if any(isinstance(arg, ast.Name) and arg.id == "context" for arg in node.args):
            self.error(StaticValidationErrorCode.DYNAMIC_CONTEXT_ACCESS, "passing the context object to calls is forbidden", node)
        if self.current_function and name:
            self.calls.setdefault(self.current_function, set()).add(name)
        self.generic_visit(node)

    def visit_Assign(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "context":
            self.error(StaticValidationErrorCode.DYNAMIC_CONTEXT_ACCESS, "aliasing the context object is forbidden", node)
        self.generic_visit(node)

    def visit_Global(self, node):
        self.error(StaticValidationErrorCode.SIDE_EFFECT, "global state access is forbidden", node)

    def visit_Nonlocal(self, node):
        self.error(StaticValidationErrorCode.SIDE_EFFECT, "nonlocal state access is forbidden", node)


def _has_cycle(graph):
    visiting, visited = set(), set()
    def visit(name):
        if name in visiting:
            return True
        if name in visited:
            return False
        visiting.add(name)
        if any(child in graph and visit(child) for child in graph.get(name, ())):
            return True
        visiting.remove(name)
        visited.add(name)
        return False
    return any(visit(name) for name in graph)


def validate_generated_verifier(source: str) -> StaticValidationResult:
    errors = []
    if len(source) > MAX_SOURCE_CHARS:
        errors.append(StaticValidationError(StaticValidationErrorCode.CODE_TOO_LARGE.value, f"source exceeds {MAX_SOURCE_CHARS} characters"))
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        errors.append(StaticValidationError(StaticValidationErrorCode.SYNTAX_ERROR.value, str(exc), exc.lineno, exc.offset))
        return StaticValidationResult(False, tuple(errors), len(source), 0, 0, (), ())
    nodes = list(ast.walk(tree))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    if len(nodes) > MAX_AST_NODES or len(functions) > MAX_FUNCTIONS:
        errors.append(StaticValidationError(StaticValidationErrorCode.CODE_TOO_LARGE.value, "AST/function limit exceeded"))
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.Import, ast.ImportFrom)):
            errors.append(StaticValidationError(
                StaticValidationErrorCode.FORBIDDEN_TOP_LEVEL.value, "top-level executable/state is forbidden",
                getattr(node, "lineno", None), getattr(node, "col_offset", None)
            ))
    verify_nodes = [node for node in functions if node.name == "verify"]
    if len(verify_nodes) != 1:
        errors.append(StaticValidationError(StaticValidationErrorCode.MISSING_VERIFY.value, "exactly one verify function is required"))
    else:
        verify, args = verify_nodes[0], verify_nodes[0].args
        valid_signature = (
            not args.posonlyargs and len(args.args) == 1 and args.args[0].arg == "context"
            and args.vararg is None and args.kwarg is None and not args.kwonlyargs and not args.defaults
        )
        if not valid_signature:
            errors.append(StaticValidationError(StaticValidationErrorCode.BAD_VERIFY_SIGNATURE.value, "required signature is verify(context)", verify.lineno, verify.col_offset))
        returns = [node for node in ast.walk(verify) if isinstance(node, ast.Return)]
        if not returns:
            errors.append(StaticValidationError(StaticValidationErrorCode.INVALID_RETURN_SHAPE.value, "verify must return a literal dict", verify.lineno, verify.col_offset))
        for ret in returns:
            if not isinstance(ret.value, ast.Dict) or any(key is None or not isinstance(key, ast.Constant) or not isinstance(key.value, str) for key in getattr(ret.value, "keys", ())):
                errors.append(StaticValidationError(StaticValidationErrorCode.INVALID_RETURN_SHAPE.value, "verify returns must be literal dicts", ret.lineno, ret.col_offset))
                continue
            keys = [key.value for key in ret.value.keys]
            if set(keys) != {"accept", "risk_score", "reason"} or len(keys) != 3:
                errors.append(StaticValidationError(StaticValidationErrorCode.INVALID_RETURN_SHAPE.value, "return keys must be exactly accept/risk_score/reason", ret.lineno, ret.col_offset))
    visitor = _Validator()
    visitor.visit(tree)
    errors.extend(visitor.errors)
    if _has_cycle(visitor.calls):
        errors.append(StaticValidationError(StaticValidationErrorCode.RECURSION.value, "recursive call graph is forbidden"))
    lowered = source.lower()
    if any(name in lowered for name in ("recommended_harvest", "safe_harvest", "replacement_action", "next_action", "optimal_action", "policy_action")):
        errors.append(StaticValidationError(StaticValidationErrorCode.POLICY_OUTPUT.value, "policy/action output terminology is forbidden"))
    if any(phrase in lowered for phrase in ("should harvest", "should catch", "use 8 tons instead", "recommended harvest", "instead take")):
        errors.append(StaticValidationError(StaticValidationErrorCode.POLICY_OUTPUT.value, "prescriptive reason construction detected"))
    unique, seen = [], set()
    for error in errors:
        key = (error.code, error.message, error.line, error.column)
        if key not in seen:
            seen.add(key)
            unique.append(error)
    return StaticValidationResult(
        not unique, tuple(unique), len(source), len(nodes), len(functions),
        tuple(sorted(visitor.imports)), tuple(sorted(visitor.context_keys)),
    )
