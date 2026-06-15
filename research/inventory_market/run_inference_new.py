import os
from pathlib import Path
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from sklearn.decomposition import PCA

MODULE_ROOT = Path(__file__).resolve().parent

# ======================================================
# 0. 全局配置
# ======================================================
CONFIG = {
    # === [修改这里] 请将下面的路径换成你实际的两个文件名 ===
    'FILE_LIST': [
        "/home/lbf/oiltank/Shandong_Dataset_Export/Shandong_Dataset_Export.tfrecord", 
        "/home/lbf/oiltank/Zhoushan_Dataset_Export/Zhoushan_Dataset_Export.tfrecord"
    ],
    
    'MODEL_PATH': str(MODULE_ROOT / "mae_oiltank_best.pth"),      # 模型权重路径
    'OUTPUT_CSV': str(MODULE_ROOT / "inventory_results_combined.csv"), # 结果保存文件名
    'IMG_SIZE': 64,        # 图片大小
    'CROP_SIZE': 10,       # 用于方向校正的参考区域大小
    'SMOOTH_WINDOW': 14,   # 移动平均窗口 (天)
    'Z_SCORE_THRESHOLD': 2.5 # 异常值剔除阈值
}

# 设置 TF 日志级别 (隐藏非错误信息)
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2' 
try:
    import tensorflow as tf
    # 强制 TensorFlow 不使用 GPU，防止与 PyTorch 抢显存
    tf.config.set_visible_devices([], 'GPU') 
except ImportError:
    print("错误: 需要安装 tensorflow 才能读取 TFRecord 数据")
    exit(1)

# ======================================================
# 1. 模型定义 (包含 forward_features)
# ======================================================
class OilTankMAE(nn.Module):
    def __init__(self, img_size=64, in_chans=4, embed_dim=256, mask_ratio=0.75):
        super().__init__()
        self.mask_ratio = mask_ratio
        self.patch_size = 8
        self.num_patches = (img_size // 8) ** 2
        self.in_chans = in_chans
        self.embed_dim = embed_dim
        
        # 1. Patch Embed
        self.patch_embed = nn.Conv2d(in_chans, embed_dim, kernel_size=8, stride=8)
        self.pos_embed = nn.Parameter(torch.zeros(1, self.num_patches, embed_dim))
        
        # 2. Encoder (注意：这里必须与训练代码保持一致，使用了 norm_first=True)
        encoder_layer = nn.TransformerEncoderLayer(d_model=embed_dim, nhead=4, dim_feedforward=512, batch_first=True, norm_first=True)
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=4)
        
        # 3. Decoder Components
        decoder_dim = 128
        self.enc_to_dec = nn.Linear(embed_dim, decoder_dim)
        self.mask_token = nn.Parameter(torch.zeros(1, 1, decoder_dim))
        self.decoder_pos_embed = nn.Parameter(torch.zeros(1, self.num_patches, decoder_dim))
        
        # 4. Decoder (同样使用 norm_first=True)
        decoder_layer = nn.TransformerEncoderLayer(d_model=decoder_dim, nhead=4, dim_feedforward=512, batch_first=True, norm_first=True)
        self.decoder = nn.TransformerEncoder(decoder_layer, num_layers=2)
        
        # 5. Head
        self.head = nn.Linear(decoder_dim, 8*8*in_chans)

    def unpatchify(self, x):
        """将 patch 序列还原为图片 (用于可视化)"""
        p = self.patch_size
        h = w = int(x.shape[1]**.5)
        x = x.reshape(shape=(x.shape[0], h, w, p, p, self.in_chans))
        x = torch.einsum('nhwpqc->nchpwq', x)
        imgs = x.reshape(shape=(x.shape[0], self.in_chans, h * p, h * p))
        return imgs

    def forward_features(self, x):
        """
        [核心功能] 方案三专用：只运行 Encoder，提取隐向量
        """
        # Embed
        patches = self.patch_embed(x).flatten(2).transpose(1, 2)
        patches = patches + self.pos_embed
        
        # Encoder (不进行 Masking，因为推理时我们要利用所有信息)
        latent = self.encoder(patches) # Output: [Batch, N_patches, Dim]
        
        # Global Average Pooling -> 得到 [Batch, Dim] 向量
        global_feat = latent.mean(dim=1) 
        
        return global_feat

    def forward_inference(self, x):
        """
        [演示功能] 用于 predict_inventory.py 的图像重构
        """
        # Embed
        patches = self.patch_embed(x).flatten(2).transpose(1, 2)
        patches = patches + self.pos_embed
        
        # Encode (无 Mask)
        latent = self.encoder(patches)
        
        # Decode
        latent = self.enc_to_dec(latent)
        x_full = latent + self.decoder_pos_embed
        decoded = self.decoder(x_full)
        pred_patches = self.head(decoded)
        
        return self.unpatchify(pred_patches)

# ======================================================
# 2. 数据读取器 (支持多个文件)
# ======================================================
def get_dataset_iterator(files, img_size=64):
    """
    files: 文件路径列表
    """
    if not files: 
        print("❌ 错误: 文件列表为空")
        return None
    
    # 检查文件是否存在
    valid_files = [f for f in files if os.path.exists(f)]
    if len(valid_files) != len(files):
        print(f"⚠️ 警告: 部分文件未找到，将只处理存在的 {len(valid_files)} 个文件。")
    
    if not valid_files:
        print("❌ 错误: 没有可用的文件。")
        return None

    print(f"正在加载以下数据文件:")
    for f in valid_files:
        print(f"  - {f}")

    feature_description = {
        'B4': tf.io.VarLenFeature(tf.float32),
        'B8': tf.io.VarLenFeature(tf.float32),
        'B11': tf.io.VarLenFeature(tf.float32),
        'B12': tf.io.VarLenFeature(tf.float32),
        'date_str': tf.io.FixedLenFeature([], tf.string, default_value=''), 
        'tank_id': tf.io.FixedLenFeature([], tf.string, default_value='')
    }

    def _parse(proto):
        parsed = tf.io.parse_single_example(proto, feature_description)
        def proc(k):
            val = tf.sparse.to_dense(parsed[k])
            l = tf.shape(val)[0]
            s = tf.cast(tf.sqrt(tf.cast(l, tf.float32)), tf.int32)
            val = tf.image.resize_with_crop_or_pad(tf.reshape(val, [s,s,1]), img_size, img_size)
            return tf.squeeze(val, axis=-1)
        
        img = tf.stack([proc('B4'), proc('B8'), proc('B11'), proc('B12')], axis=0) / 10000.0
        return img, parsed['date_str'], parsed['tank_id']

    # 自动判断压缩类型 (基于第一个文件)
    compression = 'GZIP' if valid_files[0].endswith('.gz') else None
    
    # 将列表传给 Dataset
    ds = tf.data.TFRecordDataset(valid_files, compression_type=compression)
    ds = ds.map(_parse)
    return ds.as_numpy_iterator()

# ======================================================
# 3. 核心逻辑：基于隐向量的库存计算
# ======================================================
def process_inventory_signal_deep(raw_results):
    """
    处理流程：
    1. 特征聚合 (256维向量日均)
    2. 高维 PCA 提取主成分
    3. 方向校正 (利用原始像素亮度做参考)
    4. 异常值剔除 (Z-Score)
    5. 鲁棒归一化 (Percentile Scaling) - [本次优化重点]
    6. 平滑滤波
    """
    # 转换为 DataFrame 方便按日期分组
    df = pd.DataFrame(raw_results)
    
    print(f"  - 原始记录数: {len(df)}")
    
    # 1. 按日期聚合
    daily_groups = df.groupby('date')
    
    dates = []
    avg_features = []
    avg_refs = []
    
    for date, group in daily_groups:
        dates.append(date)
        # 堆叠当天的特征向量并求均值 -> [256,]
        feats_stack = np.stack(group['features'].values)
        avg_features.append(np.mean(feats_stack, axis=0))
        # 聚合参考亮度
        avg_refs.append(group['raw_swir_ref'].mean())
        
    daily_df = pd.DataFrame({
        'date': dates,
        'raw_swir_ref': avg_refs
    })
    feature_matrix = np.array(avg_features) # [N_days, 256]
    
    print(f"  - 聚合后天数: {len(daily_df)}")

    # 2. 高维 PCA 降维
    # 标准化
    X_mean = np.mean(feature_matrix, axis=0)
    X_std = np.std(feature_matrix, axis=0) + 1e-8
    X_norm = (feature_matrix - X_mean) / X_std
    
    # 提取第一主成分 (Latent PC1)
    pca = PCA(n_components=1)
    inventory_index = pca.fit_transform(X_norm).flatten() 
    
    print(f"  - PCA 第一主成分解释方差比: {pca.explained_variance_ratio_[0]:.4f}")

    # 3. 方向自动校正
    # 计算 PC1 与 原始像素亮度的相关性
    ref_norm = (daily_df['raw_swir_ref'] - daily_df['raw_swir_ref'].mean())
    correlation = np.corrcoef(inventory_index, ref_norm)[0, 1]
    
    print(f"  - PC1 与 原始亮度相关系数: {correlation:.3f}")
    
    if correlation < 0:
        print(f"  [Info] 检测到 PCA 方向相反，正在自动翻转...")
        inventory_index = -inventory_index
    
    # 4. 异常值剔除 (基于 Z-Score)
    # 这步是为了剔除极其离谱的离群点
    idx_mean = inventory_index.mean()
    idx_std = inventory_index.std()
    mask = np.abs(inventory_index - idx_mean) <= CONFIG['Z_SCORE_THRESHOLD'] * idx_std
    
    # 应用 Mask
    daily_df['inventory_index'] = inventory_index
    daily_df = daily_df[mask].copy()
    print(f"  - 剔除异常值后剩余天数: {len(daily_df)}")

    # 5. [优化] 鲁棒归一化 (Robust Normalization)
    # 不使用 min/max，而是使用 2% 和 98% 分位数，防止极端值压缩曲线
    final_idx = daily_df['inventory_index'].values
    
    p_low = np.percentile(final_idx, 2)  # 第 2 百分位 (作为 0 分)
    p_high = np.percentile(final_idx, 98) # 第 98 百分位 (作为 100 分)
    
    print(f"  - 归一化截断阈值: Low={p_low:.2f}, High={p_high:.2f}")
    
    # 截断数据，使其落在 [p_low, p_high] 之间
    clipped_idx = np.clip(final_idx, p_low, p_high)
    
    # 归一化到 0-100
    norm_idx = (clipped_idx - p_low) / (p_high - p_low + 1e-8) * 100
    daily_df['inventory_index'] = norm_idx

    # 6. 平滑
    daily_df['inventory_smooth'] = daily_df['inventory_index'].rolling(
        window=CONFIG['SMOOTH_WINDOW'], center=True, min_periods=3
    ).mean()
    
    return daily_df

# ======================================================
# 4. 主函数
# ======================================================
def main():
    # A. 加载模型
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"正在加载模型至 {device}...")
    
    if not os.path.exists(CONFIG['MODEL_PATH']):
        print(f"❌ 错误: 找不到模型文件 {CONFIG['MODEL_PATH']}")
        return

    model = OilTankMAE(img_size=CONFIG['IMG_SIZE']).to(device)
    model.load_state_dict(torch.load(CONFIG['MODEL_PATH'], map_location=device))
    model.eval()

    # B. 推理
    # 传入文件列表
    iterator = get_dataset_iterator(CONFIG['FILE_LIST'], img_size=CONFIG['IMG_SIZE'])
    
    if iterator is None:
        print("程序终止。")
        return

    results = []
    
    # 计算参考区域坐标 (仅用于辅助方向校正)
    center = CONFIG['IMG_SIZE'] // 2
    half_crop = CONFIG['CROP_SIZE'] // 2
    start, end = center - half_crop, center + half_crop
    
    print("开始执行 Deep Latent Features 全量推理...")
    with torch.no_grad():
        for i, (img, date_bytes, tank_id_bytes) in enumerate(iterator):
            img_tensor = torch.from_numpy(img.copy()).unsqueeze(0).to(device)
            date_str = date_bytes.decode('utf-8')
            
            # --- [核心] 提取高维特征 ---
            # features: [1, 256]
            features = model.forward_features(img_tensor)
            feat_np = features.cpu().numpy().flatten()
            
            # --- [辅助] 提取原始像素亮度用于校正 ---
            raw_center = img[:, start:end, start:end]
            raw_swir_val = raw_center[2:4, :, :].mean() 
            
            results.append({
                'date': date_str,
                'features': feat_np,      
                'raw_swir_ref': raw_swir_val
            })

            if (i+1) % 100 == 0:
                print(f"已处理 {i+1} 条数据...", end='\r')

    # C. 数据处理
    print(f"\n提取完成，开始高维特征分析...")
    raw_df = pd.DataFrame(results) 
    raw_df['date'] = pd.to_datetime(raw_df['date'])
    raw_df = raw_df.sort_values('date')

    # 调用处理逻辑
    final_df = process_inventory_signal_deep(raw_df.to_dict('records'))
    
    # 保存结果
    final_df.to_csv(CONFIG['OUTPUT_CSV'], index=False)
    print(f"结果已保存至 {CONFIG['OUTPUT_CSV']}")
    
    # D. 绘图
    plt.figure(figsize=(14, 7))
    
    # 绘制原始 Index
    plt.scatter(final_df['date'], final_df['inventory_index'], 
                color='#999999', alpha=0.4, s=15, label='Daily Latent Index')
    
    # 绘制趋势线
    plt.plot(final_df['date'], final_df['inventory_smooth'], 
             color='#d62728', linewidth=2.5, label=f'Deep Trend ({CONFIG["SMOOTH_WINDOW"]}-day MA)')
    
    plt.title("Oil Inventory (Inverted from MAE Latent Space)", fontsize=16, pad=20)
    plt.ylabel("Relative Inventory Level (0-100)", fontsize=12)
    plt.xlabel("Date", fontsize=12)
    
    plt.gca().xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
    plt.gca().xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    plt.grid(True, which='major', alpha=0.3, linestyle='--')
    
    plt.legend(fontsize=12, loc='upper right')
    plt.tight_layout()
    plt.show()

if __name__ == "__main__":
    main()
