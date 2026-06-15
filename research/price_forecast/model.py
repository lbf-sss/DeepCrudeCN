import torch
import torch.nn as nn
import torch.nn.functional as F
from layers import RevIN, CausalAttention

class Causal_iTransformer(nn.Module):
    def __init__(self, num_vars, lookback_len, pred_len, d_model=256, n_heads=4, n_layers=2, dropout=0.1):
        super(Causal_iTransformer, self).__init__()
        self.pred_len = pred_len
        self.lookback_len = lookback_len
        self.num_vars = num_vars

        # 1. Reversible Instance Normalization
        self.revin = RevIN(num_vars)

        # 2. Embedding: Time series -> Vector (Inverted)
        # 将每个变量的 [Lookback] 长度的时间序列映射为 [d_model] 的向量
        self.enc_embedding = nn.Linear(lookback_len, d_model)
        self.dropout = nn.Dropout(dropout)

        # 3. Encoder: Causal Attention
        # 注意：这里我们只用一层自定义 Attention，或者多层
        self.layers = nn.ModuleList([
            nn.ModuleList([
                CausalAttention(d_model, n_heads),
                nn.Linear(d_model, d_model * 2),
                nn.Linear(d_model * 2, d_model),
                nn.LayerNorm(d_model),
                nn.LayerNorm(d_model)
            ]) for _ in range(n_layers)
        ])

        # 4. Projection Head: Vector -> Prediction
        self.projection = nn.Linear(d_model, pred_len)
        
        # 5. [关键] 线性残差连接 (Linear Residual)
        # 这是一个简单的 AR (Auto-Regressive) 模块，绕过 Attention Mask
        # 保证在 Regime 0 (因果图切断价格时)，模型依然能记住昨天的价格
        self.linear_skip = nn.Sequential(
            nn.Linear(lookback_len, pred_len), # [新增] 给残差加 Dropout，防止过拟合
        )

    def forward(self, x, causal_masks):
        """
        x: [Batch, Lookback, Vars]
        causal_masks: [Batch, Vars, Vars] (来自 Module A)
        """
        # --- 1. RevIN Normalization ---
        x = self.revin(x, 'norm')

        # --- 2. Linear Skip Calculation (on normalized data) ---
        # [Batch, Lookback, Vars] -> permute -> [Batch, Vars, Lookback]
        skip_out = self.linear_skip(x.permute(0, 2, 1)).permute(0, 2, 1)

        # --- 3. iTransformer Embedding ---
        # Input: [Batch, Lookback, Vars]
        # Permute to: [Batch, Vars, Lookback] for Inverted Embedding
        x_enc = self.enc_embedding(x.permute(0, 2, 1)) 
        # x_enc Shape: [Batch, Vars, d_model]
        
        # --- 4. Encoder Blocks with Causal Mask ---
        for attn_layer, ff1, ff2, ln1, ln2 in self.layers:
            # Self Attention (Variate-wise)
            # Query=Key=Value=x_enc
            new_x = attn_layer(x_enc, x_enc, x_enc, attn_mask=causal_masks)
            x_enc = ln1(x_enc + self.dropout(new_x))
            
            # Feed Forward
            out = ff2(F.gelu(ff1(x_enc)))
            x_enc = ln2(x_enc + self.dropout(out))

        # --- 5. Output Projection ---
        # [Batch, Vars, d_model] -> [Batch, Vars, Pred_Len]
        enc_out = self.projection(x_enc)
        
        # Permute back to [Batch, Pred_Len, Vars]
        enc_out = enc_out.permute(0, 2, 1)

        # --- 6. Combine & Denorm ---
        # 混合 Attention 结果和 Linear Skip 结果
        final_out = enc_out + skip_out
        
        final_out = self.revin(final_out, 'denorm')
        
        return final_out