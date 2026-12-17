"""Restricted numeric expressions, shared by sheets and extension workers."""
import ast
import math
import operator
import statistics

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: math.pow}
FUNCTIONS = {"abs": abs, "sqrt": math.sqrt, "log": math.log, "log10": math.log10,
             "exp": math.exp, "sin": math.sin, "cos": math.cos}
STATS = {"mean": statistics.fmean, "sd": statistics.stdev, "sum": math.fsum,
         "min": min, "max": max, "median": statistics.median}


def _formula(rows, expression, header, width):
    if not isinstance(expression,str) or not 1 <= len(expression)<=256 or type(header) is not bool:
        raise ValueError("公式格式无效。")
    if not expression.isascii() or "#" in expression or "\n" in expression:
        raise ValueError("请使用单行英文公式及 C1、C2 等列引用。")
    try:
        tree = ast.parse(expression.strip(),mode="eval")
    except (SyntaxError,ValueError):
        raise ValueError("请检查公式语法。") from None
    if sum(1 for _ in ast.walk(tree))>96:
        raise ValueError("公式过于复杂。")
    names = {"C"+str(i+1):i for i in range(width)}
    start = int(header)
    cache = {}

    def compile_node(node):
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            value = float(node.value)
            if math.isfinite(value):
                return lambda row:value
        if isinstance(node,ast.Name) and node.id in names:
            index = names[node.id]
            return lambda row:float(row[index])
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            arg = compile_node(node.operand)
            sign = -1 if isinstance(node.op,ast.USub) else 1
            return lambda row:sign*arg(row)
        if isinstance(node,ast.BinOp) and type(node.op) in OPS:
            left,right = compile_node(node.left),compile_node(node.right)
            op = OPS[type(node.op)]
            return lambda row:op(left(row),right(row))
        if (isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
                and len(node.args)==1 and not node.keywords):
            key,arg = node.func.id,node.args[0]
            fn = compile_node(arg)
            if key in FUNCTIONS:
                return lambda row:FUNCTIONS[key](fn(row))
            if key in STATS and isinstance(arg,ast.Name):
                pair = key,arg.id
                if pair not in cache:
                    try:
                        value = STATS[key](fn(row) for row in rows[start:])
                        if not math.isfinite(value):
                            raise ValueError()
                        cache[pair] = value
                    except (ArithmeticError,ValueError):
                        raise ValueError(f"{key}({arg.id}) 需要足够的有效数值。") from None
                return lambda row:cache[pair]
        raise ValueError("不支持的公式。列引用使用 C1、C2 等，统计函数只接受整列。")

    fn = compile_node(tree.body)
    values = []
    for i in range(start,len(rows)):
        try:
            value = fn(rows[i])
            if not math.isfinite(value):
                raise ValueError()
            values.append(str(value))
        except (ArithmeticError,ValueError):
            raise ValueError(f"第 {i+1} 行计算失败，请检查缺失值、除数和函数定义域。") from None
    return values
