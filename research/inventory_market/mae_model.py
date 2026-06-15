import os
import glob
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import IterableDataset, DataLoader
import math
import random
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parent

# ======================================================
# 0. 全局配置与环境
# ======================================================
# 【修改这里】填入你的两份数据所在的文件夹路径
DATA_SOURCES = [
    "Shandong_Dataset_Export_new",      # 第一个数据文件夹
    "Zhoushan_Dataset_Export"    # 第二个数据文件夹 (请修改为实际路径)
]

BATCH_SIZE = 64        
BASE_LR = 1.5e-4       
EPOCHS = 200
IMG_SIZE = 64
PATCH_SIZE = 8
MODEL_SAVE_NAME = str(MODULE_ROOT / "mae_oiltank_best.pth")

# 设置 TF 日志
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2' 
try:
    import tensorflow as tf
    tf.config.set_visible_devices([], 'GPU') 
except ImportError:
    print("需要安装 tensorflow (pip install tensorflow)")
    exit(1)

# ======================================================
# 1. 数据加载器 (支持多源数据合并)
# ======================================================
class OilTankTFRecordDataset(IterableDataset):
    def __init__(self, data_sources, img_size=64, shuffle_buffer=4096):
        """
        data_sources: 包含文件夹路径的列表
        """
        self.img_size = img_size
        self.shuffle_buffer = shuffle_buffer
        self.files = []
        
        # 1. 遍历所有源，收集所有 .tfrecord 文件
        print(f"正在扫描数据源...")
        for source in data_sources:
            # 兼容目录路径和具体文件路径
            if os.path.isdir(source):
                pattern = os.path.join(source, "*.tfrecord*")
            else:
                pattern = source
                
            found_files = glob.glob(pattern)
            print(f"  -> 在 '{source}' 找到 {len(found_files)} 个文件")
            self.files.extend(found_files)
            
        if not self.files:
            print("❌ 错误: 未找到任何数据文件！")
        else:
            # 2. 这里的 Shuffle 很重要：确保两份数据混在一起训练
            # 否则模型会先学数据A再学数据B，导致"灾难性遗忘"
            random.shuffle(self.files)
            print(f"✅ 总计加载 {len(self.files)} 个文件 (已混合打乱)")

        self.feature_description = {
            'B4': tf.io.VarLenFeature(tf.float32),
            'B8': tf.io.VarLenFeature(tf.float32),
            'B11': tf.io.VarLenFeature(tf.float32),
            'B12': tf.io.VarLenFeature(tf.float32),
            # 如果部分数据没有QA60，可能需要做额外兼容，这里假设都有
            'QA60': tf.io.VarLenFeature(tf.float32),
        }

    def _parse_function(self, example_proto):
        parsed = tf.io.parse_single_example(example_proto, self.feature_description)
        def process_band(key):
            val = tf.sparse.to_dense(parsed[key])
            length = tf.shape(val)[0]
            side = tf.cast(tf.sqrt(tf.cast(length, tf.float32)), tf.int32)
            val_2d = tf.reshape(val, [side, side, 1])
            val_fixed = tf.image.resize_with_crop_or_pad(val_2d, self.img_size, self.img_size)
            return tf.squeeze(val_fixed, axis=-1)

        img = tf.stack([process_band('B4'), process_band('B8'), 
                        process_band('B11'), process_band('B12')], axis=0)
        
        # 数值截断与归一化
        img = tf.clip_by_value(img / 10000.0, 0.0, 1.0)
        return img

    def __iter__(self):
        if not self.files: return
        
        # 假设所有文件压缩格式一致 (通常都是GZIP)
        # 如果一份是GZIP一份不是，这里会报错。建议统一格式。
        compression = 'GZIP' if self.files[0].endswith('.gz') else None
        
        # 将文件列表传给 TFRecordDataset，它会自动串联读取
        dataset = tf.data.TFRecordDataset(self.files, compression_type=compression)
        
        # 这里的 shuffle 是对 record 级别的打乱
        dataset = dataset.shuffle(self.shuffle_buffer)
        dataset = dataset.map(self._parse_function, num_parallel_calls=tf.data.AUTOTUNE)
        dataset = dataset.batch(1)
        dataset = dataset.prefetch(tf.data.AUTOTUNE)
        
        iterator = dataset.as_numpy_iterator()
        
        for img in iterator:
            yield torch.from_numpy(img[0].copy())

# ======================================================
# 2. 模型定义 (保持优化版结构)
# ======================================================
class OilTankMAE(nn.Module):
    def __init__(self, img_size=64, in_chans=4, embed_dim=256, mask_ratio=0.75):
        super().__init__()
        self.mask_ratio = mask_ratio
        self.patch_size = 8
        self.num_patches = (img_size // 8) ** 2
        self.embed_dim = embed_dim
        
        self.patch_embed = nn.Conv2d(in_chans, embed_dim, kernel_size=8, stride=8)
        self.pos_embed = nn.Parameter(torch.zeros(1, self.num_patches, embed_dim))
        
        # 这里的 norm_first=True 非常关键
        encoder_layer = nn.TransformerEncoderLayer(d_model=embed_dim, nhead=4, dim_feedforward=512, batch_first=True, norm_first=True)
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=4)
        
        decoder_dim = 128
        self.enc_to_dec = nn.Linear(embed_dim, decoder_dim)
        self.mask_token = nn.Parameter(torch.zeros(1, 1, decoder_dim))
        self.decoder_pos_embed = nn.Parameter(torch.zeros(1, self.num_patches, decoder_dim))
        
        decoder_layer = nn.TransformerEncoderLayer(d_model=decoder_dim, nhead=4, dim_feedforward=512, batch_first=True, norm_first=True)
        self.decoder = nn.TransformerEncoder(decoder_layer, num_layers=2)
        
        self.head = nn.Linear(decoder_dim, 8*8*in_chans)
        
        self.initialize_weights()

    def initialize_weights(self):
        torch.nn.init.normal_(self.pos_embed, std=.02)
        torch.nn.init.normal_(self.decoder_pos_embed, std=.02)
        torch.nn.init.normal_(self.mask_token, std=.02)
        self.apply(self._init_weights)

    def _init_weights(self, m):
        if isinstance(m, nn.Linear):
            torch.nn.init.xavier_uniform_(m.weight)
            if isinstance(m, nn.Linear) and m.bias is not None:
                nn.init.constant_(m.bias, 0)
        elif isinstance(m, nn.LayerNorm):
            nn.init.constant_(m.bias, 0)
            nn.init.constant_(m.weight, 1.0)

    def patchify(self, imgs):
        p = self.patch_size
        h = w = imgs.shape[2] // p
        x = imgs.reshape(shape=(imgs.shape[0], imgs.shape[1], h, p, w, p))
        x = torch.einsum('nchpwq->nhwpqc', x)
        x = x.reshape(shape=(imgs.shape[0], h * w, p**2 * imgs.shape[1]))
        return x

    def forward(self, x):
        target = self.patchify(x)
        
        # Embed
        patches = self.patch_embed(x).flatten(2).transpose(1, 2)
        patches = patches + self.pos_embed
        
        B, N, D = patches.shape
        len_keep = int(N * (1 - self.mask_ratio))
        
        # Masking
        noise = torch.rand(B, N, device=x.device)
        ids_shuffle = torch.argsort(noise, dim=1)
        ids_restore = torch.argsort(ids_shuffle, dim=1)
        
        ids_keep = ids_shuffle[:, :len_keep]
        x_masked = torch.gather(patches, dim=1, index=ids_keep.unsqueeze(-1).repeat(1, 1, D))
        
        # Encode
        latent = self.encoder(x_masked)
        
        # Decode
        latent = self.enc_to_dec(latent)
        mask_tokens = self.mask_token.repeat(B, N - len_keep, 1)
        x_full_vis = torch.cat([latent, mask_tokens], dim=1)
        x_full = torch.gather(x_full_vis, dim=1, index=ids_restore.unsqueeze(-1).repeat(1, 1, decoder_dim:=128))
        x_full = x_full + self.decoder_pos_embed
        
        decoded = self.decoder(x_full)
        pred = self.head(decoded)
        
        # Mask calculation for Loss
        mask = torch.ones([B, N], device=x.device)
        mask[:, :len_keep] = 0
        mask = torch.gather(mask, dim=1, index=ids_restore)
        
        return pred, target, mask

# ======================================================
# 3. 训练主流程
# ======================================================
def train():
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"🚀 开始多源数据训练! 设备: {device}")
    
    scaler = torch.cuda.amp.GradScaler(enabled=(device.type == 'cuda'))

    # 初始化数据集，传入列表
    dataset = OilTankTFRecordDataset(DATA_SOURCES, img_size=IMG_SIZE)
    
    if not dataset.files:
        print("❌ 程序终止：无可用数据文件。")
        return

    dataloader = DataLoader(dataset, batch_size=BATCH_SIZE, num_workers=0, pin_memory=True)
    
    model = OilTankMAE(img_size=IMG_SIZE).to(device)
    
    optimizer = optim.AdamW(model.parameters(), lr=BASE_LR, betas=(0.9, 0.95), weight_decay=0.05)
    scheduler = optim.lr_scheduler.CosineAnnealingWarmRestarts(optimizer, T_0=20, T_mult=2)

    best_loss = float('inf')
    model.train()
    
    print(f"\n开始 {EPOCHS} 轮训练 (Mixed Precision)...")
    
    for epoch in range(EPOCHS):
        total_loss = 0
        steps = 0
        optimizer.zero_grad()
        
        # 迭代数据
        for imgs in dataloader:
            imgs = imgs.to(device, non_blocking=True)
            
            with torch.cuda.amp.autocast(enabled=(device.type == 'cuda')):
                pred, target, mask = model(imgs)
                
                # 计算 Loss (只计算被 Mask 的部分)
                loss = (pred - target) ** 2
                loss = loss.mean(dim=-1)
                loss = (loss * mask).sum() / mask.sum()
            
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad()
            
            total_loss += loss.item()
            steps += 1
            
            if steps % 20 == 0:
                print(f"  [Epoch {epoch+1}] Step {steps}, Loss: {loss.item():.5f}, LR: {optimizer.param_groups[0]['lr']:.6f}", end='\r')
        
        scheduler.step()
        
        # 防止空数据导致的除0错误
        avg_loss = total_loss / max(1, steps)
        print(f"\n✅ Epoch {epoch+1} 完成. Avg Loss: {avg_loss:.5f}")
        
        if avg_loss < best_loss:
            best_loss = avg_loss
            torch.save(model.state_dict(), MODEL_SAVE_NAME)
            print(f"  ⭐ 最佳模型已保存 ({avg_loss:.5f})")

if __name__ == "__main__":
    train()
