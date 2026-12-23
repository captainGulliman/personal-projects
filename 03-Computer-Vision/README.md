# 计算机视觉



- [EfficientNetB0 层输出](EfficientNet-Visualization/efficientnet.ipynb) 检查 MBConv 和末端卷积的特征图。原代码使用 weights=None，适合观察结构和张量形状，无法据此判断预训练模型学到了哪些语义。
- [稀疏光流跟踪](Optical-Flow-Tracking/optical-flow.ipynb) 用 Lucas–Kanade 法追踪特征点并绘制运动轨迹。运行前将 video_path 从默认的 EarthCam.mp4 改为本地视频路径，生成 Wingsuit_Analysis.mp4。
- [打印图案剪影](3D-Printing-Pattern/silhouette.ipynb) 从 scikit-image 的宇航员样图提取轮廓、填充和加边框，输出 PNG 图案。

## 笔记本运行环境

在 Jupyter 中以各笔记本所在目录为工作目录，准备相应输入后按顺序执行。数据分析使用 NumPy、pandas、Matplotlib、Seaborn 和 scikit-learn。深度学习实验分别使用 PyTorch 与 torchvision 或 TensorFlow/Keras。图像处理另用 OpenCV 和 scikit-image。
