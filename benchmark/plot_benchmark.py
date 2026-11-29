import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib import font_manager


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=str(Path(__file__).with_name("memory_results.json")))
    parser.add_argument("--output", default=str(Path(__file__).with_name("benchmark_comparison")))
    args = parser.parse_args()
    report = json.loads(Path(args.input).read_text(encoding="utf-8"))
    available_fonts = {font.name for font in font_manager.fontManager.ttflist}
    for name in ("Hiragino Sans", "Noto Sans CJK JP", "IPAexGothic", "Yu Gothic"):
        if name in available_fonts:
            plt.rcParams["font.family"] = name
            break
    else:
        raise RuntimeError("Install a Japanese font such as Noto Sans CJK JP.")
    fig, ax = plt.subplots(figsize=(10, 6), layout="constrained")
    metric = "process_peak_rss_bytes"
    scale = 1 / 1024 ** 2
    styles = [
        ("interpreter", "既存版：Lark＋オブジェクト形式のAST", "#2563eb", "o"),
        ("array_interpreter", "配列版：手書きパーサー＋配列形式のAST", "#ea580c", "s"),
    ]
    for module, label, color, marker in styles:
        rows = sorted(
            (row for row in report["results"] if row["module"] == module),
            key=lambda row: row["nodes"],
        )
        x = [row["nodes"] for row in rows]
        y = [row["median"][metric] * scale for row in rows]
        low = [min(sample[metric] for sample in row["samples"]) * scale for row in rows]
        high = [max(sample[metric] for sample in row["samples"]) * scale for row in rows]
        ax.plot(x, y, color=color, marker=marker, label=label, linewidth=2)
        ax.fill_between(x, low, high, color=color, alpha=0.12)
    ax.set_xscale("log")
    ax.set_ylim(bottom=0)
    ax.set_xlabel("ASTノード数")
    ax.set_ylabel("最大メモリ使用量（MiB）")
    ax.grid(True, which="major", alpha=0.25)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=1, frameon=False)
    python_version = report["python"].split()[0]
    fig.suptitle(
        f"インタプリタのメモリ使用量比較｜Python {python_version}\n"
        f"各条件を別プロセスで{report['repeats']}回測定｜Pythonとライブラリを含む実行中の最大使用量\n"
        "平衡な加算式を使用／線：中央値、帯：最小〜最大値",
        fontsize=13,
    )
    for extension in ("png", "svg"):
        path = f"{args.output}.{extension}"
        fig.savefig(path, dpi=180)
        print(path)
    plt.close(fig)


if __name__ == "__main__":
    main()
