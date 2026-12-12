#!/usr/bin/env python3
"""Summarize one build: resources after place and route, and timing.

usage: report.py BUILD_DIR [--csv]

Reads Libero's compile resource report and SmartTime's multi-corner reports in
BUILD_DIR/pf_rx/designer/pf_rx_top/. Prints a table, or with --csv one line:
name,4LUT,DFF,uSRAM,LSRAM,Math,clk slack,clk_2x slack,setup,hold.
"""
import os
import re
import sys

KINDS = ["4LUT", "DFF", "uSRAM", "LSRAM", "Math"]


def resources(path):
    used = {}
    with open(path) as f:
        for line in f:
            m = re.match(r"\|\s*(4LUT|DFF|uSRAM|LSRAM|Math)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|", line)
            if m and m.group(1) not in used:
                used[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    return used


def text(path):
    with open(path) as f:
        t = re.sub(r"<[^>]+>", "|", f.read())
    return re.sub(r"\|[\s|]*\|", "|", t)


def slacks(path):
    """Worst setup slack per clock domain, from the summary table."""
    t = text(path)
    s = t[t.find("Summary"):t.find("Input to Output")]
    out = {}
    for m in re.finditer(r"\|([^|]+)\|([\d.]+)\|([\d.]+)\|(-?[\d.]+)\|(\w+)", s):
        out[m.group(1)] = float(m.group(4))
    return out


def flags(path):
    out = {}
    with open(path) as f:
        for line in f:
            k, _, v = line.strip().partition(" ")
            out[k] = v
    return out


def main():
    build = sys.argv[1]
    d = os.path.join(build, "pf_rx", "designer", "pf_rx_top")
    used = resources(os.path.join(d, "pf_rx_top_compile_netlist_resources.rpt"))
    sl = slacks(os.path.join(d, "pf_rx_top_max_timing_multi_corner.xml"))
    fl = flags(os.path.join(d, "pf_rx_top_has_violations"))
    clk = next((v for k, v in sl.items() if k.endswith("OUT0")), None)
    clk2 = next((v for k, v in sl.items() if k.endswith("OUT1")), None)
    setup = fl.get("_max_timing_violations_multi_corner", "?")
    hold = fl.get("_min_timing_violations_multi_corner", "?")
    name = os.path.basename(os.path.normpath(build))
    if "--csv" in sys.argv:
        print(",".join([name] + [str(used.get(k, ("", ""))[0]) for k in KINDS]
                       + [str(clk), str(clk2), setup, hold]))
        return
    print(f"{name}")
    for k in KINDS:
        u, tot = used.get(k, (0, 0))
        print(f"  {k:6s} {u:6d} / {tot:6d}  {100.0 * u / tot if tot else 0:5.1f}%")
    print(f"  worst setup slack: clk (76.8 MHz) {clk} ns, clk_2x (153.6 MHz) {clk2} ns")
    print(f"  setup {setup}, hold {hold} (all corners)")


if __name__ == "__main__":
    main()
