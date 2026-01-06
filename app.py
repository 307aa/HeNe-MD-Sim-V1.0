# file: app.py
# FINAL, PRODUCTION-GRADE VERSION w/ CANCELLATION
# This version adds a "Cancel" button and its corresponding callback logic.

import streamlit as st
import main_controller
import threading
import time
import os
import json
import re

# --- 全局状态与辅助函数 ---
st.set_page_config(page_title="时空胶囊模拟平台", layout="wide")
if 'is_running' not in st.session_state: st.session_state.is_running = False
if 'run_dir' not in st.session_state: st.session_state.run_dir = ""
if 'total_steps' not in st.session_state: st.session_state.total_steps = 0
if 'result_dict' not in st.session_state: st.session_state.result_dict = None

def run_calculation_in_thread(params): main_controller.run_simulation_workflow(params)
def _get_latest_lammps_step(log_file_path: str) -> int:
    latest_step = 0;
    if not os.path.exists(log_file_path): return latest_step
    try:
        with open(log_file_path, 'r', encoding='utf-8') as f:
            for line in f:
                if re.match(r'^\s*\d', line):
                    try: latest_step = int(line.strip().split()[0])
                    except: continue
    except: return latest_step
    return latest_step
def _get_current_status(status_file_path: str) -> str:

    if not os.path.exists(status_file_path): return ""
    try:
        with open(status_file_path, 'r', encoding='utf-8') as f: return f.read().strip()
    except: return ""

# --- 动作处理回调函数 ---
def start_computation_callback(params):
    st.session_state.result_dict = None
    st.session_state.is_running = True
    st.session_state.run_dir = f"run_T{params['temperature_k']:g}K_P{params['pressure_mpa']:g}MPa_He{int(params['data_params']['he_ratio']*100)}"
    for f in ["result.json", "status.txt", "CANCEL_REQUEST.txt"]: # 清理时也包括可能残留的中止信号
        f_path = os.path.join(st.session_state.run_dir, f)
        if os.path.exists(f_path): os.remove(f_path)
    try:
        total_ns = params['simulation_run']['eq_time_ns'] + params['simulation_run']['prod_time_ns']
        st.session_state.total_steps = int(round(total_ns * 1e6 / params['simulation_run']['timestep_fs']))
    except ZeroDivisionError: st.session_state.total_steps = 0
    calc_thread = threading.Thread(target=run_calculation_in_thread, args=(params,))
    calc_thread.start()

# 中止按钮的回调函数
def cancel_computation_callback():
    if st.session_state.run_dir:
        cancel_file = os.path.join(st.session_state.run_dir, "CANCEL_REQUEST.txt")
        try:
            with open(cancel_file, 'w') as f:
                f.write("cancel")
            print(f"--- CANCEL SIGNAL SENT by creating {cancel_file} ---")
        except Exception as e:
            print(f"[ERROR] Could not create cancel signal file: {e}")

# --- 界面渲染 ---
st.title('时空胶囊 - He/Ne 混合气体模拟平台')
col1, col2 = st.columns([1, 1.2])

with col1: # ---左侧参数输入面板 (代码折叠)---
    st.header("⚙️ 模拟参数输入")
    with st.expander("工况设置 (核心参数)", expanded=True):
        p_temperature_k = st.number_input("温度 (K)", value=183.15, disabled=st.session_state.is_running)
        p_pressure_mpa = st.number_input("压力 (MPa)", value=1.0, disabled=st.session_state.is_running)
        p_he_ratio = st.number_input("氦气摩尔分数", min_value=0.0, max_value=1.0, value=0.5, step=0.01, format="%.2f", disabled=st.session_state.is_running)
    with st.expander("Data 文件生成参数"):
        p_total_atoms = st.number_input("总原子数", value=1024, disabled=st.session_state.is_running)
        p_melt_temp = st.number_input("融化温度 (K)", value=600.0, disabled=st.session_state.is_running)
        p_seed = st.number_input("全局随机数种子", value=12345, disabled=st.session_state.is_running)
    with st.expander("Table 势函数参数"):
        tabs = st.tabs(["He-He", "Ne-Ne", "He-Ne"]);
        with tabs[0]: p_hehe_points = st.number_input("插值点数 (He-He)", value=20000, disabled=st.session_state.is_running, key="hehe_p"); p_hehe_rmin = st.number_input("r_min (Å, He-He)", value=1.2, format="%.2f", disabled=st.session_state.is_running, key="hehe_rmin"); p_hehe_rmax = st.number_input("r_max (Å, He-He)", value=20.0, format="%.2f", disabled=st.session_state.is_running, key="hehe_rmax")
        with tabs[1]: p_nene_points = st.number_input("插值点数 (Ne-Ne)", value=20000, disabled=st.session_state.is_running, key="nene_p"); p_nene_rmin = st.number_input("r_min (Å, Ne-Ne)", value=1.2, format="%.2f", disabled=st.session_state.is_running, key="nene_rmin"); p_nene_rmax = st.number_input("r_max (Å, Ne-Ne)", value=20.0, format="%.2f", disabled=st.session_state.is_running, key="nene_rmax")
        with tabs[2]: p_hene_points = st.number_input("插值点数 (He-Ne)", value=20000, disabled=st.session_state.is_running, key="hene_p"); p_hene_rmin = st.number_input("r_min (Å, He-Ne)", value=1.5, format="%.2f", disabled=st.session_state.is_running, key="hene_rmin"); p_hene_rmax = st.number_input("r_max (Å, He-Ne)", value=20.0, format="%.2f", disabled=st.session_state.is_running, key="hene_rmax")
    with st.expander("主模拟运行参数"):
        p_timestep_fs = st.number_input("时间步长 (fs)", value=0.5, format="%.1f", disabled=st.session_state.is_running); p_eq_time_ns = st.number_input("平衡时长 (ns)", value=0.001, format="%.3f", disabled=st.session_state.is_running); p_prod_time_ns = st.number_input("生产时长 (ns)", value=0.02, format="%.2f", disabled=st.session_state.is_running); p_thermo_freq_prod = st.number_input("生产阶段热力学输出频率 (步)", value=500, disabled=st.session_state.is_running); p_num_cores = st.number_input("使用核心数", min_value=1, value=4, step=1, disabled=st.session_state.is_running)
    with st.expander("后处理参数"):
        p_skip_fraction = st.number_input("跳过生产阶段的初始比例", min_value=0.0, max_value=1.0, value=0.2, step=0.1, format="%.2f", disabled=st.session_state.is_running); p_num_blocks = st.number_input("分块平均法的块数", min_value=1, value=5, step=1, disabled=st.session_state.is_running); p_calc_uncert = st.toggle("计算不确定度", value=True, disabled=st.session_state.is_running); p_plot_conv = st.toggle("绘制收敛图", value=True, disabled=st.session_state.is_running)
    
    all_params = {#... (参数组装部分折叠)...
        "temperature_k":p_temperature_k,"pressure_mpa":p_pressure_mpa,"seed":p_seed,"data_params":{"he_ratio":p_he_ratio,"total_atoms":p_total_atoms,"melt_temp":p_melt_temp},"table_params":{"hehe":{"num_points":p_hehe_points,"r_min_angstrom":p_hehe_rmin,"r_max_angstrom":p_hehe_rmax},"nene":{"num_points":p_nene_points,"r_min_angstrom":p_nene_rmin,"r_max_angstrom":p_nene_rmax},"hene":{"num_points":p_hene_points,"r_min_angstrom":p_hene_rmin,"r_max_angstrom":p_hene_rmax}},"simulation_run":{"timestep_fs":p_timestep_fs,"eq_time_ns":p_eq_time_ns,"prod_time_ns":p_prod_time_ns,"thermo_freq_eq":500,"thermo_freq_prod":p_thermo_freq_prod,"dump_freq":50000,"num_cores":p_num_cores},"post_processing":{"skip_production_fraction":p_skip_fraction,"calculate_uncertainty":p_calc_uncert,"num_blocks":p_num_blocks,"plot_convergence":p_plot_conv}}
    st.button('🚀 开始计算', type="primary", use_container_width=True, disabled=st.session_state.is_running, on_click=start_computation_callback, args=(all_params,))

with col2: # ---右侧输出面板---
    st.header("📊 日志与计算结果")
    # 【核心改造】将中止按钮和进度条放在同一个容器里
    control_container = st.container()
    log_container = st.container(height=350, border=True)
    result_container = st.empty()

# --- 状态机 (只负责渲染) ---
if st.session_state.is_running:
    # ---监控模式---
    with control_container:
        prog_col, cancel_col = st.columns([3, 1]) 
        with prog_col:
            status_file = os.path.join(st.session_state.run_dir, "status.txt"); current_phase = _get_current_status(status_file)
            phase_map = {"PHASE_1":("1/4:生成初始构型",.25),"PHASE_2":("2/4:计算势函数",.5),"PHASE_3":("3/4:执行主模拟",.75),"PHASE_4":("4/4:进行后处理",.95),"":("初始化中",0.)}
            phase_key = current_phase.split(":")[0]; progress_text, base_progress = phase_map.get(phase_key, ("未知", 0.))
            final_progress = base_progress
            if phase_key == "PHASE_3":
                log_file = os.path.join(st.session_state.run_dir, "log.run.in.txt"); current_step = _get_latest_lammps_step(log_file)
                total_steps = st.session_state.get('total_steps', 1)
                if total_steps > 0:
                    step_progress = (current_step/total_steps)*.25; final_progress = (base_progress-.25)+step_progress; percent_complete = (current_step/total_steps)*100
                    progress_text = f"阶段 3/4: 主模拟进行中... ({percent_complete:.0f}%)"
            st.progress(final_progress, text=progress_text)
        with cancel_col:
            st.button("🛑 中止计算", type="secondary", use_container_width=True, on_click=cancel_computation_callback)

    log_container.info("⏳ 计算正在进行中，详细日志将在计算结束后显示...")
    result_container.info("⏳ 正在等待计算结果...")

    result_file = os.path.join(st.session_state.run_dir, "result.json")
    if os.path.exists(result_file):
        try:
            with open(result_file, 'r') as f: st.session_state.result_dict = json.load(f)
        except Exception as e: st.session_state.result_dict = {"error": f"读取结果文件失败: {e}"}
        st.session_state.is_running = False
        st.rerun()
    else:
        time.sleep(1); st.rerun()
else:
    # ---报告/空闲模式---
    log_file = os.path.join(st.session_state.run_dir, "log.run.in.txt")
    if os.path.exists(log_file):
        with open(log_file, 'r', encoding='utf-8') as f: log_container.code(f.read(), language='log')
    else: log_container.info("欢迎使用模拟平台。")

    if st.session_state.result_dict:
        with result_container.container():
            results = st.session_state.result_dict
            st.markdown("---")
            if results.get("status") == "cancelled":
                st.warning(f"🟡 {results.get('error', '计算已被中止。')}")
            elif results.get("status") == "failed" or "error" in results:
                st.error(f"🔴 {results.get('error', '计算运行失败，请检查日志。')}")
            else:
                st.subheader("✅ 计算完成！最终结果如下：")
                res_col1, res_col2 = st.columns(2)
                res_col1.metric("平均密度 (g/cm³)", f"{results.get('mean_density', 0):.6f}")
                if results.get('density_uncertainty') is not None: res_col2.metric("统计不确定度 (SE)", f"± {results.get('density_uncertainty', 0):.2e}")
                plot_filename = results.get("plot_path")
                if plot_filename:
                    full_plot_path = os.path.join(st.session_state.run_dir, os.path.basename(plot_filename))
                    if os.path.exists(full_plot_path): st.image(full_plot_path, caption="密度收敛性分析图")
    else:
        result_container.info("最终计算结果将在此处展示...")