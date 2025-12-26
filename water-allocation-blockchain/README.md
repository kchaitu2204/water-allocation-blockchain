# Water Allocation Blockchain System

A blockchain-based water allocation system implementing fair distribution algorithms with smart contracts on Ethereum. This research project demonstrates Max-Min fairness, priority-constrained allocation, and debt resolution mechanisms for water resource management during scarcity periods.

## 📋 Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Running the Simulations](#running-the-simulations)
- [Smart Contracts](#smart-contracts)
- [Data Requirements](#data-requirements)
- [Output Files](#output-files)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## Overview

This system implements a blockchain-based water allocation mechanism that:

1. **Allocates water fairly** using Max-Min fairness algorithms with priority constraints
2. **Issues debt notes** (ERC-721 tokens) when demand exceeds supply
3. **Redeems debt** during surplus periods based on priority ordering
4. **Tracks fairness metrics** including Gini coefficient, Theil index, and envy-freeness
5. **Provides cryptographic proofs** of allocation integrity via ZK verification

## Features

- **Multiple Allocation Algorithms**: Proportional, Max-Min Fairness, Priority-Weighted
- **Smart Contract Integration**: 6 Solidity contracts for on-chain execution
- **Debt Resolution System**: ERC-721 based debt notes with priority redemption
- **Fairness Analysis**: Gini coefficient, Theil index, priority-aware envy-freeness
- **Gas Usage Tracking**: Comprehensive blockchain transaction cost analysis
- **Multi-Week Simulation**: 12-week drought/surplus scenario testing

## Project Structure

```
water-allocation-blockchain/
├── contracts/                    # Solidity smart contracts
│   ├── WaterToken.sol           # ERC-1155 water rights tokens
│   ├── DebtNote.sol             # ERC-721 debt resolution notes
│   ├── WaterDebtToken.sol       # Enhanced debt token with priority
│   ├── SimpleDID.sol            # Decentralized identity registry
│   ├── ZKProofVerifier.sol      # Zero-knowledge proof verification
│   ├── EnhancedAllocationManager.sol  # Core allocation logic
│   └── AuctionManager.sol       # Water rights auction mechanism
├── scripts/                      # Python simulation scripts
│   ├── TestingAllWeeksMainSimulation.py      # Main 100-agent simulation
│   ├── Testing_All_Weeks_10_Agents_simulation.py  # 10-agent test
│   ├── PilotTesting_DebtNote_CmpAndGasStats.py   # Debt note + gas analysis
│   ├── fairness_analyzer.py     # Fairness metrics calculator
│   └── PDV4.py                  # V4 fairness proofs and debt manager
├── data/                         # Agent data (CSV files)
│   └── README.md                # Data format specification
├── reports/                      # Generated reports and figures
│   └── figures/                 # Visualization outputs
├── tests/                        # Unit tests (optional)
├── docs/                         # Additional documentation
├── brownie-config.yaml          # Brownie framework configuration
├── requirements.txt             # Python dependencies
├── .gitignore                   # Git ignore rules
└── README.md                    # This file
```

## Prerequisites

Before running this project, ensure you have:

1. **Python 3.8+** installed
2. **Node.js 16+** (for Ganache)
3. **Git** for version control

### System Requirements

- OS: Windows 10/11, macOS 10.15+, or Ubuntu 20.04+
- RAM: Minimum 8GB (16GB recommended)
- Disk: At least 5GB free space

## Installation

### Step 1: Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/water-allocation-blockchain.git
cd water-allocation-blockchain
```

### Step 2: Create Python Virtual Environment

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate

# On macOS/Linux:
source venv/bin/activate
```

### Step 3: Install Python Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Install Ganache (Local Blockchain)

**Option A: Ganache CLI (Recommended)**
```bash
npm install -g ganache
```

**Option B: Ganache GUI**
Download from: https://trufflesuite.com/ganache/

### Step 5: Initialize Brownie Project

```bash
# Initialize brownie in the project directory
brownie init --force

# Install OpenZeppelin contracts
brownie pm install OpenZeppelin/openzeppelin-contracts@4.9.0
```

### Step 6: Configure Network

The `brownie-config.yaml` file is pre-configured. If you need custom settings:

```yaml
# brownie-config.yaml
networks:
  default: ganache-local
  ganache-local:
    host: http://127.0.0.1:8545
    chainid: 1337
```

## Running the Simulations

### Step 1: Start Ganache

**Terminal 1 - Start local blockchain:**
```bash
# Using Ganache CLI
ganache --port 8545 --accounts 110 --defaultBalanceEther 1000

# Or with deterministic addresses (for reproducibility)
ganache --port 8545 --accounts 110 --defaultBalanceEther 1000 --deterministic
```

### Step 2: Prepare Data Files

Place your agent data CSV files in the `data/` directory:

- `agents.csv` - For 100-agent simulation
- `Test10agentsT2.csv` - For 10-agent pilot testing

See `data/README.md` for required CSV format.

### Step 3: Run Simulations

**Terminal 2 - Run Python scripts:**

```bash
# Option 1: Full 100-agent simulation
brownie run scripts/TestingAllWeeksMainSimulation.py --network ganache-local

# Option 2: 10-agent pilot test (faster)
brownie run scripts/Testing_All_Weeks_10_Agents_simulation.py --network ganache-local

# Option 3: Debt note analysis with gas statistics
brownie run scripts/PilotTesting_DebtNote_CmpAndGasStats.py --network ganache-local
```

### Alternative: Run with Python directly

If you have issues with `brownie run`:
```bash
cd scripts
python TestingAllWeeksMainSimulation.py
```

## Smart Contracts

| Contract | Purpose | Token Standard |
|----------|---------|----------------|
| `WaterToken.sol` | Water rights representation | ERC-1155 |
| `DebtNote.sol` | Debt resolution notes | ERC-721 |
| `WaterDebtToken.sol` | Enhanced debt with priority | ERC-721 |
| `SimpleDID.sol` | Decentralized identity | Custom |
| `ZKProofVerifier.sol` | Allocation proof verification | Custom |
| `EnhancedAllocationManager.sol` | Core allocation logic | Custom |
| `AuctionManager.sol` | Water rights auction | Custom |

### Solidity Version

All contracts use Solidity `^0.8.22` with OpenZeppelin `4.9.0`.

## Data Requirements

### Agent CSV Format

Your `agents.csv` must contain these columns:

| Column | Type | Description |
|--------|------|-------------|
| `name` | string | Agent identifier |
| `wallet_address` | string | Ethereum address (0x...) |
| `sector` | string | `domestic`, `agricultural`, or `industrial` |
| `priority_score` | int | Priority level (5-10) |
| `week_1_demand` to `week_12_demand` | float | Weekly water demand in m³ |

### Sample Data Structure

```csv
name,wallet_address,sector,priority_score,week_1_demand,week_2_demand,...
Agent_001,0x1234...,domestic,10,150.5,145.2,...
Agent_002,0x5678...,agricultural,8,500.0,520.3,...
Agent_003,0x9abc...,industrial,5,1200.0,1180.5,...
```

## Output Files

After running simulations, find outputs in:

```
reports/
├── figures/
│   └── allocation_comparison_*.png    # Visualization charts
├── fairness_v5_detailed.csv           # Agent-level fairness metrics
├── fairness_v5_weekly_gini.csv        # Weekly Gini coefficients
├── water_allocation_results_*.csv     # Full allocation results
└── water_allocation_report_*.txt      # Comprehensive text report
```

## Troubleshooting

### Common Issues

**1. "Network connection failed"**
```bash
# Ensure Ganache is running
ganache --port 8545 --accounts 110
```

**2. "Module not found: brownie"**
```bash
# Reinstall eth-brownie
pip uninstall eth-brownie
pip install eth-brownie
```

**3. "OpenZeppelin contracts not found"**
```bash
brownie pm install OpenZeppelin/openzeppelin-contracts@4.9.0
```

**4. "Gas limit exceeded"**
- Increase gas limit in Ganache: `ganache --gasLimit 30000000`

**5. "Insufficient accounts"**
```bash
# Start Ganache with more accounts
ganache --port 8545 --accounts 150 --defaultBalanceEther 1000
```

### Verification Commands

```bash
# Check Brownie installation
brownie --version

# Check network configuration
brownie networks list

# Test contract compilation
brownie compile

# Check Ganache connection
curl -X POST http://127.0.0.1:8545 -H "Content-Type: application/json" --data '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}'
```

## Research Citation

If you use this code in your research, please cite:

```bibtex
@software{water_allocation_blockchain,
  title = {Blockchain-Based Water Allocation System with Fair Distribution},
  author = {Your Name},
  year = {2024},
  url = {https://github.com/YOUR_USERNAME/water-allocation-blockchain}
}
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Contributing

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## Contact

For questions or issues, please open a GitHub issue or contact [your email].
