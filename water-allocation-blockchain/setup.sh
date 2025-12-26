#!/bin/bash
# ============================================================================
# Water Allocation Blockchain - Quick Setup Script
# ============================================================================
# This script helps you set up the environment for running the simulations
# Run with: chmod +x setup.sh && ./setup.sh
# ============================================================================

set -e  # Exit on any error

echo "=============================================="
echo "Water Allocation Blockchain - Setup"
echo "=============================================="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Step 1: Check Python
echo "[1/5] Checking Python installation..."
if command_exists python3; then
    PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
    echo -e "${GREEN}✓ Python $PYTHON_VERSION found${NC}"
else
    echo -e "${RED}✗ Python 3 not found. Please install Python 3.8+${NC}"
    exit 1
fi

# Step 2: Check Node.js (for Ganache)
echo ""
echo "[2/5] Checking Node.js installation..."
if command_exists node; then
    NODE_VERSION=$(node --version)
    echo -e "${GREEN}✓ Node.js $NODE_VERSION found${NC}"
else
    echo -e "${YELLOW}⚠ Node.js not found. Install it for Ganache:${NC}"
    echo "   https://nodejs.org/"
fi

# Step 3: Create virtual environment
echo ""
echo "[3/5] Setting up Python virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo -e "${GREEN}✓ Virtual environment created${NC}"
else
    echo -e "${YELLOW}⚠ Virtual environment already exists${NC}"
fi

# Activate virtual environment
echo "   Activating virtual environment..."
source venv/bin/activate

# Step 4: Install Python dependencies
echo ""
echo "[4/5] Installing Python dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo -e "${GREEN}✓ Python dependencies installed${NC}"

# Step 5: Initialize Brownie
echo ""
echo "[5/5] Initializing Brownie project..."
if [ ! -d "build" ]; then
    brownie init --force 2>/dev/null || true
    echo -e "${GREEN}✓ Brownie initialized${NC}"
else
    echo -e "${YELLOW}⚠ Brownie already initialized${NC}"
fi

# Install OpenZeppelin
echo "   Installing OpenZeppelin contracts..."
brownie pm install OpenZeppelin/openzeppelin-contracts@4.9.0 2>/dev/null || echo "   (Already installed or skipped)"

echo ""
echo "=============================================="
echo -e "${GREEN}Setup Complete!${NC}"
echo "=============================================="
echo ""
echo "Next steps:"
echo ""
echo "1. Start Ganache (in a separate terminal):"
echo "   ${YELLOW}ganache --port 8545 --accounts 110 --defaultBalanceEther 1000${NC}"
echo ""
echo "2. Prepare your data file:"
echo "   - Copy your agents CSV to: data/agents.csv"
echo "   - Or use sample: cp data/sample_agents.csv data/Test10agentsT2.csv"
echo ""
echo "3. Run a simulation:"
echo "   ${YELLOW}source venv/bin/activate${NC}"
echo "   ${YELLOW}brownie run scripts/Testing_All_Weeks_10_Agents_simulation.py --network ganache-local${NC}"
echo ""
echo "=============================================="
