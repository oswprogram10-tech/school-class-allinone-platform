class_name PlayerController
extends CharacterBody2D

## [에듀 파크] 플레이어 컨트롤러: 이동, 점프, 피코 파크식 인간 사다리(Stacking), 협동 밀기

signal player_jumped(player_id: int)
signal stack_changed(player_id: int, on_top_count: int)

@export var player_id: int = 1
@export var speed: float = 240.0
@export var jump_velocity: float = -440.0
@export var push_force: float = 120.0

# 팀 컬러 팔레트 (1: 빨강, 2: 파랑, 3: 노랑, 4: 초록)
const TEAM_COLORS: Array[Color] = [
	Color("#E63946"), # P1: Coral Red
	Color("#1D3557"), # P2: Deep Blue
	Color("#F4A261"), # P3: Amber Yellow
	Color("#2A9D8F")  # P4: Forest Green
]

var gravity: float = ProjectSettings.get_setting("physics/2d/default_gravity", 980.0)
var facing_direction: float = 1.0

# 인간 사다리(Stacking) 상태 변수
var riding_on_player: CharacterBody2D = null
var players_on_top: Array[CharacterBody2D] = []
var current_pushing_block: Node = null

@onready var sprite: ColorRect = $Visual/BodyRect
@onready var label: Label = $Visual/PlayerLabel
@onready var foot_ray: RayCast2D = $Sensors/FootRay
@onready var push_ray_left: RayCast2D = $Sensors/PushRayLeft
@onready var push_ray_right: RayCast2D = $Sensors/PushRayRight
@onready var head_area: Area2D = $Sensors/HeadArea

func _ready() -> void:
	update_appearance()
	if head_area:
		head_area.body_entered.connect(_on_head_area_body_entered)
		head_area.body_exited.connect(_on_head_area_body_exited)

func update_appearance() -> void:
	if sprite:
		var color_idx: int = clampi(player_id - 1, 0, TEAM_COLORS.size() - 1)
		sprite.color = TEAM_COLORS[color_idx]
	if label:
		label.text = "P%d" % player_id

func _physics_process(delta: float) -> void:
	handle_gravity_and_stacking(delta)
	handle_horizontal_movement(delta)
	handle_jump()
	handle_block_pushing()
	
	move_and_slide()
	
	# 머리 위 탑승자들에게 나의 이동 변위 전파 (Stack Velocity Propagation)
	propagate_movement_to_stack()

func handle_gravity_and_stacking(delta: float) -> void:
	# 발 밑에 다른 플레이어가 있는지 RayCast 확인
	riding_on_player = null
	if foot_ray and foot_ray.is_colliding():
		var collider = foot_ray.get_collider()
		if collider is CharacterBody2D and collider != self:
			riding_on_player = collider
	
	if is_on_floor() or riding_on_player != null:
		# 바닥이거나 동료 머리 위에 탑승 중일 때 수직 속도 초기화
		if velocity.y > 0:
			velocity.y = 0.0
	else:
		velocity.y += gravity * delta

func handle_horizontal_movement(_delta: float) -> void:
	var move_input: float = 0.0
	
	# P1은 방향키, P2는 WASD (로컬 2인 테스트용 키 매핑 지원)
	if player_id == 1:
		move_input = Input.get_axis("move_left_p1", "move_right_p1")
	elif player_id == 2:
		move_input = Input.get_axis("move_left_p2", "move_right_p2")
	else:
		# P3, P4 등 네트워크 플레이어는 동기화 패킷에서 처리
		move_input = Input.get_axis("ui_left", "ui_right")
	
	if abs(move_input) > 0.05:
		velocity.x = move_input * speed
		facing_direction = sign(move_input)
	else:
		velocity.x = move_toward(velocity.x, 0.0, speed)
	
	# 아래 플레이어 머리 위에 올라타 있다면 하단 플레이어의 수평 속도 더해줌
	if riding_on_player != null:
		velocity.x += riding_on_player.velocity.x

func handle_jump() -> void:
	var can_jump: bool = is_on_floor() or (riding_on_player != null)
	var jump_pressed: bool = false
	
	if player_id == 1:
		jump_pressed = Input.is_action_just_pressed("jump_p1")
	elif player_id == 2:
		jump_pressed = Input.is_action_just_pressed("jump_p2")
	else:
		jump_pressed = Input.is_action_just_pressed("ui_up")
	
	if jump_pressed and can_jump:
		velocity.y = jump_velocity
		player_jumped.emit(player_id)

func handle_block_pushing() -> void:
	var target_ray: RayCast2D = push_ray_right if facing_direction > 0 else push_ray_left
	var detected_block: Node = null
	
	if target_ray and target_ray.is_colliding():
		var collider = target_ray.get_collider()
		if collider != null and collider.is_in_group("pushable_blocks"):
			detected_block = collider
	
	# 이전 밀던 블록과 달라진 경우 등록 해제
	if current_pushing_block != null and current_pushing_block != detected_block:
		if current_pushing_block.has_method("unregister_pusher"):
			current_pushing_block.unregister_pusher(self)
		current_pushing_block = null
	
	# 현재 블록을 밀고 있는 상태 등록
	if detected_block != null and abs(velocity.x) > 10.0:
		current_pushing_block = detected_block
		if current_pushing_block.has_method("register_pusher"):
			current_pushing_block.register_pusher(self, facing_direction, push_force)

func propagate_movement_to_stack() -> void:
	# 내 머리 위에 탄 플레이어들에게 안정적인 위치 보정 전달
	for top_player in players_on_top:
		if is_instance_valid(top_player):
			# 위 플레이어의 바닥 y좌표를 내 머리 상단 y좌표로 보정
			var target_y = global_position.y - 48.0 # 플레이어 높이 기준
			if abs(top_player.global_position.y - target_y) > 2.0:
				top_player.global_position.y = lerpf(top_player.global_position.y, target_y, 0.4)

func _on_head_area_body_entered(body: Node2D) -> void:
	if body is CharacterBody2D and body != self:
		if not players_on_top.has(body):
			players_on_top.append(body)
			stack_changed.emit(player_id, players_on_top.size())

func _on_head_area_body_exited(body: Node2D) -> void:
	if body is CharacterBody2D:
		players_on_top.erase(body)
		stack_changed.emit(player_id, players_on_top.size())
