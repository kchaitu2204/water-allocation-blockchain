"""
================================================================================
WATER ALLOCATION SYSTEM - WITH ON-CHAIN DEBT NOTE TRACKING 
+ GAS USAGE ANALYSIS (ADDED)
================================================================================

"""

import time
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from datetime import datetime
import warnings
import hashlib
import json
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

# With this,i can import  custom module without confusion
from fairness_analyzer import run_fairness_report

# Brownie imports
from brownie import (
    WaterToken, 
    DebtNote, 
    WaterDebtToken,  # Uses enhanced debt token
    SimpleDID, 
    ZKProofVerifier, 
    EnhancedAllocationManager, 
    AuctionManager, 
    accounts, 
    web3, 
    network,
    Contract
)

warnings.filterwarnings('ignore')

# ============================================================================
# CONFIGURATION & CONSTANTS
# ============================================================================

@dataclass
class SystemConfig:
    """Centralized configuration for the water allocation system"""
    
    # Paths
    BASE_DIR: Path = Path('.')
    DATA_DIR: Path = field(default_factory=lambda: Path('.') / 'data')
    REPORTS_DIR: Path = field(default_factory=lambda: Path('.') / 'reports')
    FIGURES_DIR: Path = field(default_factory=lambda: Path('.') / 'reports' / 'figures')
    
    # Data files
    AGENTS_CSV: str = 'Test10agentsT2.csv'
    
    # Blockchain settings
    GAS_LIMIT_DEPLOY: int = 3_000_000
    GAS_LIMIT_EXECUTE: int = 12_000_000
    GAS_LIMIT_MINT: int = 500_000
    GAS_LIMIT_REDEEM: int = 300_000
    
    # Debt note settings
    DEBT_NOTE_GRACE_PERIOD: int = 2  # Weeks after issuance before redemption eligible
    MIN_SHORTFALL_THRESHOLD: float = 0.01  # m³ - minimum shortfall to issue debt note
    
    # Water precision (for on-chain storage)
    WATER_PRECISION: int = 1000  # Store as integer with 3 decimal places
    
    # Priority mapping
    PRIORITY_MAP: Dict[str, int] = field(default_factory=lambda: {
        'domestic': 10,      # Highest priority - essential needs
        'agricultural': 8,   # Medium-high - food production
        'industrial': 5      # Lower priority - commercial use
    })
    
    # Weekly supply multipliers (scarcity simulation)
    WEEKLY_SUPPLY_MULTIPLIERS: Dict[int, float] = field(default_factory=lambda: {
        1: 0.75,   
        2: 1.25,   # SURPLUS
        3: 0.75,   
        4: 0.75,   
        5: 0.75,   
        6: 0.75,   
        7: 1.15,   #SURPLUS  
        8: 0.75,   
        9: 0.75,   
        10: 1.00,  
        11: 0.75,  
        12: 0.75   
    })
    
    # Visualization colors
    COLORS: Dict[str, str] = field(default_factory=lambda: {
        'proportional': '#E74C3C',
        'maxmin': '#27AE60',
        'envy_free': '#F39C12',
        'agricultural': '#F39C12',
        'domestic': '#3498DB',
        'industrial': '#9B59B6',
        'auction': '#2C3E50',
        'surplus': '#2ECC71',
        'deficit': '#E74C3C'
    })


# Initializing configuration
CONFIG = SystemConfig()
CONFIG.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
CONFIG.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# ============================================================================
# DATA CLASSES FOR TYPE SAFETY
# ============================================================================

@dataclass
class DebtNoteRecord:
    """Represents a debt note (both on-chain and off-chain state)"""
    note_id: int
    token_id: Optional[int]  # On-chain token ID (None if not minted)
    agent_id: int
    agent_name: str
    agent_address: str
    agent_sector: str
    agent_priority: int
    issued_week: int
    due_week: int
    water_owed_m3: float
    water_owed_scaled: int = field(default=0, init=False)  # Auto-computed
    
    # Off-chain tracking
    redemption_status: str = 'pending'  # pending, partial, redeemed, deferred
    redeemed_week: Optional[int] = None
    redeemed_amount_m3: float = 0.0
    remaining_amount_m3: float = 0.0
    redemption_source: Optional[str] = None
    
    # Timestamps
    issued_timestamp: str = ''
    redeemed_timestamp: Optional[str] = None
    
    # On-chain state
    on_chain_minted: bool = False
    on_chain_redeemed: bool = False
    mint_tx_hash: Optional[str] = None
    redeem_tx_hash: Optional[str] = None

    def __post_init__(self):
        """Auto-compute scaled value and initialize remaining amount"""
        # CRITICAL: To Compute scaled value for on-chain storage
        self.water_owed_scaled = int(self.water_owed_m3 * CONFIG.WATER_PRECISION)
        # For Initializing remaining amount
        self.remaining_amount_m3 = self.water_owed_m3


@dataclass
class WeeklyAllocationResult:
    """Results from weekly allocation computation"""
    week_number: int
    total_demand: float
    total_supply: float
    supply_multiplier: float
    surplus: float  # Positive = surplus, Negative = deficit
    
    demands: np.ndarray = field(default_factory=lambda: np.array([]))
    proportional_allocations: np.ndarray = field(default_factory=lambda: np.array([]))
    maxmin_allocations: np.ndarray = field(default_factory=lambda: np.array([]))
    shortfalls: np.ndarray = field(default_factory=lambda: np.array([]))
    
    @property
    def has_surplus(self) -> bool:
        return self.surplus > CONFIG.MIN_SHORTFALL_THRESHOLD


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def print_header(title: str, char: str = "=", width: int = 100):
    """To Print formatted section header"""
    print(f"\n{char * width}")
    print(f"{title}")
    print(f"{char * width}")


def print_subheader(title: str, char: str = "-", width: int = 80):
    """To Print formatted subsection header"""
    print(f"\n{char * width}")
    print(f"{title}")
    print(f"{char * width}")


def scale_to_chain(value: float) -> int:
    """Scale float value to integer for on-chain storage"""
    return int(value * CONFIG.WATER_PRECISION)


def scale_from_chain(value: int) -> float:
    """Scale integer from chain back to float"""
    return value / CONFIG.WATER_PRECISION


def get_priority_for_sector(sector: str) -> int:
    """To Get priority score for a given sector"""
    return CONFIG.PRIORITY_MAP.get(sector.lower(), 5)


# ============================================================================
# BLOCKCHAIN CONNECTION & CONTRACT DEPLOYMENT
# ============================================================================

class BlockchainManager:
    """Manages blockchain connection and contract deployments"""
    
    def __init__(self):
        self.admin = None
        self.contracts = {}
        self.deploy_gas_used = {}
        
    def connect(self):
        """Connect to blockchain network"""
        print_header("STEP 1: BLOCKCHAIN CONNECTION")
        
        try:
            if network.is_connected():
                print(f"[OK] Already connected to: {network.show_active()}")
            else:
                print("[INFO] Connecting to Ganache...")
                network.connect('ganache-local')
                print(f"[OK] Connected to: {network.show_active()}")
        except Exception as e:
            print(f"[WARNING] Network connection issue: {str(e)}")
            print("Ensure Ganache is running on port 8545")
            raise
            
        self.admin = accounts[0]
        print(f"[OK] Admin account: {self.admin.address}")
        print(f"[OK] Account balance: {self.admin.balance() / 10**18:.4f} ETH")
        
        return self
        
    def deploy_contracts(self):
        """Deploy all smart contracts"""
        print_header("STEP 2: DEPLOY SMART CONTRACTS")
        
        try:
            # 1. WaterToken (ERC-1155)
            print("\n[1/7] Deploying WaterToken...")
            self.contracts['water_token'] = WaterToken.deploy(
                {'from': self.admin, 'gas_limit': CONFIG.GAS_LIMIT_DEPLOY}
            )
            self.deploy_gas_used['WaterToken'] = self.contracts['water_token'].tx.gas_used
            print(f"      [OK] Address: {self.contracts['water_token'].address}")
            
            # 2. DebtNote (ERC-721 - Simple)
            print("[2/7] Deploying DebtNote...")
            self.contracts['debt_note'] = DebtNote.deploy(
                "WaterDebtNote", "WDN",
                {'from': self.admin, 'gas_limit': CONFIG.GAS_LIMIT_DEPLOY}
            )
            self.deploy_gas_used['DebtNote'] = self.contracts['debt_note'].tx.gas_used
            print(f"      [OK] Address: {self.contracts['debt_note'].address}")
            
            # 3. WaterDebtToken (ERC-721 - Enhanced with partial redemption)
            print("[3/7] Deploying WaterDebtToken (Enhanced)...")
            self.contracts['water_debt_token'] = WaterDebtToken.deploy(
                "EnhancedWaterDebt", "EWD",
                {'from': self.admin, 'gas_limit': CONFIG.GAS_LIMIT_DEPLOY}
            )
            self.deploy_gas_used['WaterDebtToken'] = self.contracts['water_debt_token'].tx.gas_used
            print(f"      [OK] Address: {self.contracts['water_debt_token'].address}")
            
            # 4. SimpleDID
            print("[4/7] Deploying SimpleDID...")
            self.contracts['did_registry'] = SimpleDID.deploy(
                {'from': self.admin, 'gas_limit': CONFIG.GAS_LIMIT_DEPLOY}
            )
            self.deploy_gas_used['SimpleDID'] = self.contracts['did_registry'].tx.gas_used
            print(f"      [OK] Address: {self.contracts['did_registry'].address}")
            
            # 5. ZKProofVerifier
            print("[5/7] Deploying ZKProofVerifier...")
            self.contracts['zk_verifier'] = ZKProofVerifier.deploy(
                {'from': self.admin, 'gas_limit': CONFIG.GAS_LIMIT_DEPLOY}
            )
            self.deploy_gas_used['ZKProofVerifier'] = self.contracts['zk_verifier'].tx.gas_used
            print(f"      [OK] Address: {self.contracts['zk_verifier'].address}")
            
            # 6. EnhancedAllocationManager
            print("[6/7] Deploying EnhancedAllocationManager...")
            self.contracts['alloc_manager'] = EnhancedAllocationManager.deploy(
                self.contracts['water_token'].address,
                self.contracts['debt_note'].address,
                self.contracts['did_registry'].address,
                self.contracts['zk_verifier'].address,
                {'from': self.admin, 'gas_limit': CONFIG.GAS_LIMIT_DEPLOY}
            )
            self.deploy_gas_used['EnhancedAllocationManager'] = self.contracts['alloc_manager'].tx.gas_used
            print(f"      [OK] Address: {self.contracts['alloc_manager'].address}")
            
            # 7. AuctionManager
            print("[7/7] Deploying AuctionManager...")
            self.contracts['auction_manager'] = AuctionManager.deploy(
                self.contracts['water_token'].address,
                {'from': self.admin, 'gas_limit': CONFIG.GAS_LIMIT_DEPLOY}
            )
            self.deploy_gas_used['AuctionManager'] = self.contracts['auction_manager'].tx.gas_used
            print(f"      [OK] Address: {self.contracts['auction_manager'].address}")
            
            total_gas = sum(self.deploy_gas_used.values())
            print(f"\n[OK] ✓ ALL 7 CONTRACTS DEPLOYED SUCCESSFULLY")
            print(f"    Total deployment gas: {total_gas:,}")
            
        except Exception as e:
            print(f"\n[ERROR] Deployment failed: {str(e)}")
            import traceback
            traceback.print_exc()
            raise
            
        return self


# ============================================================================
# AGENT DATA MANAGEMENT
# ============================================================================

class AgentDataManager:
    """This Manages agent data loading and validation"""
    
    def __init__(self):
        self.agents_df = None
        self.wallet_addresses = []
        self.sectors = []
        self.agent_names = []
        self.priority_scores = np.array([])
        self.num_agents = 0
        
    def load_agents(self, csv_path: Path) -> 'AgentDataManager':
        """Load and validate agent data from CSV"""
        print_header("STEP 3: LOAD AGENT DATA")
        
        try:
            self.agents_df = pd.read_csv(csv_path)
            print(f"[OK] Loaded {csv_path}")
            print(f"    Total agents: {len(self.agents_df)}")
            
            # Validate required columns
            required_cols = ['name', 'wallet_address', 'sector']
            for col in required_cols:
                assert col in self.agents_df.columns, f"Missing column: {col}"
            
            # Extract core data
            self.wallet_addresses = self.agents_df['wallet_address'].tolist()
            self.sectors = self.agents_df['sector'].tolist()
            self.agent_names = self.agents_df['name'].tolist()
            self.num_agents = len(self.agents_df)
            
            # Load or compute priority scores
            if 'priority_score' in self.agents_df.columns:
                self.priority_scores = self.agents_df['priority_score'].astype(int).values
                print(f"[OK] Priority scores loaded from CSV")
            else:
                self.priority_scores = np.array([
                    get_priority_for_sector(s) for s in self.sectors
                ])
                print(f"[OK] Priority scores computed from sectors")
            
            # Print sector distribution
            sectors_unique = self.agents_df['sector'].unique()
            print(f"\n    Sector distribution:")
            for sector in sorted(sectors_unique):
                count = len(self.agents_df[self.agents_df['sector'] == sector])
                priority = get_priority_for_sector(sector)
                print(f"      - {sector}: {count} users (Priority: {priority})")
                
            print(f"    Priority range: {self.priority_scores.min()} - {self.priority_scores.max()}")
            
        except Exception as e:
            print(f"[ERROR] Failed to load agents: {str(e)}")
            raise
            
        return self
    
    def get_week_demands(self, week_num: int) -> np.ndarray:
        """Get demand values for a specific week"""
        col_name = f'week_{week_num}_demand'
        
        if col_name not in self.agents_df.columns:
            # Fallback to week 6 if specific week not available
            col_name = 'week_6_demand'
            
        demands = self.agents_df[col_name].astype(float).values
        
        # Handle NaN values
        nan_count = np.isnan(demands).sum()
        if nan_count > 0:
            print(f"    [WARNING] Week {week_num}: {nan_count} NaN values replaced with 0")
            demands = np.where(np.isnan(demands), 0.0, demands)
            
        return demands


# ============================================================================
# DID REGISTRATION
# ============================================================================

class DIDManager:
    """For Managing decentralized identity registration"""
    
    def __init__(self, blockchain: BlockchainManager, agents: AgentDataManager):
        self.blockchain = blockchain
        self.agents = agents
        self.registered_count = 0
        self.registration_gas = {}
        
    def register_all_users(self, registration_week: int = 1):
        """Register all agents with DID contract"""
        print_header("STEP 4: REGISTER USERS WITH DID")
        
        did_contract = self.blockchain.contracts['did_registry']
        admin = self.blockchain.admin
        
        for i in range(self.agents.num_agents):
            try:
                priority = self.agents.priority_scores[i]
                sector = self.agents.sectors[i].lower()
                wallet = self.agents.wallet_addresses[i]
                
                tx = did_contract.registerDID(
                    wallet,
                    sector,
                    "IN-TN",  # Jurisdiction
                    registration_week,
                    priority,
                    {'from': admin, 'gas_limit': 300000}
                )
                
                self.registered_count += 1
                self.registration_gas[i] = tx.gas_used
                
                if (i + 1) % 5 == 0:
                    print(f"[OK] Registered {i + 1}/{self.agents.num_agents} users")
                    
            except Exception as e:
                print(f"[WARNING] Failed to register user {i}: {str(e)[:50]}")
        
        avg_gas = np.mean(list(self.registration_gas.values())) if self.registration_gas else 0
        print(f"\n[OK] Successfully registered {self.registered_count}/{self.agents.num_agents} users")
        print(f"     Average registration gas: {avg_gas:.0f}")
        
        return self


# ============================================================================
# ALLOCATION ALGORITHMS
# ============================================================================

class AllocationEngine:
    """For Computing fair water allocations using various algorithms"""
    
    @staticmethod
    def compute_proportional(demands: np.ndarray, total_supply: float) -> np.ndarray:
        """Proportional curtailment allocation"""
        total_demand = demands.sum()
        if total_demand <= 0:
            return np.zeros_like(demands)
        scarcity_factor = total_supply / total_demand
        return demands * min(scarcity_factor, 1.0)
    
    @staticmethod
    def compute_maxmin(demands: np.ndarray, priorities: np.ndarray, 
                       total_supply: float) -> np.ndarray:
        """
        Priority-Constrained Max-Min Fairness (Water-Filling Algorithm)
        
        CRITICAL: Sorts by PRIORITY FIRST (highest=10 first), then by demand.
        Ensures essential needs (Domestic) protected before commercial (Industrial).
        """
        n = len(demands)
        allocations = np.zeros(n, dtype=np.float64)
        remaining_supply = total_supply
        
        # Sort by priority DESCENDING, then demand ASCENDING
        # np.lexsort sorts by last key first, so (demands, -priorities) means:
        # Primary sort: -priorities (descending = highest priority first)
        # Secondary sort: demands (ascending = smaller demands first within same priority)
        indices_sorted = np.lexsort((demands, -priorities))
        
        for i, idx in enumerate(indices_sorted):
            remaining_users = n - i
            if remaining_users <= 0:
                break
                
            fair_share = remaining_supply / remaining_users
            alloc = min(demands[idx], fair_share)
            allocations[idx] = max(alloc, 0)  # Ensure non-negative
            remaining_supply = max(remaining_supply - alloc, 0)
        
        return allocations
    
    @staticmethod
    def calculate_gini(allocations: np.ndarray) -> float:
        """Calculate Gini coefficient (0=equal, 1=unequal)"""
        x = np.sort(np.array(allocations, dtype=np.float64))
        n = len(x)
        if n == 0 or x.sum() == 0:
            return 0.0
        index = np.arange(1, n + 1)
        return (2 * np.sum((index - 1) * x)) / (n * np.sum(x)) - (n - 1) / n


# ============================================================================
# DEBT NOTE MANAGER - WITH GAS TRACKING (ADDED)
# ============================================================================

class DebtNoteManager:
    """
    For Managing debt note lifecycle: issuance, tracking, and redemption.
    
    CRITICAL FEATURES IMPLEMENTED:
    1. Uses issued_week for eligibility (NOT due_week)
    2. Due week = issued_week + GRACE_PERIOD
    3. On-chain minting via WaterDebtToken contract
    4. On-chain redemption with partial support
    5. Priority-based redemption ordering
    6. GAS TRACKING for all on-chain operations (ADDED)
    """
    
    def __init__(self, blockchain: BlockchainManager, agents: AgentDataManager):
        self.blockchain = blockchain
        self.agents = agents
        
        # Debt note registry
        self.all_notes: List[DebtNoteRecord] = []
        self.note_id_counter = 1000
        
        # Tracking arrays (indexed by agent)
        self.agent_debt_owed = np.zeros(agents.num_agents, dtype=np.float64)
        self.agent_debt_redeemed = np.zeros(agents.num_agents, dtype=np.float64)
        self.agent_debt_deferred = np.zeros(agents.num_agents, dtype=np.float64)
        self.agent_notes_count = np.zeros(agents.num_agents, dtype=int)
        
        # Weekly tracking
        self.weekly_summary = {}
        self.weekly_surplus = {}
        
        # On-chain token ID mapping
        self.note_to_token: Dict[int, int] = {}  # note_id -> on-chain token_id
        
        # ========== GAS TRACKING (ADDED) ==========
        self.gas_tracking = {
            'mint_transactions': [],
            'redeem_transactions': [],
            'total_mint_gas': 0,
            'total_redeem_gas': 0,
            'failed_mints': 0,
            'failed_redeems': 0
        }
        
    def issue_debt_note(self, agent_idx: int, shortfall: float, 
                        issued_week: int, mint_on_chain: bool = True) -> Optional[DebtNoteRecord]:
        """
        Issues a debt note for an agent's allocation shortfall.
        
        CRITICAL Feature: due_week = issued_week + GRACE_PERIOD
        """
        if shortfall < CONFIG.MIN_SHORTFALL_THRESHOLD:
            return None
            
        note_id = self.note_id_counter
        self.note_id_counter += 1
        
        # CRITICAL Feature: Due week is issued_week + grace period
        due_week = issued_week + CONFIG.DEBT_NOTE_GRACE_PERIOD
        
        note = DebtNoteRecord(
            note_id=note_id,
            token_id=None,
            agent_id=agent_idx,
            agent_name=self.agents.agent_names[agent_idx],
            agent_address=self.agents.wallet_addresses[agent_idx],
            agent_sector=self.agents.sectors[agent_idx],
            agent_priority=int(self.agents.priority_scores[agent_idx]),
            issued_week=issued_week,
            due_week=due_week,
            water_owed_m3=shortfall,
            issued_timestamp=datetime.now().isoformat()
        )
        
        # Update tracking
        self.all_notes.append(note)
        self.agent_debt_owed[agent_idx] += shortfall
        self.agent_notes_count[agent_idx] += 1
        
        # Mint on-chain if requested
        if mint_on_chain:
            self._mint_on_chain(note)
        
        return note
    
    def _mint_on_chain(self, note: DebtNoteRecord) -> bool:
        """Mint debt note on blockchain using WaterDebtToken contract"""
        try:
            contract = self.blockchain.contracts['water_debt_token']
            admin = self.blockchain.admin
            
            # Convert sector to bytes32
            sector_bytes = web3.keccak(text=note.agent_sector)
            
            tx = contract.mintWithMetadata(
                note.agent_address,
                note.water_owed_scaled,
                note.issued_week,
                note.due_week,
                note.agent_priority,
                sector_bytes,
                {'from': admin, 'gas_limit': CONFIG.GAS_LIMIT_MINT}
            )
            
            # ========== TRACK GAS (ADDED) ==========
            gas_used = tx.gas_used
            self.gas_tracking['mint_transactions'].append({
                'note_id': note.note_id,
                'token_id': None,
                'gas_used': gas_used,
                'agent': note.agent_name,
                'week': note.issued_week
            })
            self.gas_tracking['total_mint_gas'] += gas_used
            
            # Get token ID from event
            if 'DebtMinted' in tx.events:
                token_id = tx.events['DebtMinted']['tokenId']
                note.token_id = token_id
                note.on_chain_minted = True
                note.mint_tx_hash = tx.txid
                self.note_to_token[note.note_id] = token_id
                
                # Update gas tracking with token_id
                self.gas_tracking['mint_transactions'][-1]['token_id'] = token_id
                return True
            else:
                print(f"    [WARNING] No DebtMinted event for note {note.note_id}")
                return False
                
        except Exception as e:
            self.gas_tracking['failed_mints'] += 1
            print(f"    [ERROR] On-chain mint failed for note {note.note_id}: {str(e)[:50]}")
            return False
    
    def redeem_debt_note(self, note: DebtNoteRecord, redemption_amount: float,
                         redemption_week: int, redeem_on_chain: bool = True) -> bool:
        """
        Redeems (fully or partially) a debt note.
        
        CRITICAL: Updates both off-chain tracking AND on-chain state.
        """
        if note.redemption_status in ['redeemed', 'deferred']:
            return False
            
        if redemption_amount < CONFIG.MIN_SHORTFALL_THRESHOLD:
            return False
            
        # Cap at remaining amount
        actual_redemption = min(redemption_amount, note.remaining_amount_m3)
        
        # Determine if full or partial redemption
        is_full = (actual_redemption >= note.remaining_amount_m3 * 0.99)
        
        # Update off-chain state
        note.redeemed_amount_m3 += actual_redemption
        note.remaining_amount_m3 -= actual_redemption
        note.redeemed_week = redemption_week
        note.redemption_status = 'redeemed' if is_full else 'partial'
        note.redeemed_timestamp = datetime.now().isoformat()
        note.redemption_source = f'week_{redemption_week}_surplus'
        
        # Update agent tracking
        self.agent_debt_redeemed[note.agent_id] += actual_redemption
        
        # Redeem on-chain if requested and token exists
        if redeem_on_chain and note.token_id is not None:
            self._redeem_on_chain(note, actual_redemption)
        
        return True
    
    def _redeem_on_chain(self, note: DebtNoteRecord, amount: float) -> bool:
        """For Executing on-chain redemption via WaterDebtToken contract"""
        try:
            contract = self.blockchain.contracts['water_debt_token']
            admin = self.blockchain.admin
            
            amount_scaled = int(amount * CONFIG.WATER_PRECISION)
            
            tx = contract.redeem(
                note.token_id,
                amount_scaled,
                note.agent_address,
                {'from': admin, 'gas_limit': CONFIG.GAS_LIMIT_REDEEM}
            )
            
            # ========== TRACK GAS (ADDED) ==========
            gas_used = tx.gas_used
            self.gas_tracking['redeem_transactions'].append({
                'note_id': note.note_id,
                'token_id': note.token_id,
                'gas_used': gas_used,
                'amount_redeemed': amount,
                'agent': note.agent_name,
                'week': note.redeemed_week,
                'is_full': note.redemption_status == 'redeemed'
            })
            self.gas_tracking['total_redeem_gas'] += gas_used
            
            if 'DebtRedeemed' in tx.events:
                note.on_chain_redeemed = True
                note.redeem_tx_hash = tx.txid
                return True
            else:
                print(f"    [WARNING] No DebtRedeemed event for note {note.note_id}")
                return False
                
        except Exception as e:
            self.gas_tracking['failed_redeems'] += 1
            print(f"    [ERROR] On-chain redeem failed for note {note.note_id}: {str(e)[:50]}")
            return False
    
    def process_weekly_issuance(self, week_num: int, shortfalls: np.ndarray,
                                 mint_on_chain: bool = True) -> int:
        """For Issuing debt notes for all agents with shortfalls in a given week"""
        notes_issued = 0
        total_debt = 0.0
        
        for agent_idx in range(self.agents.num_agents):
            shortfall = shortfalls[agent_idx]
            if shortfall > CONFIG.MIN_SHORTFALL_THRESHOLD:
                note = self.issue_debt_note(
                    agent_idx, shortfall, week_num, mint_on_chain
                )
                if note:
                    notes_issued += 1
                    total_debt += shortfall
        
        # Store weekly summary
        self.weekly_summary[week_num] = {
            'notes_issued': notes_issued,
            'debt_issued': total_debt
        }
        
        return notes_issued
    
    def process_priority_redemption(self, redemption_week: int, 
                                     available_surplus: float,
                                     redeem_on_chain: bool = True) -> Dict:
        """
        Process debt redemption for a surplus week using priority ordering.
        
        CRITICAL :
        1. Checks issued_week < redemption_week (NOT due_week)
        2. Sorts by priority DESCENDING (10 first, 5 last)
        3. Sorts by amount DESCENDING within same priority
        """
        results = {
            'week': redemption_week,
            'initial_surplus': available_surplus,
            'notes_processed': 0,
            'notes_fully_redeemed': 0,
            'notes_partially_redeemed': 0,
            'water_redeemed': 0.0,
            'remaining_surplus': available_surplus
        }
        
        if available_surplus < CONFIG.MIN_SHORTFALL_THRESHOLD:
            return results
        
        # CRITICAL : Get eligible notes - issued BEFORE redemption week
        eligible_notes = [
            note for note in self.all_notes
            if note.redemption_status == 'pending'
            and note.issued_week < redemption_week  # Uses issued_week, NOT due_week
        ]
        
        if not eligible_notes:
            return results
        
        # CRITICAL : Sorts by priority DESCENDING, then amount DESCENDING
        eligible_notes_sorted = sorted(
            eligible_notes,
            key=lambda n: (-n.agent_priority, -n.water_owed_m3)
        )
        
        remaining_surplus = available_surplus
        
        for note in eligible_notes_sorted:
            if remaining_surplus < CONFIG.MIN_SHORTFALL_THRESHOLD:
                break
                
            # Calculate redemption amount
            redemption_amount = min(note.remaining_amount_m3, remaining_surplus)
            
            if redemption_amount < CONFIG.MIN_SHORTFALL_THRESHOLD:
                continue
            
            # Execute redemption
            success = self.redeem_debt_note(
                note, redemption_amount, redemption_week, redeem_on_chain
            )
            
            if success:
                results['notes_processed'] += 1
                results['water_redeemed'] += redemption_amount
                remaining_surplus -= redemption_amount
                
                if note.redemption_status == 'redeemed':
                    results['notes_fully_redeemed'] += 1
                else:
                    results['notes_partially_redeemed'] += 1
        
        results['remaining_surplus'] = remaining_surplus
        return results
    
    def mark_remaining_as_deferred(self):
        """Marks all pending notes as deferred (end of simulation)"""
        for note in self.all_notes:
            if note.redemption_status == 'pending':
                note.redemption_status = 'deferred'
                self.agent_debt_deferred[note.agent_id] += note.remaining_amount_m3
    
    def get_statistics(self) -> Dict:
        """To Get comprehensive debt statistics"""
        total_notes = len(self.all_notes)
        notes_redeemed = sum(1 for n in self.all_notes if n.redemption_status == 'redeemed')
        notes_partial = sum(1 for n in self.all_notes if n.redemption_status == 'partial')
        notes_deferred = sum(1 for n in self.all_notes if n.redemption_status == 'deferred')
        notes_pending = sum(1 for n in self.all_notes if n.redemption_status == 'pending')
        
        total_owed = float(np.sum(self.agent_debt_owed))
        total_redeemed = float(np.sum(self.agent_debt_redeemed))
        total_deferred = float(np.sum(self.agent_debt_deferred))
        
        on_chain_minted = sum(1 for n in self.all_notes if n.on_chain_minted)
        on_chain_redeemed = sum(1 for n in self.all_notes if n.on_chain_redeemed)
        
        return {
            'total_notes': total_notes,
            'notes_redeemed': notes_redeemed,
            'notes_partial': notes_partial,
            'notes_deferred': notes_deferred,
            'notes_pending': notes_pending,
            'notes_settled': notes_redeemed + notes_partial,
            'total_owed_m3': total_owed,
            'total_redeemed_m3': total_redeemed,
            'total_deferred_m3': total_deferred,
            'recovery_rate': (total_redeemed / total_owed * 100) if total_owed > 0 else 0,
            'on_chain_minted': on_chain_minted,
            'on_chain_redeemed': on_chain_redeemed
        }

    # ========== NEW METHOD: GAS STATISTICS (ADDED) ==========
    def get_gas_statistics(self) -> Dict:
        """Get comprehensive gas usage statistics"""
        mint_txns = self.gas_tracking['mint_transactions']
        redeem_txns = self.gas_tracking['redeem_transactions']
        
        # Mint statistics
        mint_gas_list = [t['gas_used'] for t in mint_txns]
        avg_mint_gas = np.mean(mint_gas_list) if mint_gas_list else 0
        min_mint_gas = min(mint_gas_list) if mint_gas_list else 0
        max_mint_gas = max(mint_gas_list) if mint_gas_list else 0
        
        # Redeem statistics
        redeem_gas_list = [t['gas_used'] for t in redeem_txns]
        avg_redeem_gas = np.mean(redeem_gas_list) if redeem_gas_list else 0
        min_redeem_gas = min(redeem_gas_list) if redeem_gas_list else 0
        max_redeem_gas = max(redeem_gas_list) if redeem_gas_list else 0
        
        # Full vs Partial redemption gas
        full_redeem_gas = [t['gas_used'] for t in redeem_txns if t.get('is_full', False)]
        partial_redeem_gas = [t['gas_used'] for t in redeem_txns if not t.get('is_full', True)]
        
        # Total
        total_gas = self.gas_tracking['total_mint_gas'] + self.gas_tracking['total_redeem_gas']
        
        # Estimate cost (assuming 20 gwei gas price)
        gas_price_gwei = 20
        total_cost_eth = (total_gas * gas_price_gwei) / 1e9
        
        return {
            'mint_count': len(mint_txns),
            'redeem_count': len(redeem_txns),
            'failed_mints': self.gas_tracking['failed_mints'],
            'failed_redeems': self.gas_tracking['failed_redeems'],
            'total_mint_gas': self.gas_tracking['total_mint_gas'],
            'avg_mint_gas': int(avg_mint_gas),
            'min_mint_gas': min_mint_gas,
            'max_mint_gas': max_mint_gas,
            'total_redeem_gas': self.gas_tracking['total_redeem_gas'],
            'avg_redeem_gas': int(avg_redeem_gas),
            'min_redeem_gas': min_redeem_gas,
            'max_redeem_gas': max_redeem_gas,
            'avg_full_redeem_gas': int(np.mean(full_redeem_gas)) if full_redeem_gas else 0,
            'avg_partial_redeem_gas': int(np.mean(partial_redeem_gas)) if partial_redeem_gas else 0,
            'total_gas': total_gas,
            'total_transactions': len(mint_txns) + len(redeem_txns),
            'estimated_cost_eth': total_cost_eth
        }


# ============================================================================
# MAIN SIMULATION ORCHESTRATOR
# ============================================================================

class WaterAllocationSimulation:
    """Orchestrates the complete water allocation simulation"""
    
    def __init__(self):
        self.blockchain = BlockchainManager()
        self.agents = AgentDataManager()
        self.did_manager = None
        self.debt_manager = None
        self.allocation_engine = AllocationEngine()
        
        # Results storage
        self.weekly_results: Dict[int, WeeklyAllocationResult] = {}
        self.all_allocations = []
        
    def initialize(self, agents_csv: Path):
        """To Initialize all components"""
        print_header("WATER ALLOCATION SYSTEM - FULLY CORRECTED V5", "=", 100)
        print(f"Analysis Started: {datetime.now()}")
        print(f"\nCRITICAL FIXES APPLIED:")
        print(f"  1. Eligibility check uses issued_week (NOT due_week)")
        print(f"  2. Due week = issued_week + {CONFIG.DEBT_NOTE_GRACE_PERIOD} (grace period)")
        print(f"  3. On-chain minting via WaterDebtToken.mintWithMetadata()")
        print(f"  4. On-chain redemption via WaterDebtToken.redeem()")
        print(f"  5. Priority sorting: 10 (highest) → 5 (lowest)")
        
        # Connect to blockchain and deploy contracts
        self.blockchain.connect().deploy_contracts()
        
        # Load agent data
        self.agents.load_agents(agents_csv)
        
        # Initialize managers
        self.did_manager = DIDManager(self.blockchain, self.agents)
        self.debt_manager = DebtNoteManager(self.blockchain, self.agents)
        
        # Register users
        self.did_manager.register_all_users()
        
        return self
    
    def run_allocation_for_week(self, week_num: int) -> WeeklyAllocationResult:
        """To Compute allocations for a single week"""
        demands = self.agents.get_week_demands(week_num)
        total_demand = demands.sum()
        
        supply_multiplier = CONFIG.WEEKLY_SUPPLY_MULTIPLIERS.get(week_num, 1.0)
        total_supply = total_demand * supply_multiplier
        surplus = total_supply - total_demand
        
        # Compute allocations
        prop_allocs = self.allocation_engine.compute_proportional(demands, total_supply)
        maxmin_allocs = self.allocation_engine.compute_maxmin(
            demands, self.agents.priority_scores, total_supply
        )
        
        # Calculate shortfalls
        shortfalls = np.maximum(demands - maxmin_allocs, 0)
        
        result = WeeklyAllocationResult(
            week_number=week_num,
            total_demand=total_demand,
            total_supply=total_supply,
            supply_multiplier=supply_multiplier,
            surplus=surplus,
            demands=demands,
            proportional_allocations=prop_allocs,
            maxmin_allocations=maxmin_allocs,
            shortfalls=shortfalls
        )
        
        self.weekly_results[week_num] = result
        return result
    
    def run_full_simulation(self, num_weeks: int = 12, mint_on_chain: bool = True):
        """Run complete 12-week simulation with debt issuance and redemption"""
        
        # ==========================================
        # PHASE 1: COMPUTE ALLOCATIONS & ISSUE DEBT
        # ==========================================
        print_header("STEP 5: COMPUTE WEEKLY ALLOCATIONS & ISSUE DEBT NOTES")
        
        print(f"\n{'Week':<6} {'Demand':>12} {'Supply':>12} {'Surplus':>12} {'Status':>10} {'Notes':>8}")
        print("-" * 70)
        
        for week_num in range(1, num_weeks + 1):
            result = self.run_allocation_for_week(week_num)
            
            status = "SURPLUS" if result.has_surplus else "DEFICIT"
            
            # Issue debt notes for shortfalls
            notes_issued = self.debt_manager.process_weekly_issuance(
                week_num, result.shortfalls, mint_on_chain
            )
            
            print(f"{week_num:<6} {result.total_demand:>12.2f} {result.total_supply:>12.2f} "
                  f"{result.surplus:>12.2f} {status:>10} {notes_issued:>8}")
        
        # Store surplus for redemption phase
        for week_num, result in self.weekly_results.items():
            self.debt_manager.weekly_surplus[week_num] = max(result.surplus, 0)
        
        # ==========================================
        # PHASE 2: PRIORITY-BASED DEBT REDEMPTION
        # ==========================================
        print_header("STEP 6: PRIORITY-BASED ON-CHAIN DEBT REDEMPTION")
        
        print(f"\n[ REDEMPTION STRATEGY]")
        print(f"  1. Sorts debt tokens by priority DESCENDING (10=highest first)")
        print(f"  2. Then by amount DESCENDING (largest first within priority)")
        print(f"  3. Eligibility: note.issued_week < redemption_week (FIXED)")
        print(f"  4. Redeem from surplus weeks only")
        print(f"  5. On-chain redemption via WaterDebtToken.redeem()")
        
        surplus_weeks = [w for w, s in self.debt_manager.weekly_surplus.items() 
                         if s > CONFIG.MIN_SHORTFALL_THRESHOLD]
        
        print(f"\n  Surplus weeks available: {surplus_weeks}")
        
        print(f"\n{'Week':<6} {'Surplus':>12} {'Eligible':>10} {'Processed':>10} {'Redeemed':>12} {'Remaining':>12}")
        print("-" * 75)
        
        for week_num in range(1, num_weeks + 1):
            surplus = self.debt_manager.weekly_surplus.get(week_num, 0)
            
            if surplus < CONFIG.MIN_SHORTFALL_THRESHOLD:
                continue
            
            # Count eligible notes BEFORE processing
            eligible_count = len([
                n for n in self.debt_manager.all_notes
                if n.redemption_status == 'pending'
                and n.issued_week < week_num  # FIXED: Use issued_week
            ])
            
            # Process redemption
            results = self.debt_manager.process_priority_redemption(
                week_num, surplus, redeem_on_chain=mint_on_chain
            )
            
            print(f"{week_num:<6} {surplus:>12.2f} {eligible_count:>10} "
                  f"{results['notes_processed']:>10} {results['water_redeemed']:>12.2f} "
                  f"{results['remaining_surplus']:>12.2f}")
        
        # Mark remaining as deferred
        self.debt_manager.mark_remaining_as_deferred()
        
        # ==========================================
        # PHASE 3: PRINT SUMMARY
        # ==========================================
        self._print_summary()
        
        return self
    
    def _print_summary(self):
        """Print comprehensive summary of simulation results"""
        print_header("STEP 7: ON-CHAIN REDEMPTION SUMMARY")
        
        stats = self.debt_manager.get_statistics()
        
        print(f"\n[DEBT NOTE STATISTICS]")
        print(f"{'Metric':<35} {'Count':<12} {'Volume (m³)':<15} {'Rate (%)':<10}")
        print("-" * 75)
        print(f"{'Total Notes Issued':<35} {stats['total_notes']:<12} {stats['total_owed_m3']:<15.2f} {'100.0':<10}")
        print(f"{'Notes Fully Redeemed':<35} {stats['notes_redeemed']:<12} {'-':<15} "
              f"{stats['notes_redeemed']/stats['total_notes']*100 if stats['total_notes'] > 0 else 0:<10.1f}")
        print(f"{'Notes Partially Redeemed':<35} {stats['notes_partial']:<12} {'-':<15} "
              f"{stats['notes_partial']/stats['total_notes']*100 if stats['total_notes'] > 0 else 0:<10.1f}")
        print(f"{'Notes Deferred':<35} {stats['notes_deferred']:<12} {stats['total_deferred_m3']:<15.2f} "
              f"{stats['notes_deferred']/stats['total_notes']*100 if stats['total_notes'] > 0 else 0:<10.1f}")
        
        print(f"\n[ON-CHAIN VERIFICATION]")
        print(f"  Tokens minted on-chain:         {stats['on_chain_minted']}/{stats['total_notes']}")
        print(f"  Redemption txns succeeded:      {stats['on_chain_redeemed']}/{stats['notes_settled']}")
        print(f"  Tokens fully burned:            {stats['notes_redeemed']}")
        print(f"  Tokens partially redeemed:      {stats['notes_partial']}")
        
        outstanding_debt = stats['total_owed_m3'] - stats['total_redeemed_m3']
        print(f"\n[FINANCIAL RECOVERY METRICS]")
        print(f"  Total Debt Owed:      {stats['total_owed_m3']:>12.2f} m³")
        print(f"  Total Redeemed:       {stats['total_redeemed_m3']:>12.2f} m³")
        print(f"  Outstanding Debt:     {outstanding_debt:>12.2f} m³")
        print(f"  Recovery Rate:        {stats['recovery_rate']:>12.1f}%")
        print(f"\n  [Breakdown of Outstanding]")
        print(f"    Fully Deferred:     {stats['total_deferred_m3']:>12.2f} m³  ({stats['notes_deferred']} notes)")
        print(f"    Partial Remaining:  {outstanding_debt - stats['total_deferred_m3']:>12.2f} m³  ({stats['notes_partial']} notes)")
        
        # Verify on-chain state
        self._verify_on_chain_state()
        
        # ========== PRINT GAS SUMMARY (ADDED) ==========
        self._print_gas_summary()
        
    def _verify_on_chain_state(self):
        """To Verify on-chain state matches off-chain tracking"""
        print_header("STEP 8: ON-CHAIN STATE VERIFICATION")
        
        contract = self.blockchain.contracts['water_debt_token']
        
        try:
            metrics = contract.getSystemMetrics()
            
            print(f"\n[ON-CHAIN SYSTEM METRICS]")
            print(f"  Total Debt Issued (on-chain):   {scale_from_chain(metrics[0]):>12.2f} m³")
            print(f"  Total Debt Redeemed (on-chain): {scale_from_chain(metrics[1]):>12.2f} m³")
            print(f"  Pending Debt (on-chain):        {scale_from_chain(metrics[2]):>12.2f} m³")
            print(f"  Redemption Rate (on-chain):     {metrics[3]:>12f}%")
            print(f"  Tokens Minted (on-chain):       {metrics[4]:>12}")
            print(f"  Tokens Redeemed (on-chain):     {metrics[5]:>12}")
            
            # Compare with off-chain
            off_chain_stats = self.debt_manager.get_statistics()
            
            print(f"\n[CONSISTENCY CHECK]")
            on_chain_issued = scale_from_chain(metrics[0])
            off_chain_issued = off_chain_stats['total_owed_m3']
            diff = abs(on_chain_issued - off_chain_issued)
            
            if diff < 1.0:  # Allow 1 m³ tolerance for rounding
                print(f"  ✓ Debt issuance consistent (diff: {diff:.2f} m³)")
            else:
                print(f"  ✗ Debt issuance mismatch: on-chain={on_chain_issued:.2f}, off-chain={off_chain_issued:.2f}")
            
            on_chain_redeemed = scale_from_chain(metrics[1])
            off_chain_redeemed = off_chain_stats['total_redeemed_m3']
            diff = abs(on_chain_redeemed - off_chain_redeemed)
            
            if diff < 1.0:
                print(f"  ✓ Debt redemption consistent (diff: {diff:.2f} m³)")
            else:
                print(f"  ✗ Debt redemption mismatch: on-chain={on_chain_redeemed:.2f}, off-chain={off_chain_redeemed:.2f}")
                
        except Exception as e:
            print(f"  [WARNING] Could not verify on-chain state: {str(e)[:50]}")

    # ========== NEW METHOD: GAS SUMMARY (ADDED) ==========
    def _print_gas_summary(self):
        """Print comprehensive gas usage report"""
        gas_stats = self.debt_manager.get_gas_statistics()
        
        print_header("STEP 9: ON-CHAIN GAS USAGE ANALYSIS")
        
        print(f"\n[TRANSACTION COUNTS]")
        print(f"  Mint transactions:        {gas_stats['mint_count']:>10}")
        print(f"  Redeem transactions:      {gas_stats['redeem_count']:>10}")
        print(f"  Failed mints:             {gas_stats['failed_mints']:>10}")
        print(f"  Failed redeems:           {gas_stats['failed_redeems']:>10}")
        print(f"  Total transactions:       {gas_stats['total_transactions']:>10}")
        
        print(f"\n[MINT GAS STATISTICS]")
        print(f"  Total gas (all mints):    {gas_stats['total_mint_gas']:>10,}")
        print(f"  Average per mint:         {gas_stats['avg_mint_gas']:>10,}")
        print(f"  Min gas (single mint):    {gas_stats['min_mint_gas']:>10,}")
        print(f"  Max gas (single mint):    {gas_stats['max_mint_gas']:>10,}")
        
        print(f"\n[REDEEM GAS STATISTICS]")
        print(f"  Total gas (all redeems):  {gas_stats['total_redeem_gas']:>10,}")
        print(f"  Average per redeem:       {gas_stats['avg_redeem_gas']:>10,}")
        print(f"  Min gas (single redeem):  {gas_stats['min_redeem_gas']:>10,}")
        print(f"  Max gas (single redeem):  {gas_stats['max_redeem_gas']:>10,}")
        
        print(f"\n[FULL vs PARTIAL REDEMPTION]")
        print(f"  Avg gas (full redeem):    {gas_stats['avg_full_redeem_gas']:>10,}  (burns token)")
        print(f"  Avg gas (partial redeem): {gas_stats['avg_partial_redeem_gas']:>10,}  (updates only)")
        
        print(f"\n[TOTAL COST ESTIMATE]")
        print(f"  Total gas used:           {gas_stats['total_gas']:>10,}")
        print(f"  Estimated cost (@20 gwei):{gas_stats['estimated_cost_eth']:>10.6f} ETH")
        
        if gas_stats['total_transactions'] > 0:
            avg_per_txn = gas_stats['total_gas'] / gas_stats['total_transactions']
            print(f"  Avg gas per transaction:  {int(avg_per_txn):>10,}")
	
    def display_allocation_comparison(self):
        """Generates and displays comparison tables for allocation algorithms"""
        print_header("ALLOCATION COMPARISON: MAX-MIN VS PROPORTIONAL")
        
        # 1. Prepare Data for detailed table
        detailed_rows = []
        summary_rows = []
        
        for week_num in range(1, 13):
            result = self.weekly_results.get(week_num)
            if not result:
                continue
                
            # Weekly Summary Data
            summary_rows.append({
                'Week': week_num,
                'Total Demand': result.total_demand,
                'Total Supply': result.total_supply,
                'Prop. Total': np.sum(result.proportional_allocations),
                'Max-Min Total': np.sum(result.maxmin_allocations),
                'Shortfall': np.sum(result.shortfalls)
            })
            
            # Detailed Agent Data
            for i in range(self.agents.num_agents):
                detailed_rows.append({
                    'Week': week_num,
                    'Agent': self.agents.agent_names[i],
                    'Sector': self.agents.sectors[i],
                    'Priority': self.agents.priority_scores[i],
                    'Demand': result.demands[i],
                    'Prop. Alloc': result.proportional_allocations[i],
                    'Max-Min Alloc': result.maxmin_allocations[i],
                    'Difference': result.maxmin_allocations[i] - result.proportional_allocations[i]
                })

        # Convert to DataFrames
        df_summary = pd.DataFrame(summary_rows)
        df_detailed = pd.DataFrame(detailed_rows)
        
        # Display Weekly Summary Table
        print("\n[WEEKLY AGGREGATE COMPARISON]")
        print(df_summary.to_string(index=False, formatters={
            'Total Demand': '{:,.2f}'.format,
            'Total Supply': '{:,.2f}'.format,
            'Prop. Total': '{:,.2f}'.format,
            'Max-Min Total': '{:,.2f}'.format,
            'Shortfall': '{:,.2f}'.format
        }))
        
        # Display Sector Breakdown (Average Allocation)
        print("\n[SECTOR-BASED ALLOCATION EQUITY]")
        sector_comparison = df_detailed.groupby('Sector')[['Prop. Alloc', 'Max-Min Alloc']].mean()
        print(sector_comparison)

        # Optional: Save to CSV for your thesis report
        df_detailed.to_csv(CONFIG.REPORTS_DIR / 'allocation_detailed_comparison.csv', index=False)
        print(f"\n[OK] Detailed allocation table saved to: reports/allocation_detailed_comparison.csv")

    def export_results(self, output_dir: Path = None):
        """Export all results to CSV files"""
        print_header("STEP 10: EXPORT RESULTS")
        
        if output_dir is None:
            output_dir = CONFIG.REPORTS_DIR
        
        timestamp = int(datetime.now().timestamp())
        
        # Export 1: All debt notes
        debt_notes_data = []
        for note in self.debt_manager.all_notes:
            debt_notes_data.append({
                'note_id': note.note_id,
                'token_id': note.token_id,
                'agent_id': note.agent_id,
                'agent_name': note.agent_name,
                'agent_sector': note.agent_sector,
                'agent_priority': note.agent_priority,
                'issued_week': note.issued_week,
                'due_week': note.due_week,
                'water_owed_m3': note.water_owed_m3,
                'redemption_status': note.redemption_status,
                'redeemed_week': note.redeemed_week,
                'redeemed_amount_m3': note.redeemed_amount_m3,
                'remaining_amount_m3': note.remaining_amount_m3,
                'redemption_source': note.redemption_source,
                'on_chain_minted': note.on_chain_minted,
                'on_chain_redeemed': note.on_chain_redeemed,
                'mint_tx_hash': note.mint_tx_hash,
                'redeem_tx_hash': note.redeem_tx_hash
            })
        
        notes_df = pd.DataFrame(debt_notes_data)
        notes_file = output_dir / f'debt_notes_corrected_v5_{timestamp}.csv'
        notes_df.to_csv(notes_file, index=False)
        print(f"  [OK] Exported: {notes_file.name} ({len(notes_df)} records)")
        
        # Export 2: Agent summary
        agent_data = []
        for idx in range(self.agents.num_agents):
            agent_data.append({
                'agent_id': idx,
                'agent_name': self.agents.agent_names[idx],
                'sector': self.agents.sectors[idx],
                'priority': int(self.agents.priority_scores[idx]),
                'total_debt_owed': float(self.debt_manager.agent_debt_owed[idx]),
                'total_debt_redeemed': float(self.debt_manager.agent_debt_redeemed[idx]),
                'total_debt_deferred': float(self.debt_manager.agent_debt_deferred[idx]),
                'notes_issued': int(self.debt_manager.agent_notes_count[idx]),
                'recovery_rate': (float(self.debt_manager.agent_debt_redeemed[idx]) / 
                                  float(self.debt_manager.agent_debt_owed[idx]) * 100
                                  if self.debt_manager.agent_debt_owed[idx] > 0 else 0)
            })
        
        agent_df = pd.DataFrame(agent_data)
        agent_file = output_dir / f'agent_debt_summary_v5_{timestamp}.csv'
        agent_df.to_csv(agent_file, index=False)
        print(f"  [OK] Exported: {agent_file.name} ({len(agent_df)} records)")
        
        # Export 3: Weekly summary
        weekly_data = []
        for week_num in range(1, 13):
            result = self.weekly_results.get(week_num)
            summary = self.debt_manager.weekly_summary.get(week_num, {})
            
            if result:
                weekly_data.append({
                    'week': week_num,
                    'supply_multiplier': result.supply_multiplier,
                    'total_demand': result.total_demand,
                    'total_supply': result.total_supply,
                    'surplus': result.surplus,
                    'has_surplus': result.has_surplus,
                    'notes_issued': summary.get('notes_issued', 0),
                    'debt_issued': summary.get('debt_issued', 0)
                })
        
        weekly_df = pd.DataFrame(weekly_data)
        weekly_file = output_dir / f'weekly_summary_v5_{timestamp}.csv'
        weekly_df.to_csv(weekly_file, index=False)
        print(f"  [OK] Exported: {weekly_file.name} ({len(weekly_df)} records)")
        
        # Export 4: Gas usage summary (ADDED)
        gas_stats = self.debt_manager.get_gas_statistics()
        gas_data = [{
            'metric': key,
            'value': value
        } for key, value in gas_stats.items()]
        
        gas_df = pd.DataFrame(gas_data)
        gas_file = output_dir / f'gas_usage_summary_{timestamp}.csv'
        gas_df.to_csv(gas_file, index=False)
        print(f"  [OK] Exported: {gas_file.name}")
        
        print(f"\n[EXPORT COMPLETE] Total files: 4")
        
        return self


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main():
    """Main entry point"""
    
    # Initialize simulation
    agents_csv = CONFIG.DATA_DIR / CONFIG.AGENTS_CSV
    
    simulation = WaterAllocationSimulation()
    simulation.initialize(agents_csv)
    
    # Run full simulation with on-chain integration
    simulation.run_full_simulation(
        num_weeks=12,
        mint_on_chain=True  # Enable on-chain minting and redemption
    )
    simulation.display_allocation_comparison()
    
    print("\n[ANALYSIS] Generating Fairness and Inequality Metrics...")
    run_fairness_report(simulation, debt_manager=simulation.debt_manager)
    # Export results
    simulation.export_results()
    
    # Final summary
    print_header("✓ SIMULATION COMPLETE", "=", 100)
    
    stats = simulation.debt_manager.get_statistics()
    gas_stats = simulation.debt_manager.get_gas_statistics()
    
    print(f"""
CRITICAL FIXES VERIFIED:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

✓ FIX 1: Eligibility uses issued_week (NOT due_week)
   - Notes eligible when: note.issued_week < redemption_week
   
✓ FIX 2: Due week = issued_week + {CONFIG.DEBT_NOTE_GRACE_PERIOD} (grace period)
   - Proper redemption window calculation
   
✓ FIX 3: On-chain minting via WaterDebtToken.mintWithMetadata()
   - {stats['on_chain_minted']}/{stats['total_notes']} notes minted on-chain
   
✓ FIX 4: On-chain redemption via WaterDebtToken.redeem()
   - {stats['on_chain_redeemed']}/{stats['notes_settled']} notes redeemed on-chain
   
✓ FIX 5: Priority sorting (10=highest first, 5=lowest last)
   - Domestic (P10) → Agricultural (P8) → Industrial (P5)

RESULTS:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   Total Debt Issued:    {stats['total_owed_m3']:>12.2f} m³
   Total Redeemed:       {stats['total_redeemed_m3']:>12.2f} m³
   Recovery Rate:        {stats['recovery_rate']:>12.1f}%
   Notes Processed:      {stats['notes_settled']}/{stats['total_notes']}

GAS USAGE:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   Total Transactions:   {gas_stats['total_transactions']:>12}
   Total Gas Used:       {gas_stats['total_gas']:>12,}
   Est. Cost (@20 gwei): {gas_stats['estimated_cost_eth']:>12.6f} ETH

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Unhoardable River: We cannot code the rain, but we can code the reign of fairness
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
""")


if __name__ == "__main__":
    main()