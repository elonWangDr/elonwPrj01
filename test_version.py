import torch
import numpy as np

print("Python 版本：", __import__('sys').version_info[:3])
print("PyTorch 版本：", torch.__version__)
print("CUDA 可用：", torch.cuda.is_available())
print("NumPy 版本：", np.__version__)