# C++ 搜索与决策树

| 源码 | 观察重点 | 运行提示 |
| --- | --- | --- |
| [八数码](Eight-Puzzle/) | 广度优先、深度受限搜索和两种启发式搜索 | 依赖 Windows 头文件 |
| [N 皇后](N-Queens/) | 回溯搜索和最小冲突策略 | main.cpp 默认运行回溯实验，可切换到 minConflictExperiment |
| [餐馆等位预测](ID3-Decision-Tree/) | 信息增益与决策树划分 | 按 DecisionTreeFramework.cpp 内的 csvPath 准备训练表 |

这些作业以课程提供的框架为基础，保留了示例代码。

在 Windows 的 MinGW 环境中进入对应源码目录，用 PowerShell 编译每个项目。

~~~powershell
g++ -std=c++17 (Get-ChildItem *.cpp).FullName -o demo.exe
.\demo.exe
~~~
