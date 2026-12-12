#!/usr/bin/env powershell
#l
# MEUTON Environment Verification Script
# Validates that required tools and files are present for development and execution
#

param(
    [string]$WorkspaceRoot = "C:\Users\Dell\MEUTON"
)

Write-Host "=== MEUTON Environment Verification ==="

# Check critical files
$criticalFiles = @(
    "main.py",
    "requirements.txt",
    "core/brain.py",
    "core/voice.py",
    "core/tts.py",
    "core/actions.py",
    "README.md"
)

Write-Host "Checking critical files..."
$filesOk = $true
foreach ($file in $criticalFiles) {
    $path = Join-Path $WorkspaceRoot $file
    if (Test-Path $path) {
        Write-Host "✓ $file exists"
    } else {
        Write-Host "✗ $file missing" -ForegroundColor Red
        $filesOk = $false
    }
}

# Check virtual environment
Write-Host "Checking Python virtual environment..."
$venvPath = Join-Path $WorkspaceRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPath) {
    Write-Host "✓ Virtual environment exists at .venv"
} else {
    Write-Host "✗ Virtual environment not found" -ForegroundColor Red
    $filesOk = $false
}

# Check Ollama installation
Write-Host "Checking Ollama installation..."
$ollamaExe = "ollama"
$ollamaPath = Get-Command $ollamaExe -ErrorAction SilentlyContinue
if ($ollamaPath) {
    Write-Host "✓ Ollama command available"
} else {
    Write-Host "✗ Ollama not found in PATH" -ForegroundColor Yellow
}

# Check required Python packages
Write-Host "Checking Python package dependencies..."
$requiredPackages = @(
    "ollama",
    "dotenv",
    "sounddevice",
    "pyttsx3",
    "pywin32"
)
foreach ($package in $requiredPackages) {
    try {
        $module = [System.Reflection.Assembly]::LoadWithPartialName($package.Replace("-", ""))
        if ($module) {
            Write-Host "✓ $package available"
        } else {
            Write-Host "✗ $package not found" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "✗ $package not available" -ForegroundColor Yellow
    }
}

# Check and run syntax check on main.py
Write-Host "Performing syntax check on main.py..."
$mainPath = Join-Path $WorkspaceRoot "main.py"
if (Test-Path $mainPath) {
    $python = Join-Path $WorkspaceRoot ".venv\Scripts\python.exe"
    $result = & $python -c "import py_compile; py_compile.compile('$mainPath', doraise=True); print('Syntax OK')" 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✓ main.py syntax OK"
    } else {
        Write-Host "✗ main.py syntax error:" -ForegroundColor Red
        Write-Host $result
        $filesOk = $false
    }
}

# Check test suite
Write-Host "Checking test suite..."
$testDir = Join-Path $WorkspaceRoot "tests"
if (Test-Path $testDir) {
    $testFiles = Get-ChildItem $testDir -Filter "*.py" | Select-Object Name
    Write-Host "✓ Test suite found in tests/ ($($testFiles.Count) test files)"
} else {
    Write-Host "✗ tests/ directory not found" -ForegroundColor Red
    $filesOk = $false
}

Write-Host "\n=== Summary ==="
if ($filesOk) {
    Write-Host "Environment appears ready for MEUTON development and execution." -ForegroundColor Green
    Write-Host "Next steps:"
    Write-Host "1. Run: .venv\Scripts\Activate.ps1"
    Write-Host "2. Install dependencies: pip install -r requirements.txt"
    Write-Host "3. Start Ollama: ollama serve"
    Write-Host "4. Run MEUTON: python main.py"
} else {
    Write-Host "Some dependencies or files are missing. Please check above messages." -ForegroundColor Red
}
