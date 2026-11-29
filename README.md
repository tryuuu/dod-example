# Arithmetic Interpreter

## Setup

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```sh
python src/interpreter.py '1+2*3'
python src/array_interpreter.py '1+2*3'
```

Omit the expression for interactive mode. Enter `exit` or `quit` to stop.

## Benchmark

```sh
pip install -r benchmark/requirements.txt
python benchmark/benchmark_memory.py
python benchmark/plot_benchmark.py
```

## Profile

```sh
python benchmark/profile_interpreter.py
```
