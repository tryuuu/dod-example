import argparse
import gc
import importlib
import json
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import tracemalloc


def make_expression(leaves):
    if leaves == 1:
        return "1"
    left = leaves // 2
    return f"({make_expression(left)}+{make_expression(leaves - left)})"


def rss_bytes():
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value if sys.platform == "darwin" else value * 1024


def worker(module_name, leaves, mode):
    if mode == "traced":
        tracemalloc.start()
    module = importlib.import_module(module_name)
    interpreter = module.Interpreter()
    assert interpreter.evaluate(module.parse("1+2*3")) == 7
    gc.collect()
    result = {}
    if mode == "traced":
        result["import_retained_bytes"] = tracemalloc.get_traced_memory()[0]
    source = make_expression(leaves)
    gc.collect()
    result["source_characters"] = len(source)
    if mode == "traced":
        baseline = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
    ast = module.parse(source)
    gc.collect()
    if mode == "traced":
        current, peak = tracemalloc.get_traced_memory()
        result["ast_retained_bytes"] = current - baseline
        result["parse_peak_bytes"] = peak - baseline
        tracemalloc.reset_peak()
    value = interpreter.evaluate(ast)
    assert value == leaves, (module_name, value, leaves)
    if mode == "traced":
        result["evaluate_peak_bytes"] = tracemalloc.get_traced_memory()[1] - baseline
    else:
        result["process_peak_rss_bytes"] = rss_bytes()
    print(json.dumps(result))


def benchmark(sizes, repeats, output):
    script = str(Path(__file__).resolve())
    records = []
    for leaves in sizes:
        for module in ("interpreter", "array_interpreter"):
            samples = []
            for repeat in range(repeats):
                sample = {"repeat": repeat + 1}
                for mode in ("traced", "rss"):
                    process = subprocess.run(
                        [sys.executable, script, "--worker", module,
                         "--leaves", str(leaves), "--mode", mode],
                        check=True, capture_output=True, text=True,
                    )
                    sample.update(json.loads(process.stdout))
                samples.append(sample)
            median = {
                key: statistics.median(sample[key] for sample in samples)
                for key in samples[0] if key != "repeat"
            }
            records.append({"module": module, "leaves": leaves,
                            "nodes": 2 * leaves - 1,
                            "median": median, "samples": samples})
            print(
                f"{module:18} leaves={leaves:6} "
                f"AST={median['ast_retained_bytes'] / 1024:9.1f} KiB "
                f"parse peak={median['parse_peak_bytes'] / 1024:9.1f} KiB "
                f"RSS={median['process_peak_rss_bytes'] / 1024 / 1024:6.2f} MiB",
                flush=True,
            )
    report = {
        "python": sys.version,
        "executable": sys.executable,
        "platform": platform.platform(),
        "lark_version": importlib.import_module("lark").__version__,
        "repeats": repeats,
        "method": {
            "input": "Balanced parenthesized additions of 1; result equals leaf count.",
            "isolation": "Fresh subprocess for every implementation, size, repeat and mode.",
            "warmup": "Parse and evaluate 1+2*3 before measurement.",
            "ast_retained_bytes": "Tracemalloc delta after parsing and GC, excluding imports and preallocated source.",
            "parse_peak_bytes": "Peak traced allocation during parsing above the same baseline.",
            "evaluate_peak_bytes": "Peak traced allocation during evaluation, including retained AST, above the same baseline.",
            "import_retained_bytes": "Traced retained allocations after import and warmup, before input construction.",
            "process_peak_rss_bytes": "Process high-water RSS from a separate run with tracemalloc disabled; includes startup, imports, input, parsing and evaluation.",
        },
        "results": records,
    }
    Path(output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 4, 16, 128, 1024, 8192])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", default="memory_results.json")
    parser.add_argument("--worker", choices=["interpreter", "array_interpreter"])
    parser.add_argument("--leaves", type=int, default=128)
    parser.add_argument("--mode", choices=["traced", "rss"], default="traced")
    args = parser.parse_args()
    if any(size < 1 for size in args.sizes) or args.leaves < 1 or args.repeats < 1:
        parser.error("Sizes, leaves and repeats must be positive.")
    if args.worker:
        worker(args.worker, args.leaves, args.mode)
    else:
        benchmark(args.sizes, args.repeats, args.output)


if __name__ == "__main__":
    main()
