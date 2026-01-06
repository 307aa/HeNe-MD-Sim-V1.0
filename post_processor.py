# file: post_processor.py
# Final version of the post-processing module, with its own test block.

import numpy as np
import pandas as pd
from pathlib import Path
import matplotlib.pyplot as plt

# ======================= 1. 核心功能函数 =======================
def _extract_data_from_log(log_path: Path) -> dict:
    in_data_section, header, data_rows = False, [], []
    try:
        with open(log_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if "--- Stage 5: NPT Production ---" in line: in_data_section = True; header = []; continue
                if not in_data_section or not line: continue
                if "Step" in line and "Time" in line and not header: header = line.split(); continue
                if header:
                    if "Loop time" in line: break
                    parts = line.split()
                    if parts and parts[0].replace('.', '', 1).isdigit(): data_rows.append([float(p) for p in parts])
    except Exception as e: print(f"[POST-PROCESS ERROR] Reading or parsing {log_path} failed: {e}"); return {}
    if not header or not data_rows: return {}
    df = pd.DataFrame(data_rows, columns=header)
    required_cols = ["Density"]
    if not all(col in df.columns for col in required_cols): return {}
    return {col: df[col].tolist() for col in required_cols}

def _block_average_analysis(data: list, num_blocks: int) -> tuple:
   
    if not data or len(data) < num_blocks: return np.nan, np.nan, []
    data_array = np.array(data); blocks = np.array_split(data_array, num_blocks)
    block_means = [np.mean(block) for block in blocks if block.size > 0]
    if not block_means: return np.nan, np.nan, []
    total_mean = np.mean(block_means)
    uncertainty = np.std(block_means, ddof=1) / np.sqrt(len(block_means)) if len(block_means) > 1 else np.nan
    return total_mean, uncertainty, block_means

def _plot_block_analysis(block_means: list, total_mean: float, uncertainty: float, output_path: Path):
    if not block_means or np.isnan(total_mean):
        print(f"[PLOT INFO] Insufficient data to generate plot for {output_path.name}."); return
    plt.style.use('seaborn-v0_8-whitegrid'); fig, ax = plt.subplots(figsize=(10, 6))
    block_indices = range(1, len(block_means) + 1)
    ax.plot(block_indices, block_means, 'o-', label='Block Mean Density', color='dodgerblue', markersize=8)
    ax.axhline(total_mean, color='red', linestyle='--', label=f'Total Mean: {total_mean:.8f}')
    if not np.isnan(uncertainty): ax.axhspan(total_mean - uncertainty, total_mean + uncertainty, color='red', alpha=0.2, label=f'Uncertainty (±{uncertainty:.2e})')
    ax.set_xlabel("Block Number", fontsize=12); ax.set_ylabel("Density (g/cm³)", fontsize=12); ax.set_title("Block Average Convergence Analysis", fontsize=14); ax.set_xticks(block_indices); ax.legend(); plt.tight_layout()
    try:
        plt.savefig(output_path, dpi=200); print(f"[PLOT INFO] Convergence plot saved to: {output_path}")
    except Exception as e: print(f"[PLOT ERROR] Failed to save plot {output_path}: {e}")
    plt.close(fig)

# ======================= 2. 核心封装函数 (保持不变) =======================
def analyze_simulation_log(log_filepath: str, **kwargs) -> dict | None:
    skip_fraction = kwargs.get('skip_production_fraction', 0.1)
    calc_uncert = kwargs.get('calculate_uncertainty', True)
    n_blocks = kwargs.get('num_blocks', 10)
    do_plot = kwargs.get('plot_convergence', False)
    
    log_path = Path(log_filepath)
    if not log_path.exists(): print(f"ERROR: Log file not found at '{log_filepath}'"); return None
    print(f"\n--- Post-Processing Log File: {log_path.name} ---")
    
    all_data = _extract_data_from_log(log_path)
    if not all_data or 'Density' not in all_data: print("ERROR: Could not extract density data."); return None
    
    density_data = all_data['Density']
    start_index = int(len(density_data) * skip_fraction)
    analysis_data = density_data[start_index:]
    print(f"INFO: Total points: {len(density_data)}. Skipping first {start_index}. Analyzing {len(analysis_data)} points.")
    if not analysis_data: print("ERROR: No data left for analysis."); return None

    results = {}
    if calc_uncert:
        mean_density, uncertainty, block_means = _block_average_analysis(analysis_data, n_blocks)
        results['mean_density'] = mean_density; results['density_uncertainty'] = uncertainty
    else:
        mean_density = np.mean(analysis_data); block_means = []; uncertainty = None
        results['mean_density'] = mean_density; results['density_uncertainty'] = None

    if do_plot:
        plot_output_path = log_path.parent / f"convergence_plot_{log_path.stem}.png"
        _plot_block_analysis(block_means, mean_density, uncertainty, plot_output_path)
        results['plot_path'] = str(plot_output_path)
    else:
        results['plot_path'] = None
    return results
