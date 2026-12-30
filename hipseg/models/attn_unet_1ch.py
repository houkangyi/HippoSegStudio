# -*- mode: python ; coding: utf-8 -*-
"""旧版单通道 Attention U-Net（best_model.pth 对应结构）。

该权重由原工程 src/model.py::create_model 构建：
MONAI AttentionUnet(channels=(16,32,64,128), strides=(2,2,2))，
并把 BatchNorm 替换为 InstanceNorm。这里保持完全一致以便直接加载。
"""
import torch.nn as nn
from monai.networks.nets import AttentionUnet


def build_attnunet_1ch() -> AttentionUnet:
    model = AttentionUnet(
        spatial_dims=2,
        in_channels=1,
        out_channels=2,
        channels=(16, 32, 64, 128),
        strides=(2, 2, 2),
        dropout=0.0,
    )

    def replace_bn(module):
        for name, child in module.named_children():
            if isinstance(child, nn.BatchNorm2d):
                setattr(module, name, nn.InstanceNorm2d(child.num_features, affine=True))
            else:
                replace_bn(child)

    replace_bn(model)
    return model
