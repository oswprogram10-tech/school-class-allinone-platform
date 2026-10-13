class_name EquationValidator
extends RefCounted

## [에듀 파크] 교과 수식 및 문장 정답 판별기

enum EvaluationMode {
	STRICT_ORDER,       # 정확한 순서 일치 (예: 문장 어순, 엄격한 수식)
	COMMUTATIVE_ALLOWED # 덧셈/곱셈의 교환법칙 허용 (예: 2+3=5 와 3+2=5 모두 정답)
}

static func validate_tokens(current_tokens: Array[String], expected_solution: Array[String], mode: EvaluationMode = EvaluationMode.STRICT_ORDER) -> bool:
	if current_tokens.size() != expected_solution.size():
		return false
	
	if mode == EvaluationMode.STRICT_ORDER:
		for i in range(current_tokens.size()):
			if current_tokens[i] != expected_solution[i]:
				return false
		return true
	
	elif mode == EvaluationMode.COMMUTATIVE_ALLOWED:
		# 단순 문자열 비교 먼저 수행
		if current_tokens == expected_solution:
			return true
		
		# "A + B = C" 형태일 때 교환법칙 검증
		if expected_solution.size() == 5 and expected_solution[1] in ["+", "×"] and expected_solution[3] == "=":
			if current_tokens[3] == "=" and current_tokens[4] == expected_solution[4]:
				if current_tokens[1] == expected_solution[1]:
					if (current_tokens[0] == expected_solution[2] and current_tokens[2] == expected_solution[0]):
						return true
		
		return false

	return false
