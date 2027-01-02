# IPGOpt 0.2.1 · January 2, 2027

ZR and BZR now try a short best-response search on recognized knapsacks with the default response backend. A verified equilibrium can survive a timeout as a welfare incumbent. Check the status before claiming optimality. Pass `seed_equilibrium=False` to disable automatic seeding. See the [solver options](docs/solver-options.md) and [benchmark data](benchmarks/README.md).

Use Python 3.10 or later. Wheels are built for Windows x64, macOS 14 or later on Apple Silicon, and Linux x86-64 with glibc 2.24 or later. It covers pure strategies under independent constraints. Mixed and generalized Nash games are planned separately.

## Build and test

From this directory, use Python 3.10 or newer and a C++17 toolchain.

    python -m pip install build
    python -m build
    python -m pip install dist/*.whl highspy ortools
    ipgopt exact examples/cycle.ipg --seconds 1
    python -I -m unittest discover -s tests -v

Run the tests from the project root so relative example paths resolve. Optional Gurobi tests require a working license. A compatible wheel needs no compiler. Windows x64 builds use MinGW-w64 with Ninja and static runtime linkage. The default MSVC build is unsupported.

## Windows PowerShell source build

Install MinGW-w64 first, with g++ and objdump on PATH.


```powershell
python -m pip install build ninja
$env:CMAKE_GENERATOR = "Ninja"
$env:CXX = (Get-Command g++).Source
$env:CMAKE_ARGS = "-DCMAKE_EXE_LINKER_FLAGS=-static"
python -m build
python -m pip install (Get-Item dist/*.whl).FullName highspy ortools
ipgopt exact examples/cycle.ipg --seconds 1
python -I -m unittest discover -s tests -v
```
