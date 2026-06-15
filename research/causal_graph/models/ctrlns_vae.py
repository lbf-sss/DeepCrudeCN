import torch
import torch.nn as nn
import torch.nn.functional as F

class GatedTransitionPrior(nn.Module):
    """
    稀疏转换模块：包含多个不同的转换模式（Regimes），
    由辅助变量 (Aux) 决定当前处于哪个模式。
    """
    def __init__(self, z_dim, aux_dim, num_regimes=3):
        super().__init__()
        self.num_regimes = num_regimes
        
        # 1. 门控网络：输入辅助变量(如政策冲击)，输出体制概率 (Softmax)
        self.gate = nn.Sequential(
            nn.Linear(aux_dim, 16),
            nn.ReLU(),
            nn.Linear(16, num_regimes),
            nn.Softmax(dim=1)
        )
        
        # 2. 专家转换网络：每个 Regime 对应一套独立的演变逻辑
        # 例如：Regime 0 (平稳), Regime 1 (战争), Regime 2 (衰退)
        self.transitions = nn.ModuleList([
            nn.Sequential(
                nn.Linear(z_dim, 16),
                nn.LeakyReLU(),
                nn.Linear(16, z_dim) # 输出预测的下一时刻 z_t
            ) for _ in range(num_regimes)
        ])

    def forward(self, z_prev, aux_t):
        """
        z_prev: 上一时刻的潜变量 z_{t-1}
        aux_t: 当前时刻的辅助变量 (Regime Indicators)
        """
        # 计算体制权重 [Batch, Num_Regimes]
        regime_weights = self.gate(aux_t)
        
        # 计算所有专家的预测
        expert_outputs = torch.stack([net(z_prev) for net in self.transitions], dim=1)
        
        # 加权求和得到最终预测的 z_t_prior
        # [Batch, 1, Regimes] * [Batch, Regimes, Z_dim] -> [Batch, Z_dim]
        z_prior = torch.sum(regime_weights.unsqueeze(-1) * expert_outputs, dim=1)
        
        return z_prior, regime_weights

class CtrlNS_VAE(nn.Module):
    def __init__(self, input_dim, z_dim, aux_dim, num_regimes=3):
        super().__init__()
        # Encoder: x_t -> z_t (后验)
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, 64),
            nn.ReLU(),
            nn.Linear(64, z_dim * 2) # Mu, LogVar
        )
        
        # Decoder: z_t -> x_t
        self.decoder = nn.Sequential(
            nn.Linear(z_dim, 64),
            nn.ReLU(),
            nn.Linear(64, input_dim)
        )
        
        # Sparse Transition Module
        self.transition = GatedTransitionPrior(z_dim, aux_dim, num_regimes)

    def reparameterize(self, mu, logvar):
        std = torch.exp(0.5 * logvar)
        eps = torch.randn_like(std)
        return mu + eps * std

    def forward(self, x, aux):
        # 1. Encode
        h = self.encoder(x)
        mu, logvar = h.chunk(2, dim=-1)
        z = self.reparameterize(mu, logvar)
        
        # 2. Decode (Reconstruction)
        x_recon = self.decoder(z)
        
        # 3. Transition (Predict z_t based on z_{t-1} and Aux)
        # 注意：这里做简单的错位预测用于计算 Loss
        z_prev = torch.roll(z, 1, dims=0) # Shift data for simplistic implementation
        z_prior_pred, regime_weights = self.transition(z_prev, aux)
        
        return x_recon, mu, logvar, z, z_prior_pred, regime_weights