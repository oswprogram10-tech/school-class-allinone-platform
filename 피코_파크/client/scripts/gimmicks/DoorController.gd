class_name DoorController
extends StaticBody2D

## [에듀 파크] 개폐형 도어 (스위치 또는 정답 검증 시 개방)

@export var is_open: bool = false
@export var slide_offset: Vector2 = Vector2(0, -96) # 위로 열림

var closed_position: Vector2
var open_position: Vector2

@onready var visual_rect: ColorRect = $Visual/DoorRect
@onready var collision_shape: CollisionShape2D = $CollisionShape2D

func _ready() -> void:
	closed_position = position
	open_position = closed_position + slide_offset
	if is_open:
		position = open_position
		collision_shape.disabled = true

func open_door() -> void:
	if is_open:
		return
	is_open = true
	collision_shape.set_deferred("disabled", true)
	
	var tween = create_tween()
	tween.tween_property(self, "position", open_position, 0.4).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)

func close_door() -> void:
	if not is_open:
		return
	is_open = false
	collision_shape.set_deferred("disabled", false)
	
	var tween = create_tween()
	tween.tween_property(self, "position", closed_position, 0.3).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
