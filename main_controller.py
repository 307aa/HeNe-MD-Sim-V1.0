# file: main_controller.py
# FINAL, PRODUCTION-GRADE, AND TRULY CORRECTED VERSION
# This version uses a master status variable and a try...finally block
# to absolutely guarantee that result.json is always written.

import os
import subprocess
import shutil
import json
import time
from pathlib import Path

import run_workflow as data_generator
import table_generator_hehe
import table_generator_nene
import table_generator_hene
import post_processor

# LAMMPS_EXEC = os.path.expanduser("~/.local/bin/lmp")
LAMMPS_EXEC = "lmp"
MPI_EXEC = "mpirun"

def _write_status(run_dir, message):
    try:
        with open(os.path.join(run_dir, "status.txt"), 'w') as f: f.write(message)
    except Exception as e: print(f"[ERROR] Could not write status file: {e}")

def _check_for_cancel_signal(run_dir: str) -> bool:
    return os.path.exists(os.path.join(run_dir, "CANCEL_REQUEST.txt"))

def run_lammps_simulation(input_script, num_cores):
    run_dir = os.path.dirname(input_script)
    log_filename = os.path.join(run_dir, f"log.{os.path.basename(input_script)}.txt")
    command = [MPI_EXEC, "-np", str(num_cores), LAMMPS_EXEC, "-in", input_script]
    print(f"--- Running Main LAMMPS Simulation: {' '.join(command)} ---")
    
    process = None
    try:
        with open(log_filename, 'w') as log_file:
            process = subprocess.Popen(command, stdout=log_file, stderr=subprocess.STDOUT, text=True)
            while process.poll() is None:
                if _check_for_cancel_signal(run_dir):
                    print("--- CANCEL SIGNAL DETECTED. Terminating LAMMPS process... ---")
                    process.terminate()
                    try: process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        print("--- Process did not terminate, killing it forcefully. ---")
                        process.kill()
                    print("--- LAMMPS process successfully terminated. ---")
                    return "cancelled", log_filename
                time.sleep(1)
        
        if process.returncode == 0: return "success", log_filename
        else: return "failed", log_filename
    except Exception as e:
        print(f"--- Main simulation FAILED with exception. Details: {e} ---")
        if process: process.kill()
        return "failed", log_filename

def clean_data_file(filepath):
    print(f"--- Python: Cleaning data file '{filepath}'...")
    try:
        with open(filepath, 'r') as f: lines = f.readlines()
        ALL_SECTION_KEYWORDS=["Atoms","Velocities","Bonds","Angles","Dihedrals","Impropers","Masses","Pair Coeffs","Bond Coeffs","Angle Coeffs","Dihedral Coeffs","Improper Coeffs"]
        SECTIONS_TO_REMOVE=["Pair Coeffs","Bond Coeffs","Angle Coeffs","Dihedral Coeffs","Improper Coeffs"]
        cleaned_lines=[]; is_in_section_to_remove=False
        for line in lines:
            stripped_line=line.strip(); is_new_section=False
            for keyword in ALL_SECTION_KEYWORDS:
                if stripped_line.startswith(keyword): is_new_section=True; is_in_section_to_remove=keyword in SECTIONS_TO_REMOVE; break
            if not is_in_section_to_remove: cleaned_lines.append(line)
        with open(filepath, 'w') as f: f.writelines(cleaned_lines)
        return True
    except Exception as e: print(f"ERROR: Failed to clean data file '{filepath}'. Details: {e}"); return False

# --- 主工作流控制器 ---
def run_simulation_workflow(all_params):
    print("\n==========================================================")
    print("=== STARTING FULL SIMULATION WORKFLOW ===")
    
    run_dir_name = f"run_T{all_params['temperature_k']:g}K_P{all_params['pressure_mpa']:g}MPa_He{int(all_params['data_params']['he_ratio']*100)}"
    os.makedirs(run_dir_name, exist_ok=True)
    with open(os.path.join(run_dir_name, "run_parameters.json"), 'w') as f: json.dump(all_params, f, indent=4)
    
    workflow_status = "running"
    final_log_file = ""
    
    try:
        while True: 
            if _check_for_cancel_signal(run_dir_name): workflow_status = "cancelled"; break
            _write_status(run_dir_name, "PHASE_1: Generating Data File...")
            data_p = all_params['data_params']
            data_gen_params = {**data_p, "seed": all_params['seed'], "target_temp": all_params['temperature_k'], "target_press_mpa": all_params['pressure_mpa']}
            if not data_generator.main_workflow(data_gen_params, os.path.join(run_dir_name, "mixture.data")):
                workflow_status = "failed"; break
            if not clean_data_file(os.path.join(run_dir_name, "mixture.data")):
                workflow_status = "failed"; break
            
            if _check_for_cancel_signal(run_dir_name): workflow_status = "cancelled"; break
            _write_status(run_dir_name, "PHASE_2: Generating Table Files...")
            T = all_params['temperature_k']; table_params = all_params.get('table_params', {})
            if not (table_generator_hehe.generate_hehe_table(T, os.path.join(run_dir_name, f"table_hehe_T{T:g}.dat"), **table_params.get('hehe', {})) and
                    table_generator_nene.generate_nene_table(T, os.path.join(run_dir_name, f"table_nene_T{T:g}.dat"), **table_params.get('nene', {})) and
                    table_generator_hene.generate_hene_table(T, os.path.join(run_dir_name, f"table_hene_T{T:g}.dat"), **table_params.get('hene', {}))):
                workflow_status = "failed"; break

            if _check_for_cancel_signal(run_dir_name): workflow_status = "cancelled"; break
            _write_status(run_dir_name, "PHASE_3: Running Main Simulation...")
            with open("in.main_simulation.template", 'r') as f: template = f.read()
            sim_run_params = all_params.get('simulation_run', {}); timestep = sim_run_params.get('timestep_fs', 0.5)
            final_template_params = {
                "py_temperature_k": all_params['temperature_k'], "py_pressure_mpa": all_params['pressure_mpa'],"py_seed": all_params['seed'], "py_data_file_path": os.path.join(run_dir_name, "mixture.data"),
                "py_table_file_hehe": os.path.join(run_dir_name, f"table_hehe_T{T:g}.dat"), "py_table_file_nene": os.path.join(run_dir_name, f"table_nene_T{T:g}.dat"), "py_table_file_hene": os.path.join(run_dir_name, f"table_hene_T{T:g}.dat"),
                "py_dump_file_path": os.path.join(run_dir_name, "trajectory.lammpstrj"), "py_table_num_points": table_params.get('hehe', {}).get('num_points', 20000),
                "py_timestep_fs": timestep, "py_thermo_freq_eq": sim_run_params.get('thermo_freq_eq', 5000), "py_thermo_freq_prod": sim_run_params.get('thermo_freq_prod', 1000), "py_dump_freq": sim_run_params.get('dump_freq', 50000),
                "py_final_eq_steps": int(round(sim_run_params.get('eq_time_ns', 1.0) * 1e6 / timestep)), "py_final_prod_steps": int(round(sim_run_params.get('prod_time_ns', 3.0) * 1e6 / timestep))
            }
            filled_in_script = template; final_in_script_path = os.path.join(run_dir_name, "run.in")
            for key, value in final_template_params.items(): filled_in_script = filled_in_script.replace(f"${{{key}}}", str(value))
            with open(final_in_script_path, 'w') as f: f.write(filled_in_script)
            
            # 更新主状态变量
            workflow_status, final_log_file = run_lammps_simulation(final_in_script_path, sim_run_params.get('num_cores', 16))
            break # 正常结束循环
    
    except Exception as e:
        print(f"--- WORKFLOW FAILED with a critical exception: {e} ---")
        workflow_status = "failed"
    
    finally:
        print(f"\n--- Entering finally block with status: {workflow_status.upper()} ---")
        result_to_write = {}
        if workflow_status == "success":
            _write_status(run_dir_name, "PHASE_4: Post-Processing...")
            result_to_write = post_processor.analyze_simulation_log(final_log_file, **all_params.get('post_processing', {}))
            if not result_to_write: result_to_write = {"error": "Post-processing failed or returned no data."}
        elif workflow_status == "cancelled":
            result_to_write = {"status": "cancelled", "error": "计算被用户中止。"}
        else: # "failed" or any other error
            result_to_write = {"status": "failed", "error": "工作流发生严重错误，请检查终端日志。"}

        result_file_path = os.path.join(run_dir_name, "result.json")
        with open(result_file_path, 'w') as f: json.dump(result_to_write, f, indent=4)
        print(f"--- Final result bulletin written to '{result_file_path}' ---")
        print(f"=== WORKFLOW FINISHED with final status: {workflow_status.upper()} ===")
