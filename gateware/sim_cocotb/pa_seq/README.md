# pa_seq

Cocotb bench for `gateware/rtl/pa_seq.v` (drain first, bias about 2 ms later, 50 ms drain hang).

    source ../../../../Hermes-Lite2/.venv/bin/activate   # or any venv with cocotb + verilator
    make

Checks: bias waits 2-2.25 ms after the drain at a cold key-down; key-up drops the bias at once and holds
the drain 50 ms; a re-key inside the hang gets bias immediately with no drain gap; a re-key after the hang
waits again; dropping `pa_ok` (PA disabled, VNA, over temperature) cuts the drain at once.
