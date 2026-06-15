import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler

def load_and_process_data(sentiment_file, market_file):
    """
    加载并对齐数据，进行增强型特征工程。
    """
    print(f"Loading data from {sentiment_file} and {market_file}...")
    
    # 1. 读取数据
    df_sent = pd.read_csv(sentiment_file, index_col='date', parse_dates=True)
    df_mkt = pd.read_csv(market_file, index_col='date', parse_dates=True)

    # 2. 合并数据 (Inner Join 保证日期对齐)
    df_all = pd.merge(df_mkt, df_sent, left_index=True, right_index=True, how='inner')
    
    # 3. 填补缺失值 (前向填充)
    df_all = df_all.fillna(method='ffill').fillna(0)

    # =========================================================
    # [Feature Engineering] 遥感特征增强
    # =========================================================
    
    # A. 基础插值 (处理卫星数据的低频特性)
    if 'Inv_Pct' in df_all.columns:
        # 使用 pchip 插值模拟真实的物理液位平滑变化
        df_all['Inv_Pct'] = df_all['Inv_Pct'].replace(0, np.nan).interpolate(method='pchip').fillna(method='bfill')
    
    # B. 库存变化速度 (Velocity) - 每日变化
    df_all['Inv_Velocity'] = df_all['Inv_Pct'].diff(1).fillna(0)
    
    # C. [核心] 5日累积冲击 (Cumulative Impulse)
    # 物理含义：过去5天(一个卫星周期)库存总共流出了多少？
    # 相比单日速度，这个指标的信噪比更高，更能代表物理世界的"势能"
    df_all['Inv_Impulse_5D'] = df_all['Inv_Velocity'].rolling(window=5).sum().fillna(0)
    
    # D. 库存加速度 (Acceleration) - 用于识别体制切换 (Aux)
    # 物理含义：去库是在加速还是减速？
    df_all['Inv_Accel'] = df_all['Inv_Velocity'].diff(3).fillna(0)
    
    # E. 价格收益率 (防止动量主导)
    # 使用 Log Return 替代绝对价格，打破 "P(t) ≈ P(t-1)" 的强自相关
    df_all['Price_Ret'] = np.log(df_all['Price_SC'] / df_all['Price_SC'].shift(1)).fillna(0)
    df_all['USD_CNY_Ret'] = np.log(df_all['USD_CNY'] / df_all['USD_CNY'].shift(1)).fillna(0)

    # =========================================================

    # 4. 定义输入组 (X) - 观测变量
    # 注意：我们用 Price_Ret 替代 Price_SC，用 Inv_Impulse_5D 替代 Inv_Pct
    obs_cols = [
        'Price_Ret',            # 价格收益率
        'Inv_Impulse_5D',       # 5日库存冲击 (强物理信号)
        'Open_Interest',        # 持仓量
        'USD_CNY_Ret',          # 汇率变动
        'app_sent_supply',      # 供给情绪
        'app_sent_demand',      # 需求情绪
        'app_sent_geo',         # 地缘情绪
        'app_spec_inventory'    # 舆聊库存 (与真实库存对比)
    ]
    
    # 5. 定义辅助组 (Aux) - 体制指示变量
    regime_cols = [
        'policy_shock_monetary', 
        'policy_shock_industry', 
        'policy_shock_geopolitics',
        'policy_max_sig',
        'app_info_density',     # 区分噪音市/理性市
        'Inv_Accel',            # 区分库存平稳期/突变期
        'Volatility_20D'        # 区分震荡市/趋势市
    ]

    # 6. 标准化 (Z-Score)
    scaler_x = StandardScaler()
    X = scaler_x.fit_transform(df_all[obs_cols])
    
    scaler_aux = StandardScaler()
    Aux = scaler_aux.fit_transform(df_all[regime_cols])

    print(f"Data Processed: {len(df_all)} samples.")
    print(f"Obs Dim: {X.shape[1]} | Aux Dim: {Aux.shape[1]}")

    # 返回 scaler_x 用于后续将预测结果还原为真实价格
    return X, Aux, df_all.index, obs_cols, regime_cols, scaler_x