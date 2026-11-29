import argparse
import gc
import importlib
import json
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import timeit
import tracemalloc


SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))


def make_expression(leaves):
    if leaves == 1:
        return "1"
    left = leaves // 2
    return f"({make_expression(left)}+{make_expression(leaves - left)})"


def measure_process_rss(module_name, leaves):
    source = make_expression(leaves)
    script = str(SRC_DIR / f"{module_name}.py")
    if sys.platform == "darwin":
        command = ["/usr/bin/time", "-l", sys.executable, script, source]
        pattern = r"(\d+)\s+maximum resident set size"
        scale = 1
    else:
        command = ["/usr/bin/time", "-f", "peak_rss_kib=%M", sys.executable, script, source]
        pattern = r"peak_rss_kib=(\d+)"
        scale = 1024
    process = subprocess.run(command, check=True, capture_output=True, text=True)
    assert float(process.stdout.strip()) == leaves
    match = re.search(pattern, process.stderr)
    if match is None:
        raise RuntimeError(f"Missing peak RSS measurement: {process.stderr}")
    return {"source_characters": len(source),
            "process_peak_rss_bytes": int(match.group(1)) * scale}


def measure_time(operation):
    timer = timeit.Timer(operation)
    iterations = 1
    while True:
        gc.collect()
        elapsed = timer.timeit(number=iterations)
        if elapsed >= 0.05:
            return elapsed / iterations
        iterations *= 2


def worker(module_name, leaves, mode):
    if mode == "rss":
        print(json.dumps(measure_process_rss(module_name, leaves)))
        return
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
    if mode == "timing":
        ast = module.parse(source)
        assert interpreter.evaluate(ast) == leaves
        result["parse_seconds"] = measure_time(lambda: module.parse(source))
        result["evaluate_seconds"] = measure_time(lambda: interpreter.evaluate(ast))
        result["total_seconds"] = measure_time(
            lambda: interpreter.evaluate(module.parse(source))
        )
        print(json.dumps(result))
        return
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
    print(json.dumps(result))


def benchmark(sizes, repeats, output):
    script = str(Path(__file__).resolve())
    records = []
    for leaves in sizes:
        for module in ("interpreter", "array_interpreter"):
            samples = []
            for repeat in range(repeats):
                sample = {"repeat": repeat + 1}
                for mode in ("traced", "rss", "timing"):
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
                f"RSS={median['process_peak_rss_bytes'] / 1024 / 1024:6.2f} MiB "
                f"time={median['total_seconds'] * 1000:9.3f} ms",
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
            "warmup": "Parse and evaluate 1+2*3 before traced and timing measurements. No warmup for direct CLI RSS measurements.",
            "ast_retained_bytes": "Tracemalloc delta after parsing and GC, excluding imports and preallocated source.",
            "parse_peak_bytes": "Peak traced allocation during parsing above the same baseline.",
            "evaluate_peak_bytes": "Peak traced allocation during evaluation, including retained AST, above the same baseline.",
            "import_retained_bytes": "Traced retained allocations after import and warmup, before input construction.",
            "process_peak_rss_bytes": "Peak RSS measured by /usr/bin/time when directly launching the interpreter CLI. Includes Python, imports, input, parsing and evaluation; excludes the benchmark harness. No tracing or warmup.",
            "timing": "Separate untraced process; median of process samples. Each timed batch doubles its iteration count until at least 50 ms. Imports and input generation excluded. Cyclic GC disabled by timeit during each batch. Parsing and combined timing include disposal of returned objects.",
            "node_count": "Logical AST nodes: number literals plus binary operations, equal to 2 * leaves - 1 in both implementations. Array implementation has no individual Python node objects.",
        },
        "results": records,
    }
    Path(output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 8, 64, 512, 2048, 8192])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", default=str(Path(__file__).with_name("memory_results.json")))
    parser.add_argument("--worker", choices=["interpreter", "array_interpreter"])
    parser.add_argument("--leaves", type=int, default=128)
    parser.add_argument("--mode", choices=["traced", "rss", "timing"], default="traced")
    args = parser.parse_args()
    if any(size < 1 for size in args.sizes) or args.leaves < 1 or args.repeats < 1:
        parser.error("Sizes, leaves and repeats must be positive.")
    if args.worker:
        worker(args.worker, args.leaves, args.mode)
    else:
        benchmark(args.sizes, args.repeats, args.output)


if __name__ == "__main__":
    main()
