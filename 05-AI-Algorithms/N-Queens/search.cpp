#include "search.h"
#include "inference.h"
#include <iostream>

// 目前采用了最简单的选择方式：按照variables的顺序选择。
Queen* search::selectUnassignedVariable(Csp& csp)
{
	for (Queen* q : csp.variables)
	{
		if (q->position == Position::getUnassigned())
		{
			return q;
		}
	}

	return NULL;
}

// 最简单的顺序：按照variables本身domain的顺序。
std::vector<Position> search::orderDomainValues(Queen* var, std::vector<Queen*>& assignment, Csp& csp)
{
	return var->domain;
}

/*
 * Inferencing can eliminate the domain of variables according to current assignment.
 * This function return inferences which can be added to assignment.
 * Inferences means the variables whose domain size has been eliminated to 1 after inferencing.
*/
std::vector<Queen*> search::makeInference(Csp& csp, Queen* var, Position value)
{
	std::vector<Queen*> result;
	inference::ac3(csp);
	for (Queen* q : csp.variables)
	{
		if (q->domain.empty()) return std::vector<Queen*>({NULL});
		if (q->domain.size() == 1 && q->position == Position::getUnassigned())
		{
			q->assign(q->domain[0]);
			result.push_back(q);
		}
	}

	return result;
}
// an inferences which contains only one null pointer indicates failure.
bool search::failed(std::vector<Queen*>& inferences)
{
	if (inferences.size() == 1)
	{
		if (inferences[0] == NULL) return true;
	}

	return false;
}

bool search::isSolution(Csp& csp, std::vector<Queen*>& solution)
{
	bool result = true;

	for (Queen* q : solution)
	{
		if (getConflicts(csp, q->position) > 0) result = false;
	}

	return result;
}

// remove assigned value and inferences from assignment
void search::refresh(std::vector<Queen*>& assignment)
{
	auto it = assignment.begin();
	while (it != assignment.end())
	{
		Queen* current = *it;
		if (current->position == Position::getUnassigned()) it = assignment.erase(it);
		else it++;
	}
}

std::vector<Queen*> search::backtrackingSearch(Csp& csp)
{
	return backtrack(std::vector<Queen*>(), csp);
}

std::vector<Queen*> search::backtrack(std::vector<Queen*> assignment, Csp& csp)
{
	// 检查赋值是否完成
	if (assignment.size() == csp.variables.size()) {
		return assignment; 
	}

	// 选择未赋值变量
	Queen* var = selectUnassignedVariable(csp);
	if (var == nullptr) {
		return { nullptr }; 
	}

	// 遍历变量的域值
	for (Position value : orderDomainValues(var, assignment, csp)) {
		
		std::vector<Position> lastPositions;
		std::vector<std::vector<Position>> lastDomains;
		csp.record(lastPositions, lastDomains);

		
		if (csp.consistent(value, assignment)) {
			
			var->assign(value);
			assignment.push_back(var);

			// AC-3
			std::vector<Queen*> inferences = makeInference(csp, var, value);
			if (!failed(inferences)) {
				// 将推理得到的赋值加入assignment
				assignment.insert(assignment.end(), inferences.begin(), inferences.end());

				// 递归回溯
				std::vector<Queen*> result = backtrack(assignment, csp);
				if (!failed(result)) {
					return result; 
				}

				// 移除推理结果
				for (size_t i = 0; i < inferences.size(); ++i) {
					assignment.pop_back();
				}
			}

			
			assignment.pop_back();
		}

		// 恢复CSP状态
		csp.recover(lastPositions, lastDomains);
		
		refresh(assignment);
	}

	
	return { nullptr };
}

std::vector<Queen*> search::minConflict(Csp& csp, int maxSteps)
{
	for (int step = 0; step < maxSteps; ++step) {
		// 检查当前赋值是否为解
		if (isSolution(csp, csp.variables)) {
			std::cout << "Solution found in " << step << " steps." << std::endl;
			return csp.variables; 
		}

		// 选择一个冲突变量
		Queen* var = chooseConflictVariable(csp);
		if (var == nullptr) {
			continue; 
		}

		// 选择最小冲突值并更新变量
		Position minVal = getMinConflictValue(csp, var);
		var->position = minVal;
	}

	
	return { nullptr };
}

std::vector<Queen*> search::minConflictWrapper(Csp& csp)
{
	csp.randomAssign();
	return minConflict(csp, 200);
}

int search::getConflicts(Csp& csp, Position& position)
{
	int conflictCount = 0;
	for (Queen* q : csp.variables) {
		// 跳过未赋值的皇后和自身
		if (q->position == Position::getUnassigned() || q->position.col == position.col) {
			continue;
		}
		// 检查是否冲突
		if (csp.constraints(position, q->position)) {
			conflictCount++;
		}
	}
	return conflictCount;
}

Queen* search::chooseConflictVariable(Csp& csp)
{
	std::vector<Queen*> conflictVars;
	for (Queen* q : csp.variables) {
		// 只考虑已赋值且冲突数>0的变量
		if (q->position != Position::getUnassigned() && getConflicts(csp, q->position) > 0) {
			conflictVars.push_back(q);
		}
	}
	if (conflictVars.empty()) {
		return nullptr;
	}
	
	return conflictVars[rand() % conflictVars.size()];
}

Position search::getMinConflictValue(Csp& csp, Queen* var)
{
	if (var->domain.empty()) {
		return Position::getUnassigned(); //
	}

	// 计算每个可能值的冲突数，记录最小值
	std::vector<std::pair<Position, int>> valConflicts;
	int minConflict = INT_MAX;
	for (Position val : var->domain) {
		int conf = getConflicts(csp, val);
		valConflicts.emplace_back(val, conf);
		if (conf < minConflict) {
			minConflict = conf;
		}
	}

	// 收集所有冲突数为最小值的候选值
	std::vector<Position> minVals;
	for (auto& p : valConflicts) {
		if (p.second == minConflict) {
			minVals.push_back(p.first);
		}
	}

	// 从候选值中随机选择一个
	return minVals[rand() % minVals.size()];
}

void search::printSolution(std::vector<Queen*>& solution)
{
	if (search::failed(solution))
	{
		std::cout << "No Valid Solution!" << std::endl;
		return;
	}

	int size = (int)solution.size();
	std::vector<std::vector<bool>> grid(size, std::vector<bool>(size, false));

	for (Queen* queen : solution)
	{
		grid[queen->position.row][queen->position.col] = true;
	}

	for (int row = 0; row < size; row++)
	{
		for (int col = 0; col < size; col++)
		{
			std::cout << grid[row][col] << " ";
		}
		std::cout << "\n";
	}
}
