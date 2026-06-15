import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, Dataset
import pandas as pd
import numpy as np
import json
import os
from pathlib import Path
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from model import Causal_iTransformer
import random
import joblib  # <---【新增】用于保存 scaler

MODULE_ROOT = Path(__file__).resolve().parent

def setup_seed(seed):
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    np.random.seed(seed)
    random.seed(seed)
    torch.backends.cudnn.deterministic = True 
    torch.backends.cudnn.benchmark = False

# ================= 配置 =================
CONFIG = {
    'lookback': 60,
    'pred_len': 5,
    'batch_size': 32,
    'lr': 0.0005,
    'epochs': 70,
    'd_model': 512,
    'n_heads': 4,
    'test_months': 12,
    'n_layers': 3,
    'dropout': 0.3,
    'device': 'cuda' if torch.cuda.is_available() else 'cpu',
    # 确保输出目录统一
    'output_dir': str(MODULE_ROOT / 'output' / 'causal_module'),
    'path_instructions': str(MODULE_ROOT / 'output' / 'causal_module' / 'prediction_instructions.json'),
    'path_regime': str(MODULE_ROOT / 'output' / 'causal_module' / 'regime_history.csv'),
    'path_feature_map': str(MODULE_ROOT / 'output' / 'causal_module' / 'feature_map.json'),
    'mask_dir': str(MODULE_ROOT / 'output' / 'causal_module'),
    'market_data': str(MODULE_ROOT / 'data' / 'delivery_factor_library_final.csv'),
    'sentiment_data': str(MODULE_ROOT / 'data' / 'dual_stream_optimized.csv')
}

# 确保输出目录存在
os.makedirs(CONFIG['output_dir'], exist_ok=True)

# ... [中间的 Dataset 类, 辅助函数, Loss 类, EarlyStopping 类保持不变] ...
# ... (为了节省篇幅，这里省略中间未修改的类定义，请保留你原有的代码) ...
# 请确保保留：CausalDataset, load_data_and_artifacts, DirectionalMSELoss, CorrelationLoss, HybridDirectionalLoss, EarlyStopping

# ================= 主流程 =================
def main():
    setup_seed(42)
    # 加载数据
    train_d, train_r, test_d, test_r, mask_map, scaler = load_data_and_artifacts(CONFIG)
    
    # Create Datasets
    train_set = CausalDataset(train_d, train_r, CONFIG['lookback'], CONFIG['pred_len'], mask_map, {})
    test_set = CausalDataset(test_d, test_r, CONFIG['lookback'], CONFIG['pred_len'], mask_map, {})
    
    train_loader = DataLoader(train_set, batch_size=CONFIG['batch_size'], shuffle=True, drop_last=True)
    test_loader = DataLoader(test_set, batch_size=CONFIG['batch_size'], shuffle=False)
    
    # Initialize Model
    model = Causal_iTransformer(
        num_vars=train_d.shape[1],
        lookback_len=CONFIG['lookback'],
        pred_len=CONFIG['pred_len'],
        d_model=CONFIG['d_model'],
        n_heads=CONFIG['n_heads'],
        n_layers=CONFIG.get('n_layers', 3),
        dropout=CONFIG.get('dropout', 0.3)
    ).to(CONFIG['device'])
    
    optimizer = optim.Adam(model.parameters(), lr=CONFIG['lr'], weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=CONFIG['epochs'], eta_min=1e-4
    )
    criterion = DirectionalMSELoss(alpha=6.0) 
    
    # --- Training Loop ---
    print("\n>>> Start Training...")
    
    # 定义保存路径
    final_model_path = os.path.join(CONFIG['output_dir'], 'best_model.pt') # 即使是最后一次也通常命名为 best_model 以便后续调用
    scaler_path = os.path.join(CONFIG['output_dir'], 'scaler.pkl')

    for epoch in range(CONFIG['epochs']):
        model.train()
        train_loss = []
        
        for batch_x, batch_y, batch_masks in train_loader:
            batch_x = batch_x.to(CONFIG['device'])
            batch_y = batch_y.to(CONFIG['device'])
            batch_masks = batch_masks.to(CONFIG['device'])
            
            optimizer.zero_grad()
            outputs = model(batch_x, batch_masks)
            loss = criterion(outputs, batch_y)
            loss.backward()
            optimizer.step()
            train_loss.append(loss.item())
            
        scheduler.step()

        if (epoch+1) % 5 == 0:
            print(f"    Epoch {epoch+1}/{CONFIG['epochs']} | Loss: {np.mean(train_loss):.6f}")

    # ================= 【核心修改点：保存模型和Scaler】 =================
    print(f"\n>>> Saving Artifacts...")
    
    # 1. 保存模型权重
    torch.save(model.state_dict(), final_model_path)
    print(f"    [√] Model weights saved to: {final_model_path}")
    
    # 2. 保存 Scaler (非常重要！否则无法处理新数据)
    joblib.dump(scaler, scaler_path)
    print(f"    [√] Scaler saved to: {scaler_path}")
    # ==============================================================

    # --- Backtesting / Evaluation ---
    print("\n>>> Start Backtesting & Sharpe Calculation...")
    model.eval()
    preds = []
    trues = []
    
    with torch.no_grad():
        for batch_x, batch_y, batch_masks in test_loader:
            batch_x = batch_x.to(CONFIG['device'])
            batch_y = batch_y.to(CONFIG['device'])
            batch_masks = batch_masks.to(CONFIG['device'])
            
            outputs = model(batch_x, batch_masks)
            preds.append(outputs.detach().cpu().numpy())
            trues.append(batch_y.detach().cpu().numpy())
            
    preds = np.concatenate(preds, axis=0) 
    trues = np.concatenate(trues, axis=0)
    
    # ... [后续的回测逻辑保持不变] ...
    pred_t1_scaled = preds[:, 0, :]
    true_t1_scaled = trues[:, 0, :]
    
    pred_t1_real = scaler.inverse_transform(pred_t1_scaled)
    true_t1_real = scaler.inverse_transform(true_t1_scaled)
    
    target_idx = 0 
    pred_ret = pred_t1_real[:, target_idx]
    true_ret = true_t1_real[:, target_idx]

    # ... [后续的策略计算和绘图代码保持不变] ...
    # 为了完整性，这里简写后续逻辑
    position = np.sign(pred_ret) 
    cost_per_trade = 0.0005
    turnover = np.abs(position - np.roll(position, 1))
    turnover[0] = 0
    strategy_returns = position * true_ret - turnover * cost_per_trade
    
    # 简单的夏普计算
    if np.std(strategy_returns) == 0:
        sharpe = 0.0
    else:
        sharpe = np.sqrt(252) * np.mean(strategy_returns) / np.std(strategy_returns)

    cum_strategy_ret = np.cumsum(strategy_returns)
    cum_market_ret = np.cumsum(true_ret)

    print(f"\n========== RESULTS ==========")
    print(f"Annualized Sharpe Ratio: {sharpe:.4f}")
    print(f"Total Strategy Return: {cum_strategy_ret[-1]:.4f}")
    
    # 绘图
    plt.figure(figsize=(15, 10))
    plt.subplot(2, 1, 1)
    plt.plot(cum_market_ret, label='Buy & Hold (Market)', color='gray', linestyle='--')
    plt.plot(cum_strategy_ret, label=f'Model Strategy (Sharpe: {sharpe:.2f})', color='red')
    plt.title('Cumulative Returns (Backtest)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    plt.subplot(2, 1, 2)
    subset_len = min(150, len(true_ret))
    plt.plot(true_ret[:subset_len], label='Actual Return', alpha=0.6, color='blue')
    plt.plot(pred_ret[:subset_len], label='Predicted Return', alpha=0.8, color='orange')
    plt.title(f'Return Prediction (First {subset_len} days)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    plt.tight_layout()
    save_plot_path = os.path.join(CONFIG['output_dir'], 'backtest_sharpe_result.png')
    plt.savefig(save_plot_path)
    print(f">>> Plot saved to {save_plot_path}")

if __name__ == "__main__":
    main()
