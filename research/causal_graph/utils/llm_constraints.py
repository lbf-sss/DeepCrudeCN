import numpy as np

def get_domain_mask(cols):
    d = len(cols)
    mask = np.ones((d, d))
    idx = {name: i for i, name in enumerate(cols)}
    
    # --- 强物理约束 ---
    
    # 1. 价格不能导致物理库存变化 (瞬时)
    # 理由：即便价格暴跌，油轮卸货入库也需要时间，不可能当天完成
    if 'Price_SC' in idx and 'Inv_Velocity' in idx:
        mask[idx['Price_SC'], idx['Inv_Velocity']] = 0
        
    # 2. 汇率通常是外生变量 (对于原油期货而言)
    # 禁止内生变量反向影响汇率 (除非你是央行)
    if 'USD_CNY' in idx:
        for c in cols:
            if c != 'USD_CNY':
                mask[idx[c], idx['USD_CNY']] = 0

    np.fill_diagonal(mask, 0)
    return mask