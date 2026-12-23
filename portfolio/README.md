# 课程项目与算法实验

这里收录机器学习、计算机视觉、酒店数据分析和经典搜索算法的课程实践。项目与上层协作框架相互独立。C++ 作业在课程提供的框架上完成，保留了示例代码和实验入口。笔记本仅保留代码单元，未打包原始数据、视频、模型权重或历史输出。

## 机器学习

| 实验 | 实现与比较 | 运行输入 |
| --- | --- | --- |
| [回归与分类](ml/regression.ipynb) | 用 NumPy 实现线性回归、岭回归、逻辑回归，对照 scikit-learn | diabetes_train.csv、diabetes_test.csv、pendigit_train.csv、pendigit_test.csv |
| [支持向量机](ml/svm.ipynb) | 线性 SVM、决策边界与 RBF 核选参 | T1_data.csv、T2_data.csv，乳腺癌数据由 scikit-learn 加载 |
| [CIFAR-10 图像分类](ml/cifar10.ipynb) | 比较 CNN 与小型 ViT，考察正则化和位置嵌入 | torchvision 首次运行下载 CIFAR-10，需要训练时间和磁盘空间 |

## 计算机视觉

三份笔记本从 Jupyter 导出的 HTML 中恢复，省略原有媒体和页面脚本。

- [EfficientNetB0 层输出](vision/efficientnet.ipynb) 检查 MBConv 和末端卷积的特征图。原代码使用 weights=None，适合观察结构和张量形状，无法据此判断预训练模型学到了哪些语义。
- [稀疏光流跟踪](vision/optical-flow.ipynb) 用 Lucas–Kanade 法追踪特征点并绘制运动轨迹。运行前将 video_path 从默认的 EarthCam.mp4 改为本地视频路径，生成 Wingsuit_Analysis.mp4。
- [打印图案剪影](vision/silhouette.ipynb) 从 scikit-image 的宇航员样图提取轮廓、填充和加边框，输出 PNG 图案。

## 酒店预订分析

1. [清洗与房价回归](analytics/hotel.ipynb) 读取 hotel_bookings.csv，处理异常值及月份字段，写出 hotel_bookings_cleaned.csv。
2. [房价与取消预测](analytics/cancellation.ipynb) 在同一目录读取清洗结果，构建特征，用线性回归预测房价、逻辑回归预测取消。

## C++ 搜索与决策树

| 源码 | 观察重点 | 运行提示 |
| --- | --- | --- |
| [八数码](cpp/eight-puzzle/) | 广度优先、深度受限搜索和两种启发式搜索 | 依赖 Windows 头文件 |
| [N 皇后](cpp/n-queens/) | 回溯搜索和最小冲突策略 | main.cpp 默认运行回溯实验，可切换到 minConflictExperiment |
| [餐馆等位预测](cpp/id3/) | 信息增益与决策树划分 | 按 DecisionTreeFramework.cpp 内的 csvPath 准备训练表 |

在 Windows 的 MinGW 环境中进入对应源码目录，用 PowerShell 编译每个项目。

~~~powershell
g++ -std=c++17 (Get-ChildItem *.cpp).FullName -o demo.exe
.\demo.exe
~~~

## 笔记本运行环境

在 Jupyter 中以各笔记本所在目录为工作目录，准备相应输入后按顺序执行。数据分析使用 NumPy、pandas、Matplotlib、Seaborn 和 scikit-learn。深度学习实验分别使用 PyTorch 与 torchvision 或 TensorFlow/Keras。图像处理另用 OpenCV 和 scikit-image。建议为两套深度学习环境分别配置内核。

发布前已检查 Python 代码单元语法和 C++ 源文件语法。未重新训练模型或复现实验指标。
