import torch
import torch.optim as optim
import pandas as pd
import numpy as np
import os
import json
import random
from pathlib import Path
from dataclasses import dataclass
from typing import List, Dict, Tuple
from collections import defaultdict

# 引入原有模块
from utils.data_loader import load_and_process_data
from utils.llm_constraints import get_domain_mask
from models.ctrlns_vae import CtrlNS_VAE
from models.dynotears import DyNOTEARS, dynotears_loss

MODULE_ROOT = Path(__file__).resolve().parent

# ================= 0. 随机种子锁定函数 =================
def set_seed(seed=42):
    """锁定所有随机源，确保实验可复现"""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        # 牺牲一点速度换取确定性
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    print(f">>> [System] Random Seed set to {seed}")

# ================= 1. 配置类 =================
@dataclass
class SupervisorConfig:
    # 路径配置
    sentiment_path: str = str(MODULE_ROOT / 'data' / 'dual_stream_optimized.csv')
    market_path: str = str(MODULE_ROOT / 'data' / 'delivery_factor_library_final.csv')
    output_dir: str = str(MODULE_ROOT / 'output' / 'causal_module')
    
    # 数据切分
    test_months_cutoff: int = 12  # 严禁使用最后12个月训练因果图
    
    # VAE (体制识别) 参数
    z_dim: int = 6
    num_regimes: int = 3
    epochs_vae: int = 1000
    lr_vae: float = 0.002
    
    # DyNOTEARS (因果发现) 参数
    lag_order: int = 5
    epochs_dag: int = 400
    lr_dag: float = 0.01
    
    # [参数微调] 稍微降低惩罚，因为我们后面有多种子投票机制来过滤噪音
    lambda_w: float = 0.05  
    lambda_a: float = 1.0   
    edge_threshold: float = 0.05

class CausalSupervisor:
    def __init__(self, config: SupervisorConfig):
        self.cfg = config
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        
        if not os.path.exists(self.cfg.output_dir):
            os.makedirs(self.cfg.output_dir)

    def load_data_once(self):
        """加载数据（只需加载一次，不需要在循环中重复加载）"""
        print(">>> [Step 1] Loading Data...")
        X_all, Aux_all, dates_all, obs_cols, regime_cols, scaler = load_and_process_data(
            self.cfg.sentiment_path, self.cfg.market_path
        )
        
        # 时间切分
        cutoff_date = dates_all[-1] - pd.DateOffset(months=self.cfg.test_months_cutoff)
        train_mask = dates_all <= cutoff_date
        
        # 保存到实例变量
        self.data = {
            'X_train_np': X_all[train_mask],  # 保留一份 numpy 用于 CPU 计算
            'X_train': torch.tensor(X_all[train_mask], dtype=torch.float32).to(self.device),
            'Aux_train': torch.tensor(Aux_all[train_mask], dtype=torch.float32).to(self.device),
            'dates_train': dates_all[train_mask],
            'obs_cols': obs_cols,
            'regime_cols': regime_cols,
            'scaler': scaler,
            'input_dim': X_all.shape[1],
            'aux_dim': Aux_all.shape[1]
        }
        
        # 保存列名映射
        col_map = {i: col for i, col in enumerate(obs_cols)}
        with open(f"{self.cfg.output_dir}/feature_map.json", 'w') as f:
            json.dump(col_map, f, indent=4)
            
        print(f"    Training samples: {len(self.data['X_train'])}")

    def run_single_pass(self, seed: int) -> Dict:
        """运行单次完整的流程（体制识别 + 因果发现）"""
        set_seed(seed)
        print(f"\n=== Running Pipeline with Seed {seed} ===")
        
        # 1. 识别体制
        regime_indices = self._detect_regimes()
        
        # 2. 挖掘因果
        artifacts = self._learn_causal_structures(regime_indices)
        
        # 3. 提取结果指令（暂不保存文件，只返回字典）
        instructions = self._extract_instructions(artifacts)
        
        return {
            'regime_indices': regime_indices,
            'instructions': instructions,
            'artifacts': artifacts
        }

    def _detect_regimes(self) -> np.ndarray:
        """混合体制识别：VAE + 规则覆盖"""
        # --- A. 训练 VAE ---
        vae = CtrlNS_VAE(
            input_dim=self.data['input_dim'], 
            z_dim=self.cfg.z_dim, 
            aux_dim=self.data['aux_dim'], 
            num_regimes=self.cfg.num_regimes
        ).to(self.device)
        
        optimizer = optim.Adam(vae.parameters(), lr=self.cfg.lr_vae)
        
        vae.train()
        for epoch in range(self.cfg.epochs_vae):
            optimizer.zero_grad()
            x_recon, mu, logvar, _, _, regime_weights = vae(
                self.data['X_train'], self.data['Aux_train']
            )
            loss_recon = torch.mean((x_recon - self.data['X_train']) ** 2)
            loss_kl = -0.5 * torch.mean(1 + logvar - mu.pow(2) - logvar.exp())
            loss = loss_recon + 0.05 * loss_kl
            loss.backward()
            optimizer.step()
        
        # 获取基础体制
        with torch.no_grad():
            _, _, _, _, _, regime_weights = vae(self.data['X_train'], self.data['Aux_train'])
            base_regimes = torch.argmax(regime_weights, dim=1).cpu().numpy()
            
        # --- B. 业务规则修正 (Hard Overrides) ---
        # 这里的规则保证了 Regime 1 和 Regime 2 在不同种子下的含义是一致的
        aux_np = self.data['Aux_train'].cpu().numpy()
        regime_cols = self.data['regime_cols']
        
        accel_idx = regime_cols.index('Inv_Accel') if 'Inv_Accel' in regime_cols else -1
        policy_idx = regime_cols.index('policy_max_sig') if 'policy_max_sig' in regime_cols else -1
        
        final_regimes = base_regimes.copy()
        
        if accel_idx != -1: # Rule 1: 库存冲击 -> Regime 1
            mask_inv = np.abs(aux_np[:, accel_idx]) > 1.2
            final_regimes[mask_inv] = 1
            
        if policy_idx != -1: # Rule 2: 政策冲击 -> Regime 2
            mask_policy = aux_np[:, policy_idx] > 1.0
            final_regimes[mask_policy] = 2
            
        return final_regimes

    def _learn_causal_structures(self, regime_indices: np.ndarray) -> Dict:
        """
        [关键修复] 强制在 CPU 上运行 DyNOTEARS，避免 dynotears.py 报错
        """
        print("    Learning causal graphs (Force CPU Mode)...")
        artifacts = {}
        obs_cols = self.data['obs_cols']
        
        # [Fix 1] 保持为 Numpy，不转 Tensor，避免 UserWarning
        prior_mask_np = get_domain_mask(obs_cols)
        
        # 物理约束
        try:
            p_idx = obs_cols.index('Price_Ret')
            i_idx = obs_cols.index('Inv_Impulse_5D')
            phys_constraints = {'src': i_idx, 'dst': p_idx}
        except ValueError:
            phys_constraints = None

        for r in range(self.cfg.num_regimes):
            idx = np.where(regime_indices == r)[0]
            if len(idx) < self.cfg.lag_order + 10:
                continue
                
            # [Fix 2] 数据显式转到 CPU
            # 注意：这里直接使用之前保存的 numpy 数据或者 tensor.cpu()
            X_r = self.data['X_train'][idx].cpu()
            
            # [Fix 3] 模型初始化在 CPU
            model = DyNOTEARS(self.data['input_dim'], self.cfg.lag_order).to('cpu')
            opt = optim.Adam(model.parameters(), lr=self.cfg.lr_dag)
            
            X_curr, X_prev = self._prepare_lagged_data(X_r)

             # [关键修改] 动态正则化参数 (Adaptive Lambda)
            # =====================================================
            if r == 0:
                # Regime 0: 信号弱，容易过度剪枝 -> 使用宽松参数
                # 目标：把密度维持在 30% 左右，但希望能找回弱连接
                current_lambda = 0.04  # 比默认 0.05 小
                print(f"      [Regime {r}] Using LOOSE lambda: {current_lambda}")
            if r == 1:
                # Regime 1 & 2: 密度过高 (87%!) -> 使用严格参数
                # 目标：强行把密度压下去，只保留最强的因果
                current_lambda = 0.13      # 比默认 0.05 大
                print(f"      [Regime {r}] Using STRICT lambda: {current_lambda}")
            if r == 2:
                current_lambda = 0.11
                print(f"      [Regime {r}] Using STRICT lambda: {current_lambda}")
            for _ in range(self.cfg.epochs_dag):
                opt.zero_grad()
                # [Fix 4] loss 计算全在 CPU，避免 cuda tensor 和 numpy 混用错误
                #current_lambda = self.cfg.lambda_w
                
                #if r == 2:  # 针对 Regime 2 
                #   current_lambda = 0.08 

                loss, _ = dynotears_loss(
                    model, X_curr, X_prev, 
                    current_lambda, self.cfg.lambda_a, 
                    prior_mask_np, 
                    phys_constraints
                )
                loss.backward()
                opt.step()
            
            # [Fix 5] 直接获取 numpy 结果
            W_inst, W_lags = model.get_adj_matrices()
            
            artifacts[r] = {'W_inst': W_inst, 'W_lags': W_lags}
            # 计算并打印密度
            total_edges = np.sum(np.abs(W_inst) > self.cfg.edge_threshold) + \
                          np.sum(np.abs(W_lags) > self.cfg.edge_threshold)
            density = total_edges / (W_inst.size + W_lags.size)
            print(f"      [Regime {r}] Resulting Density: {density:.2%}")
            
        return artifacts

    def _prepare_lagged_data(self, X_tensor):
        lag = self.cfg.lag_order
        if len(X_tensor) <= lag: return X_tensor, X_tensor
        X_curr = X_tensor[lag:]
        lag_list = [X_tensor[lag-i : -i if i!=0 else None] for i in range(1, lag + 1)]
        X_prev = torch.cat(lag_list, dim=1)
        return X_curr, X_prev

    def _extract_instructions(self, artifacts: Dict) -> Dict:
        """将原始矩阵转换为指令格式"""
        obs_cols = self.data['obs_cols']
        target_col = 'Price_Ret'
        target_idx = obs_cols.index(target_col) if target_col in obs_cols else -1
        
        instructions = {}
        d = self.data['input_dim']
        
        for r, mats in artifacts.items():
            W_inst = mats['W_inst']
            W_lags = mats['W_lags']
            
            # 计算特征重要性
            inst_impact = np.abs(W_inst[:, target_idx])
            lag_impact = np.zeros(d)
            for k in range(self.cfg.lag_order):
                lag_impact += np.abs(W_lags[k*d : (k+1)*d, target_idx])
            
            total_importance = inst_impact + lag_impact
            
            # 计算 Attention Mask
            attn_mask = np.eye(d)
            has_edge = (np.abs(W_inst) > self.cfg.edge_threshold) | \
                       (np.sum(np.abs(W_lags).reshape(self.cfg.lag_order, d, d), axis=0) > self.cfg.edge_threshold)
            attn_mask[has_edge] = 1.0
            
            instructions[r] = {
                'feature_weights': total_importance, # numpy array
                'attn_mask': attn_mask               # numpy array
            }
        return instructions

    def aggregate_results(self, results_list: List[Dict]):
        """
        [核心逻辑] 对多次运行结果进行聚合
        1. Feature Weights: 取平均 (Average)
        2. Attention Mask: 多数投票 (Majority Vote, >=2/3)
        3. Regime History: 取多数投票
        """
        print(f"\n>>> [Aggregation] Aggregating results from {len(results_list)} seeds...")
        
        final_instructions = {}
        obs_cols = self.data['obs_cols']
        
        # 聚合每个体制的指令
        for r in range(self.cfg.num_regimes):
            # 收集该体制在各种子下的结果
            weights_list = []
            masks_list = []
            valid_runs = 0
            
            for res in results_list:
                if r in res['instructions']:
                    weights_list.append(res['instructions'][r]['feature_weights'])
                    masks_list.append(res['instructions'][r]['attn_mask'])
                    valid_runs += 1
            
            if valid_runs == 0: continue
            
            # 1. 权重取平均
            avg_weights = np.mean(np.array(weights_list), axis=0)
            # 再次进行阈值过滤 (去噪)
            avg_weights[avg_weights < self.cfg.edge_threshold] = 0.0
            
            # 2. Mask 取投票 (>= 50% 也就是 2/3 票通过)
            stacked_masks = np.array(masks_list)
            vote_sum = np.sum(stacked_masks, axis=0)
            # 至少有一半的种子认为有边，才保留
            final_mask = (vote_sum >= (len(results_list) / 2)).astype(float)

            mask_density = np.sum(final_mask) / final_mask.size
            print(f"    [Regime {r}] Mask Density: {mask_density:.2%}")
            
            # 保存
            final_instructions[int(r)] = {
                'feature_weights': avg_weights.tolist(),
                'active_features': [obs_cols[i] for i in np.where(avg_weights > 0)[0]],
                'attention_mask_path': f"attn_mask_regime_{r}_consensus.npy"
            }
            np.save(f"{self.cfg.output_dir}/attn_mask_regime_{r}_consensus.npy", final_mask)
            
        # 聚合体制序列 (Mode Vote)
        # stack shapes: [num_seeds, num_days]
        regime_stack = np.vstack([res['regime_indices'] for res in results_list])
        # scipy.stats.mode 可以计算众数
        from scipy import stats
        final_regimes, _ = stats.mode(regime_stack, axis=0, keepdims=False)
        
        # 保存最终产物
        with open(f"{self.cfg.output_dir}/prediction_instructions.json", "w") as f:
            json.dump(final_instructions, f, indent=4)
            
        regime_df = pd.DataFrame({
            'date': self.data['dates_train'],
            'regime': final_regimes
        })
        regime_df.to_csv(f"{self.cfg.output_dir}/regime_history.csv", index=False)
        
        print("\n>>> [Success] Consensus artifacts generated!")
        for r in final_instructions:
            feats = final_instructions[r]['active_features']
            print(f"    Regime {r} Consensus Features ({len(feats)}): {feats}")

# ================= 2. 主执行流 =================
if __name__ == "__main__":
    # 配置
    config = SupervisorConfig()
    supervisor = CausalSupervisor(config)
    
    # 1. 加载数据 (只做一次)
    supervisor.load_data_once()
    
    # 2. 多种子循环
    SEEDS = [42, 123, 2024]
    results = []
    
    for seed in SEEDS:
        res = supervisor.run_single_pass(seed)
        results.append(res)
        
    # 3. 聚合结果
    supervisor.aggregate_results(results)
