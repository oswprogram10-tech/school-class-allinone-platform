class_name AnswerSocket
extends Area2D

## [에듀 파크] 수식/문장 정답 슬롯: 블록 안착 및 정답 판별기 연동

signal socket_filled(socket_index: int, token: String)
signal socket_emptied(socket_index: int)

@export var socket_index: int = 0
@export var expected_token: String = ""

var current_block: PhysicsBlock = null

@onready var label: Label = $Visual/HintLabel
@onready var background: ColorRect = $Visual/BackgroundRect

func _ready() -> void:
	body_entered.connect(_on_body_entered)
	if label and expected_token != "":
		label.text = expected_token

func _on_body_entered(body: Node2D) -> void:
	if current_block != null:
		return
	
	if body is PhysicsBlock and not body.is_locked_in_socket:
		current_block = body
		# 슬롯의 중심 좌표로 블록 스냅
		current_block.snap_into_socket(global_position + Vector2(0, -24), socket_index)
		socket_filled.emit(socket_index, current_block.block_text)
		
		if background:
			background.color = Color(0.2, 0.8, 0.3, 0.3) # 안착 시 녹색 틴트

func release_block() -> void:
	if current_block != null:
		current_block.release_from_socket()
		current_block = null
		socket_emptied.emit(socket_index)
		if background:
			background.color = Color(1, 1, 1, 0.1)
