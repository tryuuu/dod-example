import argparse
import cProfile
import gc
import json
from pathlib import Path
import platform
import pstats
import statistics
import sys
import time
import timeit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import lark

from benchmark_memory import make_expression
import interpreter
import array_interpreter


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--leaves", type=int, default=8192)
    cli.add_argument("--repeats", type=int, default=7)
    cli.add_argument("--iterations", type=int, default=3)
    cli.add_argument("--profile-iterations", type=int, default=3)
    cli.add_argument("--output", default=str(Path(__file__).with_name("ast_profile_results")))
    args = cli.parse_args()
    if min(args.leaves, args.repeats, args.iterations, args.profile_iterations) < 1:
        cli.error("All counts must be positive.")
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    source = make_expression(args.leaves)
    modules = {"object_ast": interpreter, "array_ast": array_interpreter}
    evaluators = {name: module.Interpreter() for name, module in modules.items()}
    operations = {
        name: lambda module=module, evaluator=evaluators[name]: evaluator.evaluate(module.parse(source))
        for name, module in modules.items()
    }
    for _ in range(2):
        for operation in operations.values():
            assert operation() == args.leaves
    timings = {name: [] for name in operations}
    for repeat in range(args.repeats):
        order = ("object_ast", "array_ast") if repeat % 2 == 0 else ("array_ast", "object_ast")
        for name in order:
            gc.collect()
            elapsed = timeit.Timer(operations[name]).timeit(number=args.iterations)
            timings[name].append(elapsed / args.iterations)
        print(f"Timing pair {repeat + 1}/{args.repeats} completed.", flush=True)

    phases = {name: [] for name in modules}
    for repeat in range(args.repeats):
        order = ("object_ast", "array_ast") if repeat % 2 == 0 else ("array_ast", "object_ast")
        for name in order:
            gc.collect()
            gc.disable()
            try:
                start = time.perf_counter()
                ast = modules[name].parse(source)
                parsed = time.perf_counter()
                value = evaluators[name].evaluate(ast)
                evaluated = time.perf_counter()
            finally:
                gc.enable()
            assert value == args.leaves
            phases[name].append({
                "parse_seconds": parsed - start,
                "evaluate_seconds": evaluated - parsed,
            })
            del ast

    profilers = {name: cProfile.Profile() for name in operations}
    for repeat in range(args.profile_iterations):
        order = ("object_ast", "array_ast") if repeat % 2 == 0 else ("array_ast", "object_ast")
        for name in order:
            gc.collect()
            gc.disable()
            try:
                result = profilers[name].runcall(operations[name])
            finally:
                gc.enable()
            assert result == args.leaves

    profiles = {}
    for name, profiler in profilers.items():
        profiler.dump_stats(str(output / f"{name}.prof"))
        with (output / f"{name}.txt").open("w", encoding="utf-8") as stream:
            stats = pstats.Stats(profiler, stream=stream)
            stats.sort_stats("cumulative").print_stats(40)
            stats.sort_stats("tottime").print_stats(40)
        stats = pstats.Stats(profiler)
        functions = [
            {"file": file, "line": line, "function": function,
             "primitive_calls": primitive, "calls": calls,
             "self_seconds": own, "cumulative_seconds": cumulative}
            for (file, line, function), (primitive, calls, own, cumulative, callers)
            in stats.stats.items()
        ]
        profiles[name] = {
            "total_calls": stats.total_calls,
            "total_seconds": stats.total_tt,
            "functions": sorted(functions, key=lambda row: row["cumulative_seconds"], reverse=True),
        }
    report = {
        "python": sys.version,
        "platform": platform.platform(),
        "lark_version": lark.__version__,
        "leaves": args.leaves,
        "nodes": 2 * args.leaves - 1,
        "repeats": args.repeats,
        "iterations_per_sample": args.iterations,
        "profile_iterations": args.profile_iterations,
        "method": "Current interpreter.py (Lark with integrated ASTBuilder and object AST) versus array_interpreter.py (handwritten tokenizer/parser and array AST). This compares complete implementations, not AST layout alone. Input and modules prepared before timing. Two full-input warmups. Alternating order in one process; cyclic GC disabled during measurements. Wall times measured without profiler. Stage timings are separate observations. cProfile times include instrumentation overhead; cumulative times overlap and must not be summed.",
        "timings_seconds": timings,
        "median_seconds": {name: statistics.median(values) for name, values in timings.items()},
        "stage_timings_seconds": phases,
        "profiles": profiles,
    }
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["median_seconds"], indent=2))
    print(f"Profiles saved to {output}")


if __name__ == "__main__":
    main()
