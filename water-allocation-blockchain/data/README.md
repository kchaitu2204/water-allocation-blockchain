# Data Directory

This directory contains agent data for the water allocation simulations.

## Required Files

### For 100-Agent Simulation (`TestingAllWeeksMainSimulation.py`)
- **Filename**: `agents.csv`

### For 10-Agent Pilot Test (`Testing_All_Weeks_10_Agents_simulation.py`)
- **Filename**: `Test10agentsT2.csv`

### For Debt Note Analysis (`PilotTesting_DebtNote_CmpAndGasStats.py`)
- **Filename**: `Test10agentsT2.csv`

## CSV Format Specification

### Required Columns

| Column Name | Data Type | Description | Example |
|-------------|-----------|-------------|---------|
| `name` | string | Unique agent identifier | `Agent_001` |
| `wallet_address` | string | Ethereum address (42 chars) | `0x1234...abcd` |
| `sector` | string | Agent sector type | `domestic`, `agricultural`, `industrial` |
| `priority_score` | integer | Priority level (5-10) | `10` |
| `week_1_demand` | float | Week 1 water demand (m³) | `150.50` |
| `week_2_demand` | float | Week 2 water demand (m³) | `145.25` |
| ... | ... | ... | ... |
| `week_12_demand` | float | Week 12 water demand (m³) | `160.00` |

### Sector Types and Default Priorities

| Sector | Description | Default Priority |
|--------|-------------|-----------------|
| `domestic` | Household/residential use | 10 (Highest) |
| `agricultural` | Farming/irrigation | 8 (Medium-High) |
| `industrial` | Commercial/manufacturing | 5 (Lower) |

### Sample CSV Structure

```csv
name,wallet_address,sector,priority_score,week_1_demand,week_2_demand,week_3_demand,week_4_demand,week_5_demand,week_6_demand,week_7_demand,week_8_demand,week_9_demand,week_10_demand,week_11_demand,week_12_demand
Agent_001,0x1111111111111111111111111111111111111111,domestic,10,150.5,145.2,160.0,155.3,148.7,152.1,158.4,149.6,153.2,157.8,146.5,151.9
Agent_002,0x2222222222222222222222222222222222222222,agricultural,8,500.0,520.3,480.5,510.2,495.7,530.1,505.8,515.4,490.2,525.6,508.3,498.7
Agent_003,0x3333333333333333333333333333333333333333,industrial,5,1200.0,1180.5,1250.3,1195.8,1220.4,1175.2,1240.6,1190.1,1210.5,1185.3,1230.7,1205.9
```

## Generating Wallet Addresses

For testing purposes, you can generate deterministic wallet addresses:

```python
from web3 import Web3

def generate_wallet(index):
    """Generate deterministic wallet address for testing"""
    return Web3.to_checksum_address(f"0x{str(index).zfill(40)}")

# Generate 100 addresses
addresses = [generate_wallet(i) for i in range(1, 101)]
```

## Data Validation

The simulation scripts perform these validations:

1. **Column existence**: All required columns must be present
2. **No NaN values**: Missing demands are replaced with 0.0
3. **Positive demands**: All demand values must be ≥ 0
4. **Valid sectors**: Must be one of: `domestic`, `agricultural`, `industrial`
5. **Valid addresses**: Must be valid Ethereum address format
6. **Agent count**: 100 agents for main simulation, 10 for pilot

## Creating Your Own Data

You can create synthetic data using:

```python
import pandas as pd
import numpy as np

# Parameters
n_agents = 100
n_weeks = 12

# Generate agents
agents = []
for i in range(n_agents):
    sector = np.random.choice(['domestic', 'agricultural', 'industrial'], 
                               p=[0.4, 0.4, 0.2])
    
    # Base demand by sector
    base_demand = {'domestic': 150, 'agricultural': 500, 'industrial': 1200}[sector]
    priority = {'domestic': 10, 'agricultural': 8, 'industrial': 5}[sector]
    
    agent = {
        'name': f'Agent_{i+1:03d}',
        'wallet_address': f'0x{str(i+1).zfill(40)}',
        'sector': sector,
        'priority_score': priority
    }
    
    # Generate weekly demands with variation
    for week in range(1, n_weeks + 1):
        variation = np.random.uniform(0.85, 1.15)
        agent[f'week_{week}_demand'] = round(base_demand * variation, 2)
    
    agents.append(agent)

# Save to CSV
df = pd.DataFrame(agents)
df.to_csv('agents.csv', index=False)
print(f"Generated {len(df)} agents with {n_weeks} weeks of demand data")
```

## Notes

- Keep your actual data files private (they're in `.gitignore`)
- Only commit sample/synthetic data for reproducibility
- The `sample_agents.csv` file contains example data structure
