"""テストの記録を集める：docstring の 目的・条件・期待 と、record_property("結果", ...) の値と、合否。"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

_RESULTS = []
_FIELDS = ("目的", "条件", "期待")


def _readable(name: str) -> str:
    """pytest が \\uXXXX の形にした日本語の名前を、元の文字に戻す。"""
    try:
        return name.encode("ascii").decode("unicode_escape") if "\\u" in name else name
    except UnicodeError:
        return name


def _parse(doc: str) -> dict:
    out = {k: "" for k in _FIELDS}
    current = None
    for raw in (doc or "").splitlines():
        line = raw.strip()
        m = re.match(r"^(目的|条件|期待)(（[^）]*）)?[：:](.*)$", line)
        if m:
            current = m.group(1)
            note = m.group(2) or ""
            out[current] = (note + m.group(3)).strip()
        elif current and line:
            out[current] += " " + line
    return out


def pytest_runtest_makereport(item, call):
    if call.when != "call" and not (call.when == "setup" and call.excinfo):
        return
    doc = _parse(getattr(item.function, "__doc__", "") or "")
    props = dict(item.user_properties)
    if hasattr(item, "_xfail_seen"):
        return
    xfail = item.get_closest_marker("xfail")
    if call.excinfo is None and xfail is None:
        outcome = "合格"
    elif xfail is not None and call.excinfo is not None and not call.excinfo.errisinstance(__import__("pytest").skip.Exception):
        outcome = "既知の不一致"
        props.setdefault("結果", "")
        props["結果"] += f"（{xfail.kwargs.get('reason', '')}）"
    elif xfail is not None and call.excinfo is None:
        outcome = "不合格"
        props["結果"] = props.get("結果", "") + "（不一致のはずが一致した）"
    elif call.excinfo.errisinstance(__import__("pytest").skip.Exception):
        outcome = "実施せず"
        props.setdefault("結果", str(call.excinfo.value))
    else:
        outcome = "不合格"
        props.setdefault("結果", "")
        props["結果"] += f" 例外：{call.excinfo.typename}: {str(call.excinfo.value)[:300]}"
    _RESULTS.append(
        {
            "nodeid": item.nodeid,
            "file": Path(str(item.fspath)).name,
            "name": _readable(item.name),
            **{k: props.get(k) or doc[k] for k in _FIELDS},
            "outcome": outcome,
            "結果": props.get("結果", ""),
        }
    )


def pytest_sessionfinish(session, exitstatus):
    path = Path(__file__).parent / "_results.json"
    path.write_text(json.dumps(_RESULTS, ensure_ascii=False, indent=1), encoding="utf-8")
