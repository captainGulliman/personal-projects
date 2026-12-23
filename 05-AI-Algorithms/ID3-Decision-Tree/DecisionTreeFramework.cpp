#include <iostream>
#include <vector>
#include <string>
#include <map>
#include <cmath>
#include <algorithm>
#include <memory>
#include <iomanip>
#include "Read.h"

using namespace std;


typedef vector<vector<double>> DataSet;    
typedef vector<string> AttrNames;          

// 决策树节点结构体
struct TreeNode {
    int attrIndex = -1;                  
    double label = -1.0;                 
    map<double, shared_ptr<TreeNode>> children;
};


// 计算数据集的熵
double calculateEntropy(const DataSet& dataset) {
    if (dataset.empty()) return 0.0;
    map<double, int> labelCount;
    // 统计每个类别的样本数
    for (const auto& row : dataset) {
        double label = row.back();
        labelCount[label]++;
    }
    // 计算熵
    double entropy = 0.0;
    int total = dataset.size();
    for (const auto& pair : labelCount) {
        double prob = (double)pair.second / total;
        if (prob > 1e-6) { 
            entropy -= prob * log2(prob);
        }
    }
    return entropy;
}

// 按指定属性和属性值划分数据集
DataSet splitDataset(const DataSet& dataset, int attrIndex, double attrValue) {
    DataSet subDataset;
    for (const auto& row : dataset) {
        if (abs(row[attrIndex] - attrValue) < 1e-6) {
            // 移除当前划分属性，保留其他属性和类别
            vector<double> newRow;
            for (int i = 0; i < row.size(); i++) {
                if (i != attrIndex) {
                    newRow.push_back(row[i]);
                }
            }
            subDataset.push_back(newRow);
        }
    }
    return subDataset;
}

// 提取数据集所有样本的类别标签
vector<double> getLabels(const DataSet& dataset) {
    vector<double> labels;
    for (const auto& row : dataset) {
        labels.push_back(row.back());
    }
    return labels;
}

// 多数投票法确定叶节点类别
double majorityVote(const vector<double>& labels) {
    map<double, int> labelCount;
    for (double label : labels) {
        labelCount[label]++;
    }
    // 找出现次数最多的类别
    double bestLabel = 0.0;
    int maxCount = 0;
    for (const auto& pair : labelCount) {
        if (pair.second > maxCount) {
            maxCount = pair.second;
            bestLabel = pair.first;
        }
    }
    return bestLabel;
}

// 选择最优划分属性
int chooseBestAttr(const DataSet& dataset) {
    if (dataset.empty() || dataset[0].size() <= 1) return -1;
    int attrCount = dataset[0].size() - 1;  // 总属性数（
    double baseEntropy = calculateEntropy(dataset);
    double maxInfoGain = 0.0;
    int bestAttrIndex = -1;

    for (int i = 0; i < attrCount; i++) {
        // 提取当前属性的所有唯一值
        map<double, bool> attrValues;
        for (const auto& row : dataset) {
            attrValues[row[i]] = true;
        }
        // 计算条件熵
        double newEntropy = 0.0;
        int total = dataset.size();
        for (const auto& pair : attrValues) {
            double value = pair.first;
            DataSet subDataset = splitDataset(dataset, i, value);
            double prob = (double)subDataset.size() / total;
            newEntropy += prob * calculateEntropy(subDataset);
        }
        // 计算信息增益
        double infoGain = baseEntropy - newEntropy;
        
        // 更新最优属性
        if (infoGain > maxInfoGain + 1e-6) {
            maxInfoGain = infoGain;
            bestAttrIndex = i;
        }
    }
    return bestAttrIndex;
}


// 递归构建决策树
shared_ptr<TreeNode> buildTree(DataSet dataset, AttrNames attrNames) {
    shared_ptr<TreeNode> node = make_shared<TreeNode>();
    vector<double> labels = getLabels(dataset);

    // 终止条件,所有样本属于同一类别
    if (labels.size() > 0) {
        bool allSame = true;
        double firstLabel = labels[0];
        for (double label : labels) {
            if (abs(label - firstLabel) > 1e-6) {
                allSame = false;
                break;
            }
        }
        if (allSame) {
            node->attrIndex = -1;
            node->label = firstLabel;
            return node;
        }
    }

    // 终止条件,没有更多属性可划分，返回多数类别
    if (dataset[0].size() == 1) {
        node->attrIndex = -1;
        node->label = majorityVote(labels);
        return node;
    }

    // 选择最优划分属性
    int bestAttrIndex = chooseBestAttr(dataset);
    if (bestAttrIndex == -1) { 
        node->attrIndex = -1;
        node->label = majorityVote(labels);
        return node;
    }
    node->attrIndex = bestAttrIndex;

    // 提取最优属性的所有唯一值
    map<double, bool> attrValues;
    for (const auto& row : dataset) {
        attrValues[row[bestAttrIndex]] = true;
    }

   
    AttrNames newAttrNames = attrNames;
    if (bestAttrIndex < newAttrNames.size()) {
        newAttrNames.erase(newAttrNames.begin() + bestAttrIndex);
    }

    // 递归构建子树
    for (const auto& pair : attrValues) {
        double value = pair.first;
        DataSet subDataset = splitDataset(dataset, bestAttrIndex, value);
        if (!subDataset.empty()) {
            node->children[value] = buildTree(subDataset, newAttrNames);
        }
        else {
            
            node->children[value] = make_shared<TreeNode>();
            node->children[value]->attrIndex = -1;
            node->children[value]->label = majorityVote(labels);
        }
    }

    return node;
}

// 决策树预测单条样本
double predict(const shared_ptr<TreeNode>& node, const vector<double>& sample) {
    if (!node) return 0.0; 

    if (node->attrIndex == -1) {
        return node->label;
    }
   
    if (node->attrIndex >= sample.size()) {
        return majorityVote(getLabels({ sample }));
    }
    double attrValue = sample[node->attrIndex];
   
    auto it = node->children.find(attrValue);
    if (it != node->children.end()) {
        return predict(it->second, sample);
    }
    else {
       
        return majorityVote(getLabels({ sample }));
    }
}

//正确率计算
double evaluatScore(vector<int> test_result, vector<int> classify_res) {
    int correct_num = 0;
    for (int i = 0; i < test_result.size(); i++) {
        if (classify_res[i] == test_result[i]) {
            correct_num++;
        }
    }
    double sample_size = test_result.size();
    double res = correct_num / sample_size;
    return res;
}


int main() {
    
    string csvPath = "./restaurant_willwait_dataset/restaurant_willwait/restaurant_willwait_train.csv";
    
    Read train_data(csvPath);
    // 从Read对象中获取表头和训练数据
    vector<string> data_attributes = train_data.dataHead;
    vector<vector<string>> train_data_table = train_data.dataSet;

    // 检查读取
    if (train_data_table.empty() || data_attributes.empty()) {
        cout << "错误：训练集数据读取失败，请检查文件路径是否正确！" << endl;
        system("pause");
        return -1;
    }

    //字符串→double
    DataSet trainDataset;
    for (const auto& row : train_data_table) {
        vector<double> numRow;
        for (const string& s : row) {
            try {
                numRow.push_back(stod(s)); 
            }
            catch (...) {
                numRow.push_back(0.0); 
            }
        }
        trainDataset.push_back(numRow);
    }

    // 构建决策树
    AttrNames attrNames(data_attributes.begin(), data_attributes.end() - 1);
    shared_ptr<TreeNode> dt = buildTree(trainDataset, attrNames);

    
    vector<int> test_result;  
    vector<int> classify_res; 
    for (const auto& row : trainDataset) {
        double trueLabel = row.back();
        double predLabel = predict(dt, row);
        test_result.push_back(static_cast<int>(trueLabel));
        classify_res.push_back(static_cast<int>(predLabel));
    }

    
   
    double accuracy = evaluatScore(test_result, classify_res);
    cout << "准确率：" << fixed << setprecision(2) << accuracy * 100 << "%" << endl;
   

    system("pause");
    return 0;
}