class_name PressureSwitch
extends Area2D

## [에듀 파크] 지속 압력 스위치: 플레이어나 블록이 밟고 있을 때 연동 도어 개방

signal switch_activated
signal switch_deactivated

@export var linked_door: Node2D = null
@export var is_permanent: bool = false # 한번 누르면 영구 유지 여부

var occupants: Array[Node2D] = []
var is_pressed: bool = false

@onready var plate_rect: ColorRect = $Visual/PlateRect

func _ready() -> void:
	body_entered.connect(_on_body_entered)
	body_exited.connect(_on_body_exited)
	update_visual()

func _on_body_entered(body: Node2D) -> void:
	if body is CharacterBody2D or body.is_in_group("pushable_blocks"):
		if not occupants.has(body):
			occupants.append(body)
		check_state()

func _on_body_exited(body: Node2D) -> void:
	occupants.erase(body)
	if not is_permanent:
		check_state()

func check_state() -> void:
	var should_be_pressed: bool = occupants.size() > 0 or is_pressed and is_permanent
	if should_be_pressed != is_pressed:
		is_pressed = should_be_pressed
		update_visual()
		if is_pressed:
			switch_activated.emit()
			if linked_door and linked_door.has_method("open_door"):
				linked_door.open_door()
		else:
			switch_deactivated.emit()
			if linked_door and linked_door.has_method("close_door"):
				linked_door.close_door()

func update_visual() -> void:
	if plate_rect:
		if is_pressed:
			plate_rect.color = Color("#2A9D8F") # 눌림: 민트 초록
			plate_rect.position.y = 8.0 # 눌려 들어간 효과
		else:
			plate_rect.color = Color("#E76F51") # 대기: 주황
			plate_rect.position.y = 0.0
