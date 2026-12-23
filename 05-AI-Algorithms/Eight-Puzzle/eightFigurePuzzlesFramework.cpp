#include <time.h>
#include <windows.h>
#include <iostream>
#include <map>
#include <queue>
#include <vector>
#include <climits>
#include <cstdlib>
#include "eightFigurePuzzles.h"

using namespace std;

//用于记录当前状态是否被访问过。
map<int, int> visited;

//深度有限搜索，用于限制深度。
#define MAX_DEPTH 20

//openList与closeList用于A*搜索。
vector<PUZZLE_NODE> closeList;
vector<PUZZLE_NODE> openList;

//广度优先搜索
int* binaryFirstSearch(PUZZLE_NODE initialNode, PUZZLE_NODE objPuzzleNode) {
    //result[0] 1:correct;0:wrong
    //result[1] 步数 steps
    int* result = new int[2]{0, 0};
    /*
      广度优先搜索（Breadth‐First Search，BFS）
      使用一个队列来按层次遍历状态空间。每次从队列头取出一个结点，
      检查是否到达目标状态；如果未到达，则扩展其所有后继状态，
      并将未访问过的后继状态加入队列。depth 字段表示从起始状态到当前状态的步数。
    */

    // 将初始节点深度设为0并加入队列
    std::queue<PUZZLE_NODE> q;
    initialNode.depth = 0;
    q.push(initialNode);

    // BFS核心循环
    while (!q.empty()) {
        PUZZLE_NODE current = q.front();
        q.pop();

        // 如果已经达到目标状态，返回成功以及步数
        if (checkObject(current, objPuzzleNode)) {
            result[0] = 1;
            result[1] = current.depth;
            return result;
        }

        // 标记当前状态已访问
        visited[visitedNum(current)] = 1;

        // 如果该节点的下一步动作列表为空，则初始化它
        if (current.nextActionList.size() == 0) {
            current = updatePuzzleNodeActionList(current);
        }

        // 遍历可执行动作以生成后继状态
        for (size_t i = 0; i < current.nextActionList.size(); ++i) {
            // 生成新状态
            PUZZLE_NODE next = moveToPuzzleNode(current.nextActionList[i], current);
            // 复制前驱动作列表以便能够回溯路径（虽然 BFS 函数不打印，但保持一致性）
            if (!current.precedeActionList.empty()) {
                next.precedeActionList = current.precedeActionList;
            }
            next.precedeActionList.push_back(current.nextActionList[i]);
            next.depth = current.depth + 1;
            // 如果该状态未被访问过，则加入队列
            if (visited[visitedNum(next)] != 1) {
                q.push(next);
            }
        }
    }
    // 如果队列为空仍未找到目标状态，说明失败
    result[0] = 0;
    result[1] = 0;
    return result;
}

//深度有限搜索
int* depthFirstSearch(PUZZLE_NODE initialNode, PUZZLE_NODE objPuzzleNode) {
    //result[0] 1:correct;0:wrong
    //result[1] 步数 steps
    int* result = new int[2]{0, 0};
    /*
      深度有限搜索（Depth‐Limited Search）
      使用栈实现的深度优先遍历，在展开过程中限制最大深度，避免状态空间过深。
      结点的 depth 字段用于记录当前深度，超过最大深度的结点不再展开。
    */
    // 使用 vector 模拟栈结构；back() 表示栈顶
    std::vector<PUZZLE_NODE> stack;
    initialNode.depth = 0;
    stack.push_back(initialNode);

    while (!stack.empty()) {
        // 取出栈顶元素并弹出
        PUZZLE_NODE current = stack.back();
        stack.pop_back();

        // 如果当前状态是目标状态，返回结果
        if (checkObject(current, objPuzzleNode)) {
            result[0] = 1;
            result[1] = current.depth;
            return result;
        }

        // 如果到达最大深度则不再展开该状态
        if (current.depth >= MAX_DEPTH) {
            continue;
        }

        // 标记当前状态已访问
        visited[visitedNum(current)] = 1;

        // 初始化动作列表
        if (current.nextActionList.size() == 0) {
            current = updatePuzzleNodeActionList(current);
        }

        // 遍历当前节点的动作，从后向前压栈，保证按照定义顺序深度优先
        for (int i = static_cast<int>(current.nextActionList.size()) - 1; i >= 0; --i) {
            PUZZLE_NODE next = moveToPuzzleNode(current.nextActionList[i], current);
            // 复制前驱动作序列
            if (!current.precedeActionList.empty()) {
                next.precedeActionList = current.precedeActionList;
            }
            next.precedeActionList.push_back(current.nextActionList[i]);
            next.depth = current.depth + 1;
            // 仅当未访问过时入栈
            if (visited[visitedNum(next)] != 1) {
                stack.push_back(next);
            }
        }
    }
    // 如果栈为空仍未找到目标状态，则失败
    result[0] = 0;
    result[1] = 0;
    return result;
}

//启发式搜索1
int* heuristicSearchInformedByIncorrectNum(PUZZLE_NODE initialNode, PUZZLE_NODE objPuzzleNode) {
    //result[0] 1:correct;0:wrong
    //result[1] 步数 steps
    int* result = new int[2]{0, 0};
    /*
      启发式搜索1：采用不正确位置的数码个数作为启发式函数（Hamming 距离）。
      使用 A* 算法框架，评估函数 f(n) = g(n) + h(n)，其中 g(n) 为已走步数，即 depth，
      h(n) 为当前状态与目标状态在位置上不一致的数码数量。
    */

    // 清空 openList 与 closeList，用于当前搜索
    openList.clear();
    closeList.clear();

    // 初始化
    initialNode.depth = 0;
    openList.push_back(initialNode);

    // 定义用于计算 Hamming 距离的 lambda
    auto hammingDistance = [&](const PUZZLE_NODE& node) {
        int diff = 0;
        for (int i = 0; i < 3; ++i) {
            for (int j = 0; j < 3; ++j) {
                int idx = i * 3 + j;
                if (node.puzzle[idx].puzzleId != objPuzzleNode.puzzle[idx].puzzleId) {
                    // 不计算空格和位置相同的情况
                    if (node.puzzle[idx].puzzleId != 0) {
                        diff++;
                    }
                }
            }
        }
        return diff;
    };

    while (!openList.empty()) {
        // 找到 f 值最小的节点索引
        int bestIndex = 0;
        int minF = INT_MAX;
        for (size_t i = 0; i < openList.size(); ++i) {
            int g = openList[i].depth;
            int h = hammingDistance(openList[i]);
            int f = g + h;
            if (f < minF) {
                minF = f;
                bestIndex = static_cast<int>(i);
            }
        }
        // 取出最佳节点
        PUZZLE_NODE current = openList[bestIndex];
        openList.erase(openList.begin() + bestIndex);

        // 如果找到目标状态，返回结果
        if (checkObject(current, objPuzzleNode)) {
            result[0] = 1;
            result[1] = current.depth;
            return result;
        }

        // 将当前节点加入 closeList
        closeList.push_back(current);
        // 标记已访问
        visited[visitedNum(current)] = 1;

        // 初始化动作列表
        if (current.nextActionList.size() == 0) {
            current = updatePuzzleNodeActionList(current);
        }

        // 扩展当前节点的后继节点
        for (size_t i = 0; i < current.nextActionList.size(); ++i) {
            PUZZLE_NODE next = moveToPuzzleNode(current.nextActionList[i], current);
            // 复制前驱动作列表
            if (!current.precedeActionList.empty()) {
                next.precedeActionList = current.precedeActionList;
            }
            next.precedeActionList.push_back(current.nextActionList[i]);
            next.depth = current.depth + 1;
            // 如果未被访问过，则加入 openList
            if (visited[visitedNum(next)] != 1) {
                openList.push_back(next);
            }
        }
    }
    // 如果搜索完成仍未找到，则失败
    result[0] = 0;
    result[1] = 0;
    return result;
}

//启发式搜素2
int* heuristicSearchInformedByManhattonDis(PUZZLE_NODE initialNode, PUZZLE_NODE objPuzzleNode) {
    //result[0] 1:correct;0:wrong
    //result[1] 步数 steps
    int* result = new int[2]{0, 0};
    /*
      启发式搜索2：采用所有数码到其目标位置的曼哈顿距离之和作为启发式函数。
      使用 A* 算法，评估函数 f(n) = g(n) + h(n)，其中 g(n) 是当前深度，
      h(n) 是曼哈顿距离（除空格外的每个数码距离目标位置的列和行差之和）。
    */

    // 清空 openList 与 closeList
    openList.clear();
    closeList.clear();

    // 初始化
    initialNode.depth = 0;
    openList.push_back(initialNode);

    // 定义用于计算曼哈顿距离的 lambda
    auto manhattanDistance = [&](const PUZZLE_NODE& node) {
        int dist = 0;
        for (int idx = 0; idx < 9; ++idx) {
            int id = node.puzzle[idx].puzzleId;
            // 忽略空格
            if (id == 0) continue;
            // 当前位置
            int x = node.puzzle[idx].xPosition;
            int y = node.puzzle[idx].yPosition;
            // 目标位置
            int goalX = id / 3;
            int goalY = id % 3;
            dist += abs(x - goalX) + abs(y - goalY);
        }
        return dist;
    };

    while (!openList.empty()) {
        // 找到 f 值最小的节点索引
        int bestIndex = 0;
        int minF = INT_MAX;
        for (size_t i = 0; i < openList.size(); ++i) {
            int g = openList[i].depth;
            int h = manhattanDistance(openList[i]);
            int f = g + h;
            if (f < minF) {
                minF = f;
                bestIndex = static_cast<int>(i);
            }
        }
        // 取出最佳节点
        PUZZLE_NODE current = openList[bestIndex];
        openList.erase(openList.begin() + bestIndex);

        // 如果当前节点是目标状态，返回结果
        if (checkObject(current, objPuzzleNode)) {
            result[0] = 1;
            result[1] = current.depth;
            return result;
        }

        // 将当前节点加入 closeList
        closeList.push_back(current);
        // 标记已访问
        visited[visitedNum(current)] = 1;

        // 初始化动作列表
        if (current.nextActionList.size() == 0) {
            current = updatePuzzleNodeActionList(current);
        }

        // 扩展后继
        for (size_t i = 0; i < current.nextActionList.size(); ++i) {
            PUZZLE_NODE next = moveToPuzzleNode(current.nextActionList[i], current);
            // 复制前驱动作列表
            if (!current.precedeActionList.empty()) {
                next.precedeActionList = current.precedeActionList;
            }
            next.precedeActionList.push_back(current.nextActionList[i]);
            next.depth = current.depth + 1;
            // 未访问则加入 openList
            if (visited[visitedNum(next)] != 1) {
                openList.push_back(next);
            }
        }
    }
    // 如果没有找到目标状态，返回失败
    result[0] = 0;
    result[1] = 0;
    return result;
}

//广度优先搜索
int* binaryFirstSearchDemo(PUZZLE_NODE initialNode, PUZZLE_NODE objPuzzleNode) {
    //result[0] 1:correct;0:wrong
    //result[1] 步数 steps
    int* result = new int[2]{0, 0};

    cout << "初始节点状态：" << endl;
    for (int i = 0; i < 3; i++) {
        cout << " " << initialNode.puzzle[i * 3 + 0].puzzleId << "  " << initialNode.puzzle[i * 3 + 1].puzzleId << "  " << initialNode.puzzle[i * 3 + 2].puzzleId << endl;
    }
    cout << endl;
    /*
		请在该位置完成广度优先搜索函数。
	*/
    PUZZLE_NODE puzzleNode = initialNode;
    queue<PUZZLE_NODE> puzzleNodeQueue;
    puzzleNode.depth = 0;
    int depth = 0;
    puzzleNodeQueue.push(puzzleNode);
    while (puzzleNodeQueue.size()) {
        PUZZLE_NODE currentPuzzleNode = puzzleNodeQueue.front();
        if (checkObject(currentPuzzleNode, objPuzzleNode)) {
            for (int i = 0; i < currentPuzzleNode.precedeActionList.size(); i++) {
                outputAction(currentPuzzleNode.precedeActionList[i], i + 1);
            }
            cout << "找到正确结果:" << endl;
            for (int i = 0; i < 3; i++) {
                cout << " " << currentPuzzleNode.puzzle[i * 3 + 0].puzzleId << "  " << currentPuzzleNode.puzzle[i * 3 + 1].puzzleId << "  " << currentPuzzleNode.puzzle[i * 3 + 2].puzzleId << endl;
            }
            cout << endl;

            result[0] = 1;
            result[1] = currentPuzzleNode.depth;
            return result;
        } else {
            visited[visitedNum(currentPuzzleNode)] = 1;
            if (currentPuzzleNode.nextActionList.size() == 0) {
                currentPuzzleNode = updatePuzzleNodeActionList(currentPuzzleNode);
            }
            puzzleNodeQueue.pop();
            for (int i = 0; i < currentPuzzleNode.nextActionList.size(); i++) {
                PUZZLE_NODE nextPuzzleNode = moveToPuzzleNode(currentPuzzleNode.nextActionList[i], currentPuzzleNode);
                if (!currentPuzzleNode.precedeActionList.empty()) {
                    for (int actionIndex = 0; actionIndex < currentPuzzleNode.precedeActionList.size(); actionIndex++) {
                        nextPuzzleNode.precedeActionList.push_back(currentPuzzleNode.precedeActionList[actionIndex]);
                    }
                }
                nextPuzzleNode.precedeActionList.push_back(currentPuzzleNode.nextActionList[i]);
                if (visited[visitedNum(nextPuzzleNode)] == 1) {
                    continue;
                }
                nextPuzzleNode.depth = currentPuzzleNode.depth + 1;
                puzzleNodeQueue.push(nextPuzzleNode);
            }
        }
    }
    return result;
}

int main() {

    PUZZLE_NODE objPuzzleNode;
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            objPuzzleNode.puzzle[i * 3 + j].puzzleId = i * 3 + j;
            objPuzzleNode.puzzle[i * 3 + j].xPosition = i;
            objPuzzleNode.puzzle[i * 3 + j].yPosition = j;
        }
    }
    objPuzzleNode = updatePuzzleNodeActionList(objPuzzleNode);

    int setup = 0;
    while (setup != -1) {
        visited.clear();

        cout << "请输入调试设置(-1:退出; 0:广度优先搜索示例;1:广度优先搜索;2：深度有限搜索;3:启发式搜索1;4:启发式搜索2):" << endl;
        cin >> setup;
        int backwardSteps;
        cout << "请输入大于等于5小于等于20的回退步数" << endl;
        cin >> backwardSteps;
        while (backwardSteps < 5 || backwardSteps > 20) {
            cout << "输入错误，请输入大于等于5小于等于20的回退步数" << endl;
            cin >> backwardSteps;
        }

        PUZZLE_NODE initialNode = initialPuzzleNode(backwardSteps);

        int* result;
        if (setup == 1) {
            result = binaryFirstSearch(initialNode, objPuzzleNode);
        } else if (setup == 2) {
            result = depthFirstSearch(initialNode, objPuzzleNode);
        } else if (setup == 3) {
            result = heuristicSearchInformedByIncorrectNum(initialNode, objPuzzleNode);
        } else if (setup == 4) {
            result = heuristicSearchInformedByManhattonDis(initialNode, objPuzzleNode);
        } else if (setup == 0) {
            cout << "广度优先搜索示例程序" << endl;
            result = binaryFirstSearchDemo(initialNode, objPuzzleNode);
        } else {
            cout << "输入设置有误，请重新运行" << endl;
            return 0;
        }

        if (result[0] == 1) {
            cout << "结果为correct,步数为" << result[1] << endl;
        } else {
            cout << "结果为wrong" << endl;
        }
        delete [] result;
    }
    return 0;
}
