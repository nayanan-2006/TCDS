# TCDSL Compiler Playground

A Python implementation of the Traffic Control Domain-Specific Language described in the included project report. It provides a hand-written lexer, recursive-descent parser, AST, semantic analyzer, three-address code, optimizer, stack-machine target generator, virtual machine, Flask API, and responsive browser playground.

## Install

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

```powershell
.\.venv\Scripts\python.exe app.py
```

Open <http://127.0.0.1:5000>.

## Command-line compiler

```powershell
.\.venv\Scripts\python.exe source\tcdsl.py testcases\V2_signal_sequence.tcl
.\.venv\Scripts\python.exe source\tcdsl.py testcases\V7_read_and_comments.tcl --input 12
.\.venv\Scripts\python.exe source\tcdsl.py testcases\V1_constant_timing.tcl --no-run
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The `wait()` instruction is a simulated event only. It does not delay execution or control physical traffic signals.
