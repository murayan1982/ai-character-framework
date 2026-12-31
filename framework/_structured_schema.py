"""Closed JSON Schema subset for structured text sessions."""
from collections import defaultdict, deque
import json
import re

_LIMIT = 65536
_INT_MAX = 9007199254740991
_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_PATTERN = re.compile(
    r"\^([a-zA-Z0-9_-]*)(?:(\[a-z\]|\[A-Z\]|\[0-9\]|\[a-z0-9\]|\[A-Z0-9\]|\[a-z0-9_\])"
    r"\{([0-9]{1,3})(?:,([0-9]{1,3}))?\})?\$"
)
_TYPES = {"string": str, "integer": int, "boolean": bool, "array": list, "object": dict}
_BOUNDS = {
    "array": ("minItems", "maxItems", 0, 1024),
    "string": ("minLength", "maxLength", 0, 131072),
    "integer": ("minimum", "maximum", -_INT_MAX, _INT_MAX),
}


class InvalidSchema(ValueError):
    pass


class DataLimit(ValueError):
    pass


def _require(valid):
    if not valid:
        raise InvalidSchema("Invalid structured output schema")


class _Budget:
    def __init__(self):
        self.remaining = _LIMIT

    def reserve(self, count=1):
        _require(count <= self.remaining)
        self.remaining -= count


def _copy_input(value, budget):
    # Visit shared objects once per occurrence. Only ancestors constitute a cycle.
    nodes = characters = 0
    ancestors = set()

    def string(text):
        nonlocal characters
        _require(type(text) is str)
        characters += len(text)
        _require(characters <= 32768)
        budget.reserve(len(text))
        _require(not any(0xD800 <= ord(c) <= 0xDFFF for c in text))
        return text

    def visit(item, depth):
        nonlocal nodes
        budget.reserve(2)
        nodes += 1
        _require(nodes <= 4096 and depth <= 32)
        if type(item) is str:
            return string(item)
        if type(item) is int:
            _require(item.bit_length() <= 53)
            return item
        if type(item) is bool:
            return item
        _require(type(item) in (list, dict) and len(item) <= 4096 - nodes)
        budget.reserve(2)
        _require(id(item) not in ancestors)
        ancestors.add(id(item))
        if type(item) is dict:
            result = {}
            for key, child in item.items():
                budget.reserve(2)
                result[string(key)] = visit(child, depth + 1)
        else:
            result = []
            for child in item:
                budget.reserve()
                result.append(visit(child, depth + 1))
        ancestors.remove(id(item))
        return result

    return visit(value, 1)


def check_options(options):
    _require(type(options) is dict and len(options) == 2)
    _require(all(type(k) is str for k in options) and options.keys() == {"name", "schema"})
    name = options["name"]
    _require(type(name) is str and _NAME.fullmatch(name))
    _require(type(options["schema"]) is dict)


def _matches(node, value):
    kind = node["type"]
    if type(value) is not _TYPES[kind]:
        return False
    if kind in _BOUNDS:
        lower, upper, minimum, maximum = _BOUNDS[kind]
        size = value if kind == "integer" else len(value)
        if not node.get(lower, minimum) <= size <= node.get(upper, maximum):
            return False
    if "pattern" in node and not re.fullmatch(node["pattern"], value, re.ASCII):
        return False
    return "enum" not in node or value in node["enum"]


class _SchemaCheck:
    def __init__(self, root, budget):
        self.root = root
        self.charge = budget.reserve
        self.defs = root.get("$defs", {})
        _require(type(self.defs) is dict and len(self.defs) <= 64)
        _require("$defs" not in root or self.defs)
        self.graph = {"": []}
        self.flat = {"": []}
        self.properties = self.enums = 0
        self.parents = defaultdict(list)
        self.pending = {}

    def check(self):
        _require(self.root.get("type") == "object")
        for name in self.defs:
            self.charge(2 + len(name))
            _require(_NAME.fullmatch(name))
            self.graph[name] = []
            self.flat[name] = []
        self.visit(self.root, "", 1, False)
        for name, node in self.defs.items():
            self.visit(node, name, 1, False)
        self.check_graph()
        self.check_termination()

    def visit(self, node, owner, depth, descended):
        self.charge(3)
        _require(depth <= 10 and type(node) is dict)
        kind = node.get("type")
        children = []
        needed = 0
        if "$ref" in node:
            ref = node["$ref"]
            _require(len(node) == 1 and type(ref) is str)
            self.charge(len(ref) + 3)
            prefix = "#/$defs/"
            target = ref[len(prefix):]
            _require(ref.startswith(prefix) and target in self.defs)
            self.graph[owner].append(target)
            if not descended:
                self.charge()
                self.flat[owner].append(target)
            children = [self.defs[target]]
            needed = 1
        elif "anyOf" in node:
            children = node["anyOf"]
            _require(len(node) == 1 and type(children) is list and 2 <= len(children) <= 16)
            needed = 1
        else:
            _require(type(kind) is str and kind in _TYPES)
            keys = {"type"}
            if kind == "object":
                keys.update(("properties", "required", "additionalProperties"))
                if node is self.root:
                    keys.add("$defs")
                props = node.get("properties")
                required = node.get("required")
                _require(type(props) is dict and props and type(required) is list)
                self.properties += len(props)
                _require(self.properties <= 512 and len(required) == len(props))
                self.charge(3 * len(required))
                _require(all(type(k) is str for k in required) and set(required) == props.keys())
                _require(node.get("additionalProperties") is False)
                children = list(props.values())
                needed = len(children)
                descended = True
            elif kind == "array":
                keys.add("items")
                _require("items" in node)
                children = [node["items"]]
                descended = True
            else:
                keys.add("enum")
            if kind in _BOUNDS:
                lo, hi, low, high = _BOUNDS[kind]
                keys.update((lo, hi))
                a, b = node.get(lo, low), node.get(hi, high)
                self.charge(3)
                _require(type(a) is int and type(b) is int and low <= a <= b <= high)
                if kind == "array":
                    needed = int(a > 0)
            if kind == "string":
                keys.add("pattern")
                if "pattern" in node:
                    pattern = node["pattern"]
                    _require(type(pattern) is str and len(pattern) <= 128)
                    self.charge(len(pattern))
                    match = _PATTERN.fullmatch(pattern)
                    _require(match and (match[1] or match[2]))
                    if match[2]:
                        _require(1 <= int(match[3]) <= int(match[4] or match[3]) <= 128)
            self.charge(len(node))
            _require(node.keys() <= keys)
            if "enum" in node:
                self.check_enum(node)
        self.charge()
        self.pending[id(node)] = needed
        for child in children:
            self.charge(2)
            self.parents[id(child)].append(id(node))
            if "$ref" not in node:
                self.visit(child, owner, depth + 1, descended)

    def check_enum(self, node):
        values = node["enum"]
        _require(type(values) is list and 1 <= len(values) <= 128)
        self.enums += len(values)
        _require(self.enums <= 256)
        seen = set()
        constraints = {k: v for k, v in node.items() if k != "enum"}
        for value in values:
            self.charge(4)
            if type(value) is str:
                self.charge(len(value))
            key = (type(value), value)
            _require(type(value) is _TYPES[node["type"]] and key not in seen)
            seen.add(key)
            self.charge()
            _require(_matches(constraints, value))

    def order(self, graph):
        self.charge(len(graph))
        degree = dict.fromkeys(graph, 0)
        for edges in graph.values():
            for target in edges:
                self.charge()
                degree[target] += 1
        ready = deque()
        for vertex, count in degree.items():
            self.charge()
            if not count:
                self.charge()
                ready.append(vertex)
        ordered = []
        while ready:
            self.charge(2)
            vertex = ready.popleft()
            ordered.append(vertex)
            for target in graph[vertex]:
                self.charge(2)
                degree[target] -= 1
                if not degree[target]:
                    self.charge()
                    ready.append(target)
        _require(len(ordered) == len(graph))
        return ordered

    def check_graph(self):
        self.order(self.flat)
        # Iterative Kosaraju. The first search also checks reachability.
        reverse = {v: [] for v in self.graph}
        seen = {""}
        stack = [("", iter(self.graph[""]))]
        finish = []
        while stack:
            self.charge(2)
            vertex, edges = stack[-1]
            target = next(edges, None)
            if target is None:
                finish.append(vertex)
                stack.pop()
                continue
            self.charge(2)
            reverse[target].append(vertex)
            if target not in seen:
                self.charge(2)
                seen.add(target)
                stack.append((target, iter(self.graph[target])))
        _require(len(seen) == len(self.graph))
        components = {}
        sizes = []
        for vertex in reversed(finish):
            self.charge()
            if vertex in components:
                continue
            group = len(sizes)
            sizes.append(0)
            stack = [vertex]
            components[vertex] = group
            while stack:
                self.charge(2)
                current = stack.pop()
                sizes[group] += 1
                for parent in reverse[current]:
                    self.charge(2)
                    if parent not in components:
                        self.charge(2)
                        components[parent] = group
                        stack.append(parent)
        dag = {i: set() for i in range(len(sizes))}
        for vertex, edges in self.graph.items():
            for target in edges:
                self.charge(3)
                if components[vertex] != components[target]:
                    dag[components[vertex]].add(components[target])
        distance = [0] * len(sizes)
        for group in self.order(dag):
            for target in dag[group]:
                self.charge(2)
                distance[target] = max(distance[target], distance[group] + sizes[target])
                _require(distance[target] <= 8)

    def check_termination(self):
        ready = deque()
        for key, count in self.pending.items():
            self.charge()
            if not count:
                self.charge()
                ready.append(key)
        while ready:
            self.charge(2)
            for parent in self.parents[ready.popleft()]:
                self.charge(2)
                if self.pending[parent]:
                    self.pending[parent] -= 1
                    if not self.pending[parent]:
                        self.charge()
                        ready.append(parent)
        _require(not self.pending[id(self.root)])
        _require(all(not self.pending[id(node)] for node in self.defs.values()))


def freeze_schema(options):
    check_options(options)
    budget = _Budget()
    copied = _copy_input(options, budget)
    _SchemaCheck(copied["schema"], budget).check()
    encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"))
    frozen = bytearray()
    for part in encoder.iterencode(copied):
        budget.reserve(len(part))
        data = part.encode("utf8")
        budget.reserve(len(data))
        frozen.extend(data)
    return bytes(frozen)


def validate_instance(schema, value):
    """Match the checked vocabulary, memoizing pairs of schema and data positions."""
    definitions = schema.get("$defs", {})
    memo = {}

    def match(node, item, schema_path, data_path):
        # A repeated scalar can share a Python object across unrelated JSON positions.
        key = (schema_path, data_path)
        if key not in memo:
            if len(memo) >= _LIMIT:
                raise DataLimit
            memo[key] = False
            if "$ref" in node:
                name = node["$ref"].split("/")[-1]
                valid = match(definitions[name], item, ("$defs", name), data_path)
            elif "anyOf" in node:
                valid = any(
                    match(branch, item, schema_path + ("anyOf", index), data_path)
                    for index, branch in enumerate(node["anyOf"])
                )
            elif not _matches(node, item):
                valid = False
            elif node["type"] == "object":
                props = node["properties"]
                valid = item.keys() == props.keys() and all(
                    match(child, item[name], schema_path + ("properties", name), data_path + (name,))
                    for name, child in props.items()
                )
            elif node["type"] == "array":
                item_path = schema_path + ("items",)
                valid = all(
                    match(node["items"], element, item_path, data_path + (index,))
                    for index, element in enumerate(item)
                )
            else:
                valid = True
            memo[key] = valid
        return memo[key]

    return match(schema, value, (), ())
