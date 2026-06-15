import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import ast
from pathlib import Path
from sklearn.preprocessing import MinMaxScaler
from sklearn.ensemble import RandomForestRegressor

MODULE_ROOT = Path(__file__).resolve().parent

# 尝试导入升级后的金融数据采集模块
try:
    from financial_data import fetch_real_market_data
except ImportError:
    print("❌ 错误: 未找到 'financial_data.py'。请确保该文件在同一目录下。")
    exit(1)

# ======================================================
# 1. 卫星多因子衍生引擎 (Satellite Factor Engineering)
# ======================================================
def generate_satellite_factors(df):
    """
    [核心升级] 卫星因子工厂
    从原始的 Inventory Index 和 Deep Features 中挖掘出 5 类 Alpha 因子。
    """
    print("🛰️ 正在挖掘高级卫星因子...")
    
    # 确保按日期排序
    df = df.sort_values('date').reset_index(drop=True)
    
    # --- A. 基础物理归一化 (Base Normalization) ---
    # 使用百分位数截断法，防止极端值压缩曲线
    raw_vals = df['inventory_smooth'].values
    p02, p98 = np.percentile(raw_vals, 2), np.percentile(raw_vals, 98)
    clipped = np.clip(raw_vals, p02, p98)
    # 归一化到 10% - 95% (模拟物理满载率)
    df['Inv_Pct'] = 10 + (clipped - p02) / (p98 - p02) * 85
    
    # --- B. 流量因子 (Flow Factors - First Derivative) ---
    # 物理含义: 供需缺口。
    # 山东逻辑: 库存大幅增加 = 主动囤货(看涨); 库存大幅减少 = 恐慌抛售(看空)
    df['Sat_Flow_5D'] = df['Inv_Pct'].diff(5)
    
    # --- C. 动量因子 (Momentum - Trend) ---
    # 物理含义: 库存周期的趋势确认
    df['Sat_Momentum'] = df['Inv_Pct'].ewm(span=10).mean() - df['Inv_Pct'].ewm(span=30).mean()
    
    # --- D. 波动率因子 (Volatility - Activity) ---
    # 物理含义: 运营活跃度。
    df['Sat_Activity_20D'] = df['Inv_Pct'].rolling(20).std()
    
    # --- E. 压力因子 (Stress - Nonlinear) ---
    # 物理含义: 库容预警。
    def stress_func(x):
        if x > 85: return (x - 85) ** 2  # 顶部胀库压力
        if x < 15: return (15 - x) ** 2  # 底部逼仓压力
        return 0
    df['Sat_Stress'] = df['Inv_Pct'].apply(stress_func)

    # --- F. 视觉熵因子 (Visual Entropy - Deep Feature) ---
    # 物理含义: 图像信息的复杂度。
    if 'features' in df.columns:
        print("   -> 检测到 MAE 隐向量特征，正在计算视觉熵...")
        try:
            def calc_norm(x):
                if isinstance(x, str):
                    vec = np.array(ast.literal_eval(x))
                else:
                    vec = x
                return np.linalg.norm(vec)

            df['Sat_Visual_Entropy'] = df['features'].apply(calc_norm)
            # 标准化熵值 (Z-Score)
            df['Sat_Visual_Anomaly'] = (df['Sat_Visual_Entropy'] - df['Sat_Visual_Entropy'].rolling(30).mean()) / df['Sat_Visual_Entropy'].rolling(30).std()
        except Exception as e:
            print(f"   ⚠️ 隐向量解析警告: {e} (跳过视觉因子)")
            df['Sat_Visual_Anomaly'] = 0
    else:
        df['Sat_Visual_Anomaly'] = 0
        
    return df

# ======================================================
# 2. 高级验证与分析模块
# ======================================================
def analyze_factor_orthogonality(df, sat_cols, fin_cols):
    """
    [正交性检验] 证明卫星因子提供了独立于金融市场的信息增益。
    """
    # 筛选有效数据
    valid_cols = [c for c in sat_cols + fin_cols if c in df.columns]
    data = df[valid_cols].dropna()
    
    corr_matrix = data.corr()
    
    plt.figure(figsize=(14, 12))
    # 绘制热力图
    sns.heatmap(corr_matrix, annot=True, cmap='coolwarm', fmt=".2f", vmin=-1, vmax=1, center=0)
    plt.title("Factor Orthogonality: Satellite vs Advanced Financials", fontsize=16, fontweight='bold')
    plt.tight_layout()
    output_path = MODULE_ROOT / 'factor_orthogonality_pro.png'
    plt.savefig(output_path, dpi=300)
    print(f"\n📸 [证据 1] 因子正交性热力图已保存: {output_path.name}")
    
    # 检查相关性
    # 我们希望卫星因子(Sat)与金融因子(Fin)的相关性越低越好
    existing_fin_cols = [c for c in fin_cols if c in df.columns]
    if existing_fin_cols:
        sat_to_fin_corr = corr_matrix.loc[sat_cols, existing_fin_cols].abs().max().max()
        print(f"   -> 卫星因子与金融指标的最大相关性: {sat_to_fin_corr:.3f}")
        if sat_to_fin_corr < 0.6:
            print("   ✅ 结论: 卫星数据提供独立Alpha (Low Correlation)！")
        else:
            print("   ⚠️ 结论: 注意部分因子重叠，建议重点关注 Resonance 因子。")

def analyze_feature_importance(df, target_col='Next_5D_Return'):
    """
    [AI 验证] 使用随机森林评估因子预测能力
    """
    print(f"\n🧠 正在运行 AI 特征重要性评估 (Target: {target_col})...")
    
    # 排除非特征列
    exclude_cols = ['date', 'region', 'quality_label', 'features', target_col, 
                    'Price_SC', 'Price_Brent', 'inventory_smooth', 'inventory_index', 
                    'Open_Interest', 'USD_CNY'] # 原始数据不作为特征输入
    feature_cols = [c for c in df.columns if c not in exclude_cols]
    
    data = df.dropna(subset=feature_cols + [target_col])
    
    if len(data) < 50:
        print("   ⚠️ 有效数据量不足，跳过 AI 评分。")
        return

    X = data[feature_cols]
    y = data[target_col]
    
    model = RandomForestRegressor(n_estimators=100, max_depth=5, random_state=42)
    model.fit(X, y)
    
    importances = model.feature_importances_
    indices = np.argsort(importances)[::-1]
    
    # 绘图
    plt.figure(figsize=(14, 7))
    plt.title(f"AI Factor Ranking: Predicting Next 5-Day Return", fontsize=16, fontweight='bold')
    
    # 颜色编码: 卫星=绿色, 结构/价差=紫色, 传统技术=蓝色
    colors = []
    for i in indices:
        name = feature_cols[i]
        if 'Sat' in name or 'Inv' in name:
            colors.append('#2ca02c') # Green (Satellite)
        elif 'Spread' in name or 'Resonance' in name or 'KER' in name:
            colors.append('#9467bd') # Purple (Advanced Structure)
        else:
            colors.append('#1f77b4') # Blue (Traditional)

    plt.bar(range(X.shape[1]), importances[indices], align="center", color=colors)
    plt.xticks(range(X.shape[1]), [feature_cols[i] for i in indices], rotation=45, ha='right', fontsize=10)
    plt.tight_layout()
    output_path = MODULE_ROOT / 'factor_importance_ranking_pro.png'
    plt.savefig(output_path, dpi=300)
    print(f"📸 [证据 2] AI 因子重要性排名图已保存: {output_path.name}")
    
    print("   -> 预测能力 Top 5 因子:")
    for i in range(5):
        if i < len(indices):
            idx = indices[i]
            print(f"      {i+1}. {feature_cols[idx]} (Score: {importances[idx]:.4f})")

# ======================================================
# 3. 主流程
# ======================================================
def main():
    print("🚀 启动 Data Fusion Pro (多因子融合流水线)...")
    
    # 1. 加载卫星数据
    sat_file = MODULE_ROOT / "inventory_results_combined.csv"
    print(f"1. 读取卫星反演结果: {sat_file}")
    try:
        sat_df = pd.read_csv(sat_file)
        sat_df['date'] = pd.to_datetime(sat_df['date'])
    except FileNotFoundError:
        print("❌ 未找到卫星数据 CSV，请先运行 run_inference_deep.py 或手动提供数据。")
        return

    # 2. 生成卫星 Alpha 因子
    sat_df = generate_satellite_factors(sat_df)
    
    # 3. 获取高级金融数据 (调用 Pro 版接口)
    print("2. 获取高阶金融数据 (含 KER, Spread, OI Flow)...")
    fin_df = fetch_real_market_data()
    
    # 4. 时空数据融合 (Fusion)
    print("3. 执行时空对齐与高阶因子合成...")
    full_date_range = pd.date_range(start=sat_df['date'].min(), end=sat_df['date'].max(), freq='D')
    master_df = pd.DataFrame({'date': full_date_range})
    
    # 合并金融数据 (Left join on date)
    master_df = pd.merge(master_df, fin_df, on='date', how='left')
    
    # 合并卫星因子
    sat_cols = ['date', 'Inv_Pct', 'Sat_Flow_5D', 'Sat_Momentum', 
                'Sat_Activity_20D', 'Sat_Stress', 'Sat_Visual_Anomaly']
    master_df = pd.merge(master_df, sat_df[sat_cols], on='date', how='left')
    
    # 插值处理 (Interpolation)
    # 仅对卫星数据插值，金融数据不插值(周末本身无交易)
    interp_cols = ['Inv_Pct', 'Sat_Flow_5D', 'Sat_Momentum', 'Sat_Activity_20D', 'Sat_Stress']
    master_df[interp_cols] = master_df[interp_cols].interpolate(method='linear', limit_direction='both')
    master_df['Sat_Visual_Anomaly'] = master_df['Sat_Visual_Anomaly'].fillna(0)
    
    # 删除非交易日 (基于金融数据的缺失情况)
    master_df.dropna(subset=['Price_SC'], inplace=True)

    # ---------------------------------------------------------
    # [核心新增] 计算 虚实共振因子 (Sat-OI Resonance)
    # ---------------------------------------------------------
    # 逻辑: 只有当"实体库存囤积(Sat_Flow > 0)" 与 "金融资金进场(OI_Z_Score > 0)" 同时发生时，
    # 才是最高确信度的看涨信号。
    
    # 1. 对 Sat_Flow 进行 Z-Score 标准化，使其与 OI_Z_Score 量纲一致
    sat_mean = master_df['Sat_Flow_5D'].rolling(60).mean()
    sat_std = master_df['Sat_Flow_5D'].rolling(60).std()
    master_df['Sat_Flow_Z'] = (master_df['Sat_Flow_5D'] - sat_mean) / sat_std
    
    # 2. 计算乘积 (Resonance)
    # 如果 OI_Z_Score 存在，则计算；否则填0
    if 'OI_Z_Score' in master_df.columns:
        master_df['Sat_OI_Resonance'] = master_df['Sat_Flow_Z'] * master_df['OI_Z_Score']
    else:
        master_df['Sat_OI_Resonance'] = 0
        
    # 5. 构造预测目标 (Target)
    master_df['Next_5D_Return'] = master_df['Price_SC'].shift(-5) / master_df['Price_SC'] - 1
    
    # 6. 保存最终宽表
    output_file = MODULE_ROOT / "delivery_factor_library_final.csv"
    master_df.to_csv(output_file, index=False)
    print(f"\n✅ 最终多因子数据库已生成: {output_file}")
    print(f"   -> 包含高阶因子: Sat_OI_Resonance, KER_10, Spread_Z_Score, Price_Rank_60")
    
    # ==========================================
    # 7. 生成分析报告
    # ==========================================
    print("\n📊 正在执行因子有效性检验...")
    
    # 定义两组因子用于对比 (加入新因子)
    satellite_factors = ['Inv_Pct', 'Sat_Flow_5D', 'Sat_Momentum', 'Sat_Stress', 'Sat_OI_Resonance']
    
    # 更新后的金融因子列表
    market_factors = ['RSI_14', 'MACD_Hist', 'Volatility_20D', 'KER_10', 'Spread_Z_Score', 'Price_Rank_60']
    
    # A. 正交性检验
    analyze_factor_orthogonality(master_df, satellite_factors, market_factors)
    
    # B. 预测能力排名
    analyze_feature_importance(master_df, target_col='Next_5D_Return')
    
    # C. 可视化: 共振因子 vs 价格 (验证 Smart Money 逻辑)
    if 'Sat_OI_Resonance' in master_df.columns:
        plt.figure(figsize=(14, 6))
        ax1 = plt.gca()
        
        # 绘制共振信号
        # 只有当共振 > 0.5 (显著同向) 时才高亮
        resonance = master_df['Sat_OI_Resonance']
        ax1.fill_between(master_df['date'], resonance, 0, where=(resonance > 0.5), color='purple', alpha=0.5, label='Bullish Resonance (Stock+Money)')
        ax1.fill_between(master_df['date'], resonance, 0, where=(resonance < -0.5), color='orange', alpha=0.5, label='Bearish Resonance')
        ax1.plot(master_df['date'], resonance, color='purple', linewidth=0.8, alpha=0.3)
        
        ax2 = ax1.twinx()
        ax2.plot(master_df['date'], master_df['Price_SC'], 'k-', label='SC Crude Price', linewidth=1.5)
        
        ax1.set_ylabel('Sat-OI Resonance Score', color='purple', fontweight='bold')
        ax2.set_ylabel('Price (RMB)', color='black', fontweight='bold')
        plt.title('Validation of "Smart Money": Satellite & Open Interest Resonance', fontsize=14)
        
        # 合并图例
        lines, labels = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        plt.legend(lines + lines2, labels + labels2, loc='upper left')
        
        plt.tight_layout()
        plt.show()

if __name__ == "__main__":
    main()
