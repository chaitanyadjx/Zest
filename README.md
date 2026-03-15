# Zest

A compiled programming language powered by **LLVM** via `llvmlite`. Zest compiles `.zest` files to native machine code and JIT-executes them.

## Download & Quick Start (Windows)

1. Go to the [**Releases**](https://github.com/chaitanyadjx/Zest/releases) page and download **`zest.exe`**
2. Open a terminal in the folder where `zest.exe` is saved
3. Run any `.zest` file:

```cmd
zest.exe myprogram.zest
```

> No Python, no dependencies — just the exe and your `.zest` file.

**Or add `zest.exe` to your PATH** so you can use it from anywhere:

```powershell
# In PowerShell (one-time setup)
$env:PATH += ";C:\path\to\zest"
# Or permanently via System Settings → Environment Variables
```

Then from any folder:
```cmd
zest.exe examples\features_test.zest
```

## Project Structure

```
Zest/
├── zest.py              # Entry point: python zest.py <file.zest>
├── zest.spec            # PyInstaller build spec → produces zest.exe
├── compiler/
│   ├── lexer.py         # Tokenizer
│   ├── parser.py        # Recursive-descent parser → AST
│   ├── ast_nodes.py     # AST node dataclasses
│   └── codegen.py       # LLVM IR code generator (llvmlite)
└── examples/
    ├── features_test.zest  # if/else, for loops, typedef, for-in demo
    ├── dict_test.zest      # Dict + import/export + printf demo
    ├── math.zest           # Exported functions
    ├── printf_test.zest    # printf f-string demo
    └── fun.zest            # Basic functions
```

## Usage

```bash
# Run with Python (requires llvmlite)
python zest.py examples/features_test.zest

# Or run the standalone (no Python needed)
.\dist\zest.exe examples/features_test.zest
```

## Building the Executable

```bash
pip install pyinstaller llvmlite
python -m PyInstaller zest.spec --noconfirm
# Output: dist/zest.exe  (~87 MB, self-contained)
```

---

## Language Reference

### Variables & Types

```zest
let x: int32   = 42;
let y: int16   = 100;
let z: int64   = 9999;
let s: signed   int32 = -1;
let u: unsigned int32 = 1;

x = x + 1;    // re-assignment (no let)
```

### Functions

```zest
fun add(a: int32, b: int32) => (int32) {
    return a + b;
}

// main with no return type (void)
fun main() {
    // ...
}
```

### Arithmetic

```zest
let result: int32 = a + b * 2 - c;
```

### print / printf

```zest
print(42);                             // prints integer + newline
printf("Value of a is ${a}");         // f-string, supports ${var}
printf("Sum = ${a}, Count = ${b}");   // multiple interpolations
```

### Dictionaries

```zest
// Default key/value types are int32
let d: dict = { 10: 200, 20: 400 };

// Typed dict
let d: dict<int32, int32> = { 1: 100 };

// Typedef alias
typedef dict<int32, int32> = intdict;
let d: intdict = { 1: 100, 2: 200 };

// Access & assign
let val: int32 = d[10];
d[30] = 600;
```

### Control Flow

```zest
// if / else if / else
if (x == 10) {
    printf("ten");
} else if (x > 10) {
    printf("more than ten");
} else {
    printf("less than ten");
}

// Comparison operators: == != < > <= >=
```

### For Loops

```zest
// C-style: (type var = init, condition, post)
for (int32 i = 0, i < 10, i = i + 1) {
    printf("i = ${i}");
}

// Dict iterator — iterates over keys in insertion order
for (int32 k) in d {
    let v: int32 = d[k];
    printf("key=${k} val=${v}");
}
```

### Import / Export

```zest
// math.zest
export fun double(n: int32) => (int32) {
    return n * 2;
}

// main.zest
import { double } from "math.zest";
let result: int32 = double(21);
```

### Comments

```zest
// This is a single-line comment
```

---

## Dependencies

```bash
pip install llvmlite
```
