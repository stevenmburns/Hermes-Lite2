# pa_seq

Cocotb bench for `gateware/rtl/pa_seq.v` (drain first, bias about 2.5 ms after every key-down, 50 ms drain hang).

    source ../../../../Hermes-Lite2/.venv/bin/activate   # or any venv with cocotb + verilator
    make

Checks: bias waits 2.5-2.75 ms after a cold key-down; key-up drops the bias at once and holds
the drain 50 ms; a re-key inside the hang keeps the drain on and the bias still waits; a re-key after the hang
waits again; dropping `pa_ok` (PA disabled, VNA, over temperature) cuts the drain at once.
