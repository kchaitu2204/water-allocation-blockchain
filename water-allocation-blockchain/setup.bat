@echo off
REM ============================================================================
REM Water Allocation Blockchain - Quick Setup Script (Windows)
REM ============================================================================
REM Run this script by double-clicking or: setup.bat
REM ============================================================================

echo ==============================================
echo Water Allocation Blockchain - Setup (Windows)
echo ==============================================
echo.

REM Step 1: Check Python
echo [1/5] Checking Python installation...
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python not found. Please install Python 3.8+
    echo Download from: https://www.python.org/downloads/
    pause
    exit /b 1
)
python --version
echo [OK] Python found

REM Step 2: Check Node.js
echo.
echo [2/5] Checking Node.js installation...
node --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [WARNING] Node.js not found. Install it for Ganache:
    echo Download from: https://nodejs.org/
) else (
    node --version
    echo [OK] Node.js found
)

REM Step 3: Create virtual environment
echo.
echo [3/5] Setting up Python virtual environment...
if not exist "venv" (
    python -m venv venv
    echo [OK] Virtual environment created
) else (
    echo [INFO] Virtual environment already exists
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Step 4: Install Python dependencies
echo.
echo [4/5] Installing Python dependencies...
pip install --upgrade pip -q
pip install -r requirements.txt
echo [OK] Python dependencies installed

REM Step 5: Initialize Brownie
echo.
echo [5/5] Initializing Brownie project...
if not exist "build" (
    brownie init --force 2>nul
    echo [OK] Brownie initialized
) else (
    echo [INFO] Brownie already initialized
)

REM Install OpenZeppelin
echo Installing OpenZeppelin contracts...
brownie pm install OpenZeppelin/openzeppelin-contracts@4.9.0 2>nul

echo.
echo ==============================================
echo Setup Complete!
echo ==============================================
echo.
echo Next steps:
echo.
echo 1. Start Ganache (in a separate terminal):
echo    ganache --port 8545 --accounts 110 --defaultBalanceEther 1000
echo.
echo 2. Prepare your data file:
echo    - Copy your agents CSV to: data\agents.csv
echo    - Or use sample: copy data\sample_agents.csv data\Test10agentsT2.csv
echo.
echo 3. Run a simulation:
echo    venv\Scripts\activate.bat
echo    brownie run scripts\Testing_All_Weeks_10_Agents_simulation.py --network ganache-local
echo.
echo ==============================================
pause
