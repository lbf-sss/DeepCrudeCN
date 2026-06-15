import torch
import torch.nn as nn
import numpy as np

class DyNOTEARS(nn.Module):
    def __init__(self, d, p=1):
        """
        d: 变量维度
        p: 滞后阶数 (Lag Order), 默认为1，建议设为 3~5 以捕捉遥感滞后
        """
        super().__init__()
        self.d = d
        self.p = p
        
        # W_inst: 瞬时因果矩阵 (Row -> Col), shape [d, d]
        # X_t = X_t @ W_inst
        self.W_inst = nn.Parameter(torch.zeros(d, d))
        
        # W_lags: 滞后因果矩阵, shape [d * p, d]
        # X_t = X_{t-1...t-p} @ W_lags
        # 每一行代表一个滞后变量 (例如: Inv_Impulse_Lag3)，每一列代表当前目标
        self.W_lags = nn.Parameter(torch.zeros(d * p, d))

        # 初始化参数 (稍微扰动以打破对称性)
        nn.init.uniform_(self.W_inst, -0.1, 0.1)
        nn.init.uniform_(self.W_lags, -0.1, 0.1)

        # 确保对角线为0 (自环约束) - 实际上 loss 会处理，这里作为辅助
        with torch.no_grad():
            self.W_inst.fill_diagonal_(0)

    def forward(self, X):
        # 仅用于简单的瞬时预测占位，实际逻辑在 loss 中
        return X @ self.W_inst

    def get_adj_matrices(self):
        return self.W_inst.detach().numpy(), self.W_lags.detach().numpy()

def dynotears_loss(model, X_curr, X_prev, lambda_w, lambda_a, prior_mask=None, physics_indices=None):
    """
    X_curr: [N, d] 当前时刻数据
    X_prev: [N, d * p] 历史时刻拼接数据
    physics_indices: dict, 例如 {'src': inv_idx, 'dst': price_idx}，用于强物理约束
    """
    W_inst = model.W_inst
    W_lags = model.W_lags
    
    # 1. 先验约束 (Masking) - 禁止不该连的线
    if prior_mask is not None:
        prior_mask_tensor = torch.tensor(prior_mask, dtype=torch.float32)
        loss_prior = torch.sum((W_inst * (1 - prior_mask_tensor)) ** 2)
    else:
        loss_prior = 0

    # 2. 物理符号约束 (Physics Sign Constraint) - [新增核心逻辑]
    # 强制要求 src -> dst 的系数必须为负 (Inventory -> Price)
    loss_physics = 0
    if physics_indices is not None:
        src_idx = physics_indices['src']
        dst_idx = physics_indices['dst']
        
        d = model.d
        p = model.p
        
        # 遍历所有滞后阶数 (Lag 1 to p)
        for k in range(p):
            # W_lags 的形状是 [d*p, d]
            # 行索引 = src_idx + (k * d)，代表第 k+1 阶滞后的 src 变量
            # 列索引 = dst_idx，代表当前时刻的目标变量
            weight = W_lags[src_idx + k*d, dst_idx]
            
            # 物理定律：库存增加 -> 价格下跌 (权重应为负)
            # 违规情况：权重 > 0
            # 惩罚项 = ReLU(weight)。如果是负数(符合物理)，ReLU输出0(无惩罚)；如果是正数，输出原值。
            loss_physics += torch.relu(weight)

    # 3. 结构方程重构误差 (Reconstruction Loss)
    # X_pred = X_curr @ W_inst + X_prev @ W_lags
    X_pred = torch.matmul(X_curr, W_inst) + torch.matmul(X_prev, W_lags)
    loss_mse = 0.5 / X_curr.shape[0] * torch.sum((X_curr - X_pred) ** 2)
    
    # 4. 无环约束 (Acyclicity) - 仅针对瞬时矩阵
    E = torch.matrix_exp(W_inst * W_inst)
    h_val = torch.trace(E) - model.d
    
    # 5. 稀疏性正则 (L1 Regularization)
    loss_l1 = lambda_w * (torch.sum(torch.abs(W_inst)) + torch.sum(torch.abs(W_lags)))
    
    # 总损失
    # 注意：这里给了 loss_physics 极高的权重 (10000.0)，确保物理定律不可违背
    loss = loss_mse + lambda_a * h_val + loss_l1 + 1000.0 * loss_prior + 10000.0 * loss_physics
    
    return loss, h_val