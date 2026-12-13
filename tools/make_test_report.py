"""pytest を走らせ、テストの記録 docs/test_report_ja.md を作る。

使い方：python tools/make_test_report.py
"""

from __future__ import annotations

import datetime as dt
import json
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KINDS = {
    "test_a_calculation.py": "A 関数ごとの計算",
    "test_a2_nta_example.py": "A2 部品の外の数字（国税庁の計算例）",
    "test_b_dataflow.py": "B データの移り方",
    "test_c_balance.py": "C 貸借の一致",
    "test_d_rounding.py": "D 端数",
    "test_e_errors.py": "E 止まること",
    "test_f_scenario.py": "F 場面を通して",
    "test_g_compare_abacus.py": "G ほかの部品と比べる",
    "test_example_invest_app.py": "F 例：投資の意思決定のアプリ",
    "test_h_rate_table.py": "H 税率の表の差し替えと、法令を確かめた時点",
}


def _cell(text: str) -> str:
    return (text or "").replace("|", "｜").replace("\n", " ").strip()


def main() -> int:
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=ROOT)
    results = json.loads((ROOT / "tests" / "_results.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT))
    import bkw_ledger

    counts = Counter(r["outcome"] for r in results)
    lines = [
        "# bkw_ledger テストの記録",
        "",
        f"- 走らせた日時：{dt.datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- Python {platform.python_version()}、bkw_ledger {bkw_ledger.__version__}",
        f"- テストの件数：{len(results)}（" + "・".join(f"{k} {v}" for k, v in counts.items()) + "）",
        "",
        "## 読み方",
        "",
        "- 目的・条件・期待は、テストの関数の説明（docstring）から写したもの。結果は、テストが実際に出した値。",
        "- C（貸借の一致）は、仕訳ごとに貸借を強制する作りから必ず成り立つ一致を見るもので、部品の内部が壊れていないことの確認にとどまる。"
        "計算の正しさは A・A2・B・D・F で見る。",
        "- 「既知の不一致」は、部品の外の数字（国税庁の計算例など）と一致しないことが分かっていて、まだ合わせていないもの。",
        "",
    ]
    by_kind: dict = {}
    for r in results:
        by_kind.setdefault(KINDS.get(r["file"], r["file"]), []).append(r)
    n = 0
    for kind, rows in by_kind.items():
        lines += [f"## {kind}", "", "| 番号 | テストの名前 | 目的 | 条件 | 期待 | 合否 | 結果 |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            n += 1
            lines.append(
                f"| {n} | `{_cell(r['name'])}` | {_cell(r['目的'])} | {_cell(r['条件'])} | {_cell(r['期待'])} | "
                f"{r['outcome']} | {_cell(r['結果'])} |"
            )
        lines.append("")
    out = ROOT / "docs" / "test_report_ja.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {out}（{len(results)} 件）")
    return 0 if counts.get("不合格", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
