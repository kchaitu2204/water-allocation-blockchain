import pandas as pd
import numpy as np
from pathlib import Path
import PDV4 as v4


class FairnessAnalyzer:
    def __init__(self, simulation):
        """
        Takes the initialized simulation object after it has run
        to calculate fairness and comparison metrics.
        """
        self.sim = simulation
        self.metrics_df = None
        self.weekly_summary = []

    def calculate_gini(self, allocations):
        """Calculates Gini Coefficient for a list of allocations."""
        if np.sum(allocations) == 0: return 0
        sorted_allocs = np.sort(allocations)
        n = len(allocations)
        index = np.arange(1, n + 1)
        return (np.sum((2 * index - n - 1) * sorted_allocs)) / (n * np.sum(sorted_allocs))

    def calculate_metrics(self):
        """Processes weekly_results to build a fairness report with V4 metrics."""
        detailed_records = []

        for week_num in range(1, 13):
            result = self.sim.weekly_results.get(week_num)
            if not result:
                continue
            
            # Extract allocations for the week
            maxmin_list = np.array(result.maxmin_allocations)
            prop_list = np.array(result.proportional_allocations)
            demands_list = np.array(result.demands)
            
            # Weekly Fairness (Gini)
            gini_maxmin = self.calculate_gini(maxmin_list)
            gini_prop = self.calculate_gini(prop_list)
            theil_val = v4.calculate_theil_index(maxmin_list)
            is_priority_envy_free = v4.check_true_priority_aware_envy_freeness(
                maxmin_list, demands_list, self.sim.agents.priority_scores
            )
            
            # Store weekly summary
            self.weekly_summary.append({
                'Week': week_num,
                'Gini_MaxMin': gini_maxmin,
                'Gini_Proportional': gini_prop,
                'Total_Supply': result.total_supply,
                'V4_Theil': theil_val,
                'V4_Priority_Envy_Free': is_priority_envy_free
            })

            for i in range(self.sim.agents.num_agents):
                agent_name = self.sim.agents.agent_names[i]
                demand = result.demands[i]
                mm_alloc = result.maxmin_allocations[i]
                pr_alloc = result.proportional_allocations[i]
                
                # Satisfaction Ratio
                satisfaction = mm_alloc / demand if demand > 0 else 1.0
                
                # Envy-Free Metric: Would this agent prefer someone else's share?
                # We calculate 'Envy' if another agent got a higher satisfaction ratio
                other_satisfactions = maxmin_list / demands_list
                envy_count = np.sum(other_satisfactions > (satisfaction + 0.01))

                detailed_records.append({
                    'Week': week_num,
                    'Agent': agent_name,
                    'Sector': self.sim.agents.sectors[i],
                    'Priority': self.sim.agents.priority_scores[i],
                    'Demand': round(demand, 2),
                    'Prop_Alloc': round(pr_alloc, 2),
                    'MaxMin_Alloc': round(mm_alloc, 2),
                    'Satisfaction_%': round(satisfaction * 100, 1),
                    'Envy_Count': int(envy_count),
                    'Gini_Week': round(gini_maxmin, 4)
                })

        self.metrics_df = pd.DataFrame(detailed_records)
        return self.metrics_df

    def display_full_table(self):
        """Prints formatted tables and saves to CSV."""
        if self.metrics_df is None:
            self.calculate_metrics()

        # 1. Detailed Agent Table
        print("\n" + "="*110)
        print("AGENT-LEVEL FAIRNESS & ALLOCATION TABLE (GINI & ENVY INCLUDED)")
        print("="*110)
        display_df = self.metrics_df.set_index(['Week', 'Agent'])
        print(display_df.to_string())
        
        # 2. Weekly Fairness Summary
        print("\n" + "="*60)
        print("WEEKLY SYSTEM-WIDE INEQUALITY (GINI COEFFICIENT)")
        print("="*60)
        summary_df = pd.DataFrame(self.weekly_summary)
        print(summary_df.to_string(index=False))

        # Save files
        output_dir = Path('reports')
        output_dir.mkdir(parents=True, exist_ok=True)
        self.metrics_df.to_csv(output_dir / 'fairness_v5_detailed.csv', index=False)
        summary_df.to_csv(output_dir / 'fairness_v5_weekly_gini.csv', index=False)
        
        print("\n" + "="*60)
        print(f"Reports saved to: {output_dir}/")
        print("="*60)

    def run_v4_cross_validation(self, on_chain_debt_manager=None):
        """
        Execute V4 off-chain debt simulation and optionally cross-validate 
        against on-chain DebtNoteManager results.
        
        Args:
            on_chain_debt_manager: Optional DebtNoteManager instance for comparison
            
        Returns:
            V4DebtManager instance with simulation results
        """
        print("\n" + "="*80)
        print("V4 OFF-CHAIN DEBT SIMULATION (Cross-Validation Track)")
        print("="*80)
        
        # Run V4 simulation
        v4_debt_manager = v4.V4DebtManager(self.sim.weekly_results, self.sim.agents)
        v4_debt_manager.run_v4_simulation()
        
        # Cross-validate if on-chain manager provided
        if on_chain_debt_manager is not None:
            self._compare_tracks(on_chain_debt_manager, v4_debt_manager)
        
        return v4_debt_manager

    def _compare_tracks(self, on_chain_mgr, v4_mgr, tolerance=0.01):
        """
        Compare on-chain DebtNoteManager against off-chain V4DebtManager.
        Reports match/mismatch for aggregate metrics.
        """
        print("\n" + "-"*60)
        print("CROSS-VALIDATION: On-Chain vs V4 Off-Chain")
        print("-"*60)
        
        # Get aggregates from both tracks
        on_chain_owed = float(np.sum(on_chain_mgr.agent_debt_owed))
        on_chain_redeemed = float(np.sum(on_chain_mgr.agent_debt_redeemed))
        
        v4_stats = v4_mgr.get_summary_statistics()
        v4_owed = v4_stats['total_owed_m3']
        v4_redeemed = v4_stats['total_redeemed_m3']
        
        # Compare
        owed_diff = abs(on_chain_owed - v4_owed)
        redeemed_diff = abs(on_chain_redeemed - v4_redeemed)
        
        owed_match = owed_diff < tolerance
        redeemed_match = redeemed_diff < tolerance
        
        # Report
        status_owed = "MATCH" if owed_match else f"MISMATCH (diff={owed_diff:.4f})"
        status_redeemed = "MATCH" if redeemed_match else f"MISMATCH (diff={redeemed_diff:.4f})"
        
        print(f"  Debt Issued:   On-chain={on_chain_owed:>10.2f} m3  |  V4={v4_owed:>10.2f} m3  -> {status_owed}")
        print(f"  Debt Redeemed: On-chain={on_chain_redeemed:>10.2f} m3  |  V4={v4_redeemed:>10.2f} m3  -> {status_redeemed}")
        
        if owed_match and redeemed_match:
            print("\n  [OK] VALIDATION PASSED: Both tracks produce consistent results")
        else:
            print("\n  [!] VALIDATION WARNING: Discrepancy detected between tracks")
        
        print("-"*60)
        
        return owed_match and redeemed_match

    def calculate_v4_metrics(self, allocations, demands, priorities):
        """Calculates V4-specific Theil Index and Priority-Aware Envy."""
        # 1. Theil Index (Theil's T)
        x = np.array(allocations, dtype=np.float64)
        if x.sum() == 0: 
            theil = 0.0
        else:
            mean_x = x.mean()
            # Formula: (1/N) * sum( (xi/mean) * ln(xi/mean) )
            # Using absolute values/epsilons to avoid log(0)
            theil = np.mean((x / (mean_x + 1e-10)) * np.log((x / (mean_x + 1e-10)) + 1e-10))
        # 2. Priority-Aware Envy-Freeness
        # True envy exists only if an agent with same/higher priority has higher satisfaction
        n = len(allocations)
        satisfactions = np.array([allocations[i]/demands[i] if demands[i] > 0 else 1.0 for i in range(n)])
        priority_envy_free = True
        
        for i in range(n):
            for j in range(n):
                if i == j: continue
                # If agent j has same or lower priority value than i, but higher satisfaction
                # (Assuming higher priority score number = higher importance)
                if priorities[j] <= priorities[i]:
                    if satisfactions[i] < satisfactions[j] - 0.01:
                        priority_envy_free = False
                        break
        
        return round(theil, 4), priority_envy_free

    def run_v4_fairness_proofs(self, week_num):
        """Executes the 4 Fairness Proofs for a specific week's data."""
        result = self.sim.weekly_results.get(week_num)
        if not result: return

        print(f"\n--- V4 OFFLINE FAIRNESS PROOFS (WEEK {week_num}) ---")
        allocations = np.array(result.maxmin_allocations)
        demands = np.array(result.demands)
        priorities = self.sim.agents.priority_scores
        sectors = self.sim.agents.sectors
        
        # Proof 1: Cross-Priority Justice
        print("[PROOF 1] Avg Satisfaction by Sector:")
        sat = (allocations / demands) * 100
        for s in set(sectors):
            mask = [sec == s for sec in sectors]
            print(f"  - {s}: {np.mean(sat[mask]):.1f}%")
        
        # Proof 2: Worst-Off Protection
        print(f"[PROOF 2] Minimum allocation guaranteed: {np.min(allocations):.2f} m3")


def run_fairness_report(simulation_instance, debt_manager=None):
    """
    Utility function to call from main script.
    
    Args:
        simulation_instance: WaterAllocationSimulation object
        debt_manager: Optional DebtNoteManager for cross-validation
    """
    analyzer = FairnessAnalyzer(simulation_instance)
    analyzer.calculate_metrics()
    analyzer.display_full_table()
    
    # Run V4 with optional cross-validation
    analyzer.run_v4_cross_validation(on_chain_debt_manager=debt_manager)