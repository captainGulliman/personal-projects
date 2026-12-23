# 机器学习

| 实验 | 实现与比较 | 运行输入 |
| --- | --- | --- |
| [回归与分类](Linear-and-Logistic-Regression/regression.ipynb) | 用 NumPy 实现线性回归、岭回归、逻辑回归，对照 scikit-learn | diabetes_train.csv、diabetes_test.csv、pendigit_train.csv、pendigit_test.csv |
| [支持向量机](Support-Vector-Machine/svm.ipynb) | 线性 SVM、决策边界与 RBF 核选参 | T1_data.csv、T2_data.csv，乳腺癌数据由 scikit-learn 加载 |
| [CIFAR-10 图像分类](CNN-and-ViT/cifar10.ipynb) | 比较 CNN 与小型 ViT，考察正则化和位置嵌入 | torchvision 首次运行下载 CIFAR-10，需要训练时间和磁盘空间 |

## 笔记本运行环境

在 Jupyter 中以各笔记本所在目录为工作目录，准备相应输入后按顺序执行。数据分析使用 NumPy、pandas、Matplotlib、Seaborn 和 scikit-learn。深度学习实验分别使用 PyTorch 与 torchvision 或 TensorFlow/Keras。图像处理另用 OpenCV 和 scikit-image。
