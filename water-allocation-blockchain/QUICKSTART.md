# Quick Start Guide

Get up and running in 5 minutes!

## Prerequisites

Before starting, install:
- **Python 3.8+**: [python.org](https://www.python.org/downloads/)
- **Node.js 16+**: [nodejs.org](https://nodejs.org/)
- **Ganache**: `npm install -g ganache`

## Setup (One-Time)

### Linux/macOS
```bash
# Clone and enter directory
git clone https://github.com/YOUR_USERNAME/water-allocation-blockchain.git
cd water-allocation-blockchain

# Run setup script
chmod +x setup.sh
./setup.sh
```

### Windows
```cmd
git clone https://github.com/YOUR_USERNAME/water-allocation-blockchain.git
cd water-allocation-blockchain
setup.bat
```

## Running Simulations

### Terminal 1: Start Blockchain
```bash
ganache --port 8545 --accounts 110 --defaultBalanceEther 1000
```

### Terminal 2: Run Simulation
```bash
# Activate environment
source venv/bin/activate  # Linux/macOS
# or: venv\Scripts\activate  # Windows

# Copy sample data
cp data/sample_agents.csv data/Test10agentsT2.csv

# Run 10-agent pilot test
brownie run scripts/Testing_All_Weeks_10_Agents_simulation.py --network ganache-local
```

## Expected Output

You should see:
```
================================================================================
WATER ALLOCATION SYSTEM - COMPLETE BLOCKCHAIN INTEGRATION
================================================================================

STEP 1: BLOCKCHAIN SETUP
[OK] Connected to blockchain network: ganache-local
[OK] Admin account: 0x...
[OK] Account balance: 1000.0000 ETH

STEP 2: LOAD AGENT DATA
[OK] Successfully loaded agents.csv

STEP 3: DEPLOY 6 SMART CONTRACTS
[1/6] Deploying WaterToken...
[OK] ✓ ALL 6 CONTRACTS DEPLOYED SUCCESSFULLY
...
```

## What Each Script Does

| Script | Purpose | Agents | Time |
|--------|---------|--------|------|
| `Testing_All_Weeks_10_Agents_simulation.py` | Quick pilot test | 10 | ~2 min |
| `PilotTesting_DebtNote_CmpAndGasStats.py` | Debt notes + gas analysis | 10 | ~3 min |
| `TestingAllWeeksMainSimulation.py` | Full simulation | 100 | ~10 min |

## Troubleshooting

**"Cannot connect to network"**
→ Make sure Ganache is running on port 8545

**"Module not found"**
→ Activate virtual environment: `source venv/bin/activate`

**"Contract compilation failed"**
→ Run: `brownie pm install OpenZeppelin/openzeppelin-contracts@4.9.0`

## Next Steps

1. Replace `data/sample_agents.csv` with your actual data
2. Run the full 100-agent simulation
3. Check `reports/` folder for generated outputs
