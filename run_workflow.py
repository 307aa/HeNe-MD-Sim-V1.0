import subprocess
import os
import random

# 全局变量
LAMMPS_EXEC = os.path.expanduser("~/.local/bin/lmp")
MPI_EXEC = "mpirun"
NP_CORES = "4"

LARGE_CRYSTAL_DATA = "temp_large_crystal.data"
SELECTED_MIXTURE_DATA = "temp_selected_mixture.data"


def run_lammps(template_path, params):
    with open(template_path, 'r') as f:
        template_content = f.read()
    filled_content = template_content
    for key, value in params.items():
        filled_content = filled_content.replace(f"${{{key}}}", str(value))
    filled_in_path = "temp_workflow_in.lammps"
    with open(filled_in_path, 'w') as f:
        f.write(filled_content)
    command = [MPI_EXEC, "-np", NP_CORES, LAMMPS_EXEC, "-in", filled_in_path]
    print(f"--- Running LAMMPS: {' '.join(command)} ---")
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, universal_newlines=True)
        for line in process.stdout:
            print(line, end='')
        process.stdout.close()
        return_code = process.wait()
        if return_code != 0: raise subprocess.CalledProcessError(return_code, command)
    except Exception as e:
        print(f"\nLAMMPS run failed: {e}")
        return False
    finally:
        if os.path.exists(filled_in_path):
            os.remove(filled_in_path)
    return True

def parse_and_rewrite_data_file(input_file, output_file, user_params):
    print(f"--- Python: Parsing '{input_file}' and creating '{output_file}' ---")
    
    # 1. 计算需要保留的原子数和ID 
    n_he_keep = round(user_params["he_ratio"] * user_params["total_atoms"])
    initial_atoms = 2048
    atoms_to_keep_ids = set(random.sample(range(1, initial_atoms + 1), user_params["total_atoms"]))
    he_ids = set(random.sample(list(atoms_to_keep_ids), n_he_keep))

    # 2. 读取原始data文件
    box_bounds = []
    atom_lines = []
    
    current_section = None
    with open(input_file, 'r') as f:
        for line in f:
            stripped_line = line.strip()
            
            if "xlo xhi" in stripped_line: box_bounds.append(line)
            if "ylo yhi" in stripped_line: box_bounds.append(line)
            if "zlo zhi" in stripped_line: box_bounds.append(line)
                
            if "Atoms" in stripped_line:
                current_section = "Atoms"
                continue
            elif stripped_line in ["Velocities", "Bonds", "Angles"]:
                current_section = None
                continue
            
            if current_section == "Atoms" and stripped_line:
                atom_lines.append(stripped_line)

    # 3. 筛选并创建新的原子坐标列表
    new_atoms_data = []
    new_id_map = {}
    
    for line in atom_lines:
        parts = line.split()
        original_id = int(parts[0])
        
        if original_id in atoms_to_keep_ids:
            new_id = len(new_id_map) + 1
            new_id_map[original_id] = new_id
            atom_type = 1 if original_id in he_ids else 2
            new_line = f"{new_id} {atom_type} {parts[2]} {parts[3]} {parts[4]}\n"
            new_atoms_data.append(new_line)

    # 4. [核心修正] 从头开始，精确构建新的data文件内容
    with open(output_file, 'w') as f:
        # --- 文件头 ---
        f.write("LAMMPS data file created by Python script\n\n")
        f.write(f"  {len(new_atoms_data)} atoms\n")
        f.write(f"  2 atom types\n\n")
        
        # --- 盒子尺寸 ---
        for bound_line in box_bounds:
            f.write(bound_line)
        f.write("\n")
        
        # --- Masses 节 ---
        f.write("Masses\n\n")
        f.write("  1 4.002602   # He\n")
        f.write("  2 20.1797    # Ne\n\n")
        
        # --- Atoms 节 ---
        f.write("Atoms # atomic\n\n")
        f.writelines(new_atoms_data)
        
    print(f"--- Python: Successfully created '{output_file}' with a perfect format. ---")

def main_workflow(user_params, final_output_file):
    params_step1 = {"output_file": LARGE_CRYSTAL_DATA}
    if not run_lammps("in.create_crystal.template", params_step1): return False
    parse_and_rewrite_data_file(LARGE_CRYSTAL_DATA, SELECTED_MIXTURE_DATA, user_params)
    params_step3 = {
        "input_data_file": SELECTED_MIXTURE_DATA,
        "output_final_data_file": final_output_file,
        "melt_temp": user_params["melt_temp"],
        "target_temp": user_params["target_temp"],
        "target_press_mpa": user_params["target_press_mpa"],
        "seed": user_params["seed"],
    }
    if not run_lammps("in.melt_and_equilibrate.template", params_step3): return False
    if os.path.exists(LARGE_CRYSTAL_DATA): os.remove(LARGE_CRYSTAL_DATA)
    if os.path.exists(SELECTED_MIXTURE_DATA): os.remove(SELECTED_MIXTURE_DATA)
    print(f"\nWorkflow complete! Final data file '{final_output_file}' is ready.")
    return True

if __name__ == "__main__":
    user_input_params = {
        "he_ratio": 0.98,
        "total_atoms": 1024,
        "melt_temp": 600.0,
        "target_temp": 200.0,
        "target_press_mpa": 5.0,
        "seed": 12345
    }
    main_workflow(user_input_params, "HeNe_final_equilibrated.data")