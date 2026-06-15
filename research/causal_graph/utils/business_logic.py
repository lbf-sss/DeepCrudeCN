import numpy as np
import json
import pandas as pd
from scipy import stats

class CausalBusinessEngine:
    def __init__(self, W_inst, W_lags, col_names, scaler, regime_id):
        """
        W_inst: 瞬时因果矩阵 (numpy array)
        W_lags: 滞后因果矩阵 (numpy array)
        col_names: 变量名列表
        scaler: 用于反归一化的 StandardScaler 对象
        """
        self.W_inst = W_inst
        self.W_lags = W_lags
        self.cols = col_names
        self.scaler = scaler
        self.regime_id = regime_id
        
        # 计算总效应矩阵 (Total Effect Matrix) -> 用于 What-If
        # 瞬时传导公式: (I - W)^-1
        self.d = len(col_names)
        I = np.eye(self.d)
        try:
            self.total_effect_matrix = np.linalg.inv(I - W_inst)
        except np.linalg.LinAlgError:
            # 如果有环导致不可逆（虽然DyNOTEARS有无环约束，但为了健壮性）
            self.total_effect_matrix = I + W_inst + W_inst @ W_inst 

    # --- 功能 1: 结构可视化 (DAG Visualization) ---
    def generate_topology_json(self, threshold=0.05):
        nodes = [{"id": name, "label": name} for name in self.cols]
        edges = []
        
        # 1. 处理瞬时关系
        for src in range(self.d):
            for dst in range(self.d):
                weight = self.W_inst[src, dst]
                if abs(weight) > threshold:
                    edges.append({
                        "source": self.cols[src],
                        "target": self.cols[dst],
                        "weight": float(weight),
                        "type": "instant", # 瞬时传导
                        "color": "red" if weight > 0 else "blue"
                    })
                    
        # 2. 处理滞后关系 (T-1 -> T)
        for src in range(self.d):
            for dst in range(self.d):
                weight = self.W_lags[src, dst]
                if abs(weight) > threshold:
                    edges.append({
                        "source": f"{self.cols[src]}_lag", # 标记为滞后节点
                        "target": self.cols[dst],
                        "weight": float(weight),
                        "type": "lagged", # 预测性传导
                        "color": "red" if weight > 0 else "blue",
                        "style": "dashed" # 虚线表示跨时间
                    })
        
        return json.dumps({
            "regime": self.regime_id,
            "nodes": nodes,
            "edges": edges
        }, indent=2)

    # --- 功能 2: 反事实推演 (What-If Analysis) ---
    def run_what_if(self, shock_dict):
        """
        shock_dict: { 'app_sent_supply': 0.3 } -> 假设该因子在标准化后增加了 0.3 个标准差
        返回: 所有变量的期望变动 (标准化后)
        """
        # 构造冲击向量
        shock_vector = np.zeros(self.d)
        for name, delta in shock_dict.items():
            if name in self.cols:
                idx = self.cols.index(name)
                shock_vector[idx] = delta
        
        # 核心公式：Delta_Output = Total_Effect_Matrix * Shock
        # 这计算了直接影响 + 间接影响（多米诺骨牌效应）
        effect_vector = self.total_effect_matrix @ shock_vector
        
        # 将结果打包
        result = {}
        for i, name in enumerate(self.cols):
            if abs(effect_vector[i]) > 0.001:
                result[name] = float(effect_vector[i])
        
        return result

    def run_what_if_real_values(self, current_values, target_col, target_value):
        """
        输入真实值进行推演 (更符合前端需求)
        current_values: 当前所有变量的真实值 (dict)
        target_col: 用户调节的变量名 (如 'app_sent_supply')
        target_value: 用户调节后的目标值
        """
        # 1. 转换为 DataFrame 以利用 scaler
        curr_df = pd.DataFrame([current_values], columns=self.cols)
        
        # 2. 归一化当前状态
        curr_z = self.scaler.transform(curr_df)[0]
        
        # 3. 构造扰动后的状态
        modified_df = curr_df.copy()
        modified_df[target_col] = target_value
        mod_z = self.scaler.transform(modified_df)[0]
        
        # 4. 计算 Z-score 的 Delta
        shock_vector = mod_z - curr_z
        
        # 5. 因果传导
        effect_z = self.total_effect_matrix @ shock_vector
        
        # 6. 计算最终状态的 Z-score
        final_z = curr_z + effect_z
        
        # 7. 反归一化回真实值
        final_real = self.scaler.inverse_transform([final_z])[0]
        
        # 8. 提取价格变化
        price_idx = self.cols.index('Price_Ret')
        price_change = final_real[price_idx] - current_values['Price_Ret']

        return {
            "predicted_price": float(final_real[price_idx]),
            "price_change": float(price_change),
            "pct_change": float(price_change / current_values['Price_Ret'])
        }

    # --- 功能 3: 概率预测分布 (Probability Distribution) ---
    def get_price_confidence_interval(self, current_x_z, residuals_std):
        """
        current_x_z: 当前时刻的输入 (标准化后)
        residuals_std: 训练集上的预测残差标准差 (代表模型的不确定性)
        """
        # 基础预测 (均值)
        # Pred = X * W_inst (简化版，实际应包含 lag)
        pred_z = current_x_z @ self.W_inst
        
        price_idx = self.cols.index('Price_Ret')
        price_z_mean = pred_z[price_idx]
        
        # 构建正态分布
        # Z_score intervals
        z_p10 = stats.norm.ppf(0.10, loc=price_z_mean, scale=residuals_std[price_idx])
        z_p50 = price_z_mean
        z_p90 = stats.norm.ppf(0.90, loc=price_z_mean, scale=residuals_std[price_idx])
        
        # 反归一化只需针对 Price 这一列
        # 我们构建一个 dummy 矩阵来进行反变换
        def unscale_price(z_val):
            dummy = np.zeros(self.d)
            dummy[price_idx] = z_val
            return self.scaler.inverse_transform([dummy])[0][price_idx] + self.scaler.mean_[price_idx] # 近似还原
            # 更严谨的做法是用完整向量反变换，这里为了性能做近似
            
        # 这里的反归一化需要一点技巧，因为Scaler是整体的。
        # 最简单的方法：Price_real = Price_z * scale + mean
        p_scale = self.scaler.scale_[price_idx]
        p_mean = self.scaler.mean_[price_idx]
        
        return {
            "P10_Bearish": p_mean + z_p10 * p_scale,
            "P50_Neutral": p_mean + z_p50 * p_scale,
            "P90_Bullish": p_mean + z_p90 * p_scale,
            "Uncertainty_Width": (z_p90 - z_p10) * p_scale
        }

    # --- 功能 4: 因子重要性排序 (Feature Attribution) ---
    def get_feature_importance(self):
        price_idx = self.cols.index('Price_Ret')
        
        # 1. 直接效应 (Direct Effect on Price) - 来自 W_inst 和 W_lags
        direct_impact = np.abs(self.W_inst[:, price_idx]) + np.abs(self.W_lags[:, price_idx])
        
        # 2. 总体效应 (Total Effect) - 考虑传导
        # 取 Total Effect Matrix 中指向 Price 的列
        total_impact = np.abs(self.total_effect_matrix[:, price_idx])
        
        # 综合评分 (加权)
        score = 0.4 * direct_impact + 0.6 * total_impact
        
        # 排序
        ranking = []
        for i, val in enumerate(score):
            if i == price_idx: continue # 排除自身
            ranking.append({
                "factor": self.cols[i],
                "importance_score": float(val),
                "marginal_contribution": f"{float(val/sum(score)*100):.1f}%"
            })
            
        return sorted(ranking, key=lambda x: x['importance_score'], reverse=True)