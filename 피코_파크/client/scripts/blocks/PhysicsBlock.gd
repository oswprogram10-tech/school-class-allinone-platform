class_name PhysicsBlock
extends CharacterBody2D

## [에듀 파크] 교과 학습 물리 블록: 단독 밀기 vs 다인 협동 밀기, 정답 소켓 스냅

signal block_placed_in_socket(block_text: String, socket_index: int)

@export var block_text: String = "1"
@export var required_pushers: int = 1 # 1: 단독 밀기, 2~3: 다인 협동 밀기
@export var base_mass: float = 1.0
@export var move_speed: float = 120.0

var gravity: float = 980.0
var is_locked_in_socket: bool = false
var active_pushers: Dictionary = {} # { Node: float(direction) }

@onready var label: Label = $Visual/BlockLabel
@onready var background: ColorRect = $Visual/BackgroundRect
@onready var collision_shape: CollisionShape2D = $CollisionShape2D

func _ready() -> void:
	add_to_group("pushable_blocks")
	update_text(block_text)
	update_visual_by_weight()

func update_text(new_text: String) -> void:
	block_text = new_text
	if label:
		label.text = block_text

func update_visual_by_weight() -> void:
	if background:
		if required_pushers >= 2:
			# 무거운 협동 블록은 묵직한 돌/강철 질감의 어두운 색상
			background.color = Color("#3A3D40")
		else:
			# 가벼운 블록은 밝은 목재/아이보리 색상
			background.color = Color("#E9D8A6")

func _physics_process(delta: float) -> void:
	if is_locked_in_socket:
		velocity = Vector2.ZERO
		return
	
	# 중력 적용
	if not is_on_floor():
		velocity.y += gravity * delta
	else:
		velocity.y = 0.0
	
	# 활성화된 푸셔(밀고 있는 플레이어들) 판정
	clean_inactive_pushers()
	var net_direction: float = calculate_push_direction()
	
	if net_direction != 0.0 and active_pushers.size() >= required_pushers:
		velocity.x = net_direction * move_speed
	else:
		velocity.x = move_toward(velocity.x, 0.0, move_speed)
	
	move_and_slide()

func register_pusher(pusher: Node, direction: float, _force: float) -> void:
	if is_locked_in_socket:
		return
	active_pushers[pusher] = direction

func unregister_pusher(pusher: Node) -> void:
	active_pushers.erase(pusher)

func clean_inactive_pushers() -> void:
	var to_remove = []
	for p in active_pushers.keys():
		if not is_instance_valid(p):
			to_remove.append(p)
	for p in to_remove:
		active_pushers.erase(p)

func calculate_push_direction() -> float:
	var left_count: int = 0
	var right_count: int = 0
	
	for dir in active_pushers.values():
		if dir > 0:
			right_count += 1
		elif dir < 0:
			left_count += 1
	
	if right_count >= required_pushers and right_count > left_count:
		return 1.0
	elif left_count >= required_pushers and left_count > right_count:
		return -1.0
	return 0.0

func snap_into_socket(target_pos: Vector2, socket_index: int) -> void:
	is_locked_in_socket = true
	velocity = Vector2.ZERO
	active_pushers.clear()
	
	# 부드러운 스냅 애니메이션
	var tween = create_tween()
	tween.tween_property(self, "global_position", target_pos, 0.15).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tween.finished.connect(func():
		block_placed_in_socket.emit(block_text, socket_index)
	)

func release_from_socket() -> void:
	is_locked_in_socket = false
	# 약간 튕겨나가는 효과
	velocity = Vector2(randf_range(-100, 100), -200)
