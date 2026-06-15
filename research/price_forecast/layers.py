import torch
import torch.nn as nn
import torch.nn.functional as F

class RevIN(nn.Module):
    """可逆实例归一化：解决非平稳性问题 (Non-stationarity)"""
    def __init__(self, num_features: int, eps=1e-5, affine=True):
        super(RevIN, self).__init__()
        self.num_features = num_features
        self.eps = eps
        self.affine = affine
        if self.affine:
            self._init_params()

    def _init_params(self):
        self.affine_weight = nn.Parameter(torch.ones(self.num_features))
        self.affine_bias = nn.Parameter(torch.zeros(self.num_features))

    def forward(self, x, mode:str):
        if mode == 'norm':
            self._get_statistics(x)
            x = self._normalize(x)
        elif mode == 'denorm':
            x = self._denormalize(x)
        else: raise NotImplementedError
        return x

    def _get_statistics(self, x):
        dim2reduce = tuple(range(1, x.ndim-1))
        self.mean = torch.mean(x, dim=dim2reduce, keepdim=True).detach()
        self.stdev = torch.sqrt(torch.var(x, dim=dim2reduce, keepdim=True, unbiased=False) + self.eps).detach()

    def _normalize(self, x):
        x = x - self.mean
        x = x / self.stdev
        if self.affine:
            x = x * self.affine_weight
            x = x + self.affine_bias
        return x

    def _denormalize(self, x):
        if self.affine:
            x = x - self.affine_bias
            x = x / (self.affine_weight + 1e-10)
        x = x * self.stdev
        x = x + self.mean
        return x

class CausalAttention(nn.Module):
    """
    支持外部因果掩码 (Causal Mask) 的注意力层
    Mask Shape: [Batch, N_Vars, N_Vars]
    """
    def __init__(self, d_model, n_heads, d_keys=None, d_values=None):
        super(CausalAttention, self).__init__()
        d_keys = d_keys or (d_model // n_heads)
        d_values = d_values or (d_model // n_heads)

        self.n_heads = n_heads
        self.d_keys = d_keys
        self.d_values = d_values

        self.query_projection = nn.Linear(d_model, n_heads * d_keys)
        self.key_projection = nn.Linear(d_model, n_heads * d_keys)
        self.value_projection = nn.Linear(d_model, n_heads * d_values)
        self.out_projection = nn.Linear(n_heads * d_values, d_model)

    def forward(self, queries, keys, values, attn_mask=None):
        B, L, _ = queries.shape
        H = self.n_heads

        Q = self.query_projection(queries).view(B, L, H, -1)
        K = self.key_projection(keys).view(B, L, H, -1)
        V = self.value_projection(values).view(B, L, H, -1)

        # Shape: [Batch, Heads, Vars, Vars]
        scores = torch.einsum("blhe,bshe->bhls", Q, K) / (self.d_keys ** 0.5)

        if attn_mask is not None:
            # attn_mask shape: [Batch, Vars, Vars] -> broadcast to [Batch, 1, Vars, Vars]
            # 1.0 = Allow, 0.0 = Block. 
            # We map 0.0 to -1e9 (mask out)
            mask_expanded = attn_mask.unsqueeze(1)
            scores = scores.masked_fill(mask_expanded == 0, -1e9)

        attn = torch.softmax(scores, dim=-1)
        
        # Output
        out = torch.einsum("bhls,bshd->blhd", attn, V)
        out = out.reshape(B, L, -1)
        return self.out_projection(out)