class_name StageManager
extends Node2D

## [에듀 파크] 스테이지 메인 매니저: 수식 검증, 클리어 도어 제어 및 타이머

@export var solution: Array[String] = ["6", "+", "4", "=", "10"]

var current_slot_tokens: Array[String] = ["", "", "", "", ""]
var stage_start_time: float = 0.0
var is_cleared: bool = false

@onready var exit_door: DoorController = $Gimmicks/ExitDoor
@onready var status_label: Label = $UI/StatusLabel
@onready var timer_label: Label = $UI/TimerLabel

func _ready() -> void:
	stage_start_time = Time.get_ticks_msec() / 1000.0
	setup_sockets()
	update_status_display()

func setup_sockets() -> void:
	var sockets_node = $Sockets
	if sockets_node:
		for i in range(sockets_node.get_child_count()):
			var socket = sockets_node.get_child(i)
			if socket is AnswerSocket:
				socket.socket_index = i
				socket.socket_filled.connect(_on_socket_filled)
				socket.socket_emptied.connect(_on_socket_emptied)

func _process(_delta: float) -> void:
	if not is_cleared and timer_label:
		var elapsed = (Time.get_ticks_msec() / 1000.0) - stage_start_time
		var minutes = int(elapsed) / 60
		var seconds = int(elapsed) % 60
		var millis = int((elapsed - int(elapsed)) * 100)
		timer_label.text = "%02d:%02d.%02d" % [minutes, seconds, millis]

func _on_socket_filled(idx: int, token: String) -> void:
	if idx < current_slot_tokens.size():
		current_slot_tokens[idx] = token
	update_status_display()
	check_solution()

func _on_socket_emptied(idx: int) -> void:
	if idx < current_slot_tokens.size():
		current_slot_tokens[idx] = ""
	update_status_display()

func update_status_display() -> void:
	if status_label:
		var display_str = "수식 완성도: "
		for token in current_slot_tokens:
			display_str += "[ %s ] " % (token if token != "" else "?")
		status_label.text = display_str

func check_solution() -> void:
	# 모든 슬롯이 채워졌는지 확인
	for token in current_slot_tokens:
		if token == "":
			return
	
	var is_correct = EquationValidator.validate_tokens(current_slot_tokens, solution, EquationValidator.EvaluationMode.COMMUTATIVE_ALLOWED)
	if is_correct:
		on_stage_solved()
	else:
		on_stage_failed()

func on_stage_solved() -> void:
	if is_cleared:
		return
	is_cleared = true
	if status_label:
		status_label.text = "🎉 정답입니다! 클리어 도어가 열렸습니다!"
		status_label.modulate = Color("#2A9D8F")
	
	if exit_door:
		exit_door.open_door()

func on_stage_failed() -> void:
	if status_label:
		status_label.text = "❌ 오답입니다. 다시 식을 조합해보세요!"
		status_label.modulate = Color("#E76F51")
	
	# 슬롯의 블록들을 밖으로 튕겨냄
	var sockets_node = $Sockets
	if sockets_node:
		for socket in sockets_node.get_children():
			if socket is AnswerSocket:
				socket.release_block()
