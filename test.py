#!/usr/bin/env python
# coding=utf-8
#
# automatic tests for bombman

import bombman
import pygame
import os

errors_total = 0

def assertion(message, condition):
  global errors_total
  print("  TESTING: " + message + ": " + ("OK" if condition else "ERROR"))

  if not condition:
    errors_total += 1

#       ======================
#       play a small test game
#       ======================

print("creating PlaySetup object, leaving default setup")
test_play_setup = bombman.PlaySetup()

number_of_games = 5

print("setting number of games to " + str(number_of_games) + ", then call increse, increse, decrease")
test_play_setup.set_number_of_games(number_of_games)

test_play_setup.increase_number_of_games()
test_play_setup.increase_number_of_games()
test_play_setup.decrease_number_of_games()

assertion("correct number of games in play setup", test_play_setup.get_number_of_games() == number_of_games + 1)

test_play_setup.set_number_of_games(bombman.PlaySetup.MAX_GAMES)
test_play_setup.increase_number_of_games()
assertion("number of games wraps from maximum to minimum", test_play_setup.get_number_of_games() == 1)
test_play_setup.set_number_of_games(1)
test_play_setup.decrease_number_of_games()
assertion("number of games wraps from minimum to maximum", test_play_setup.get_number_of_games() == bombman.PlaySetup.MAX_GAMES)

print("number of players in play setup: " + str(len(test_play_setup.get_slots())))

map_file = open(os.path.join(bombman.Game.MAP_PATH,"classic"))
map_data = map_file.read()
map_file.close()

print("initialising Map object (\"classic\") with play setup")

test_map = bombman.GameMap(map_data,test_play_setup,0,0)

assertion("number of block tiles on map = 110",test_map.get_number_of_block_tiles() == 110)
assertion("starting item = ITEM_FLAME", len(test_map.get_starting_items()) == 1 and test_map.get_starting_items()[0] == bombman.GameMap.ITEM_FLAME)
assertion("environment name = \"env1\"", test_map.get_environment_name() == "env1")
assertion("map time = 0", test_map.get_map_time() == 0)
assertion("map state = STATE_WAITING_TO_PLAY", test_map.get_state() == bombman.GameMap.STATE_WAITING_TO_PLAY)

coords = (-1,0)
assertion("tile at " + str(coords) + " = None", test_map.get_tile_at(coords) == None)
coords = (0,bombman.GameMap.MAP_HEIGHT)
assertion("tile at " + str(coords) + " = None", test_map.get_tile_at(coords) == None)

for y in range(bombman.GameMap.MAP_HEIGHT):
  for x in range(bombman.GameMap.MAP_WIDTH):
    expecting_players = 1 if (x,y) == (0,0) or (x,y) == (14,0) or (x,y) == (0,10) or (x,y) == (14,10) else 0
    assertion("number of players at " + str((x,y)) + "] = " + str(expecting_players), len(test_map.get_players_at_tile((x,y))) == expecting_players)
    assertion("tile [" + str((x,y)) + "] has player", test_map.tile_has_player((x,y)) == (expecting_players == 1))

coords = (0,-1)
assertion("tile " + str(coords) + " is not walkable", not test_map.tile_is_walkable(coords))
coords = (1,0)
assertion("tile " + str(coords) + " is walkable", test_map.tile_is_walkable(coords))
coords = (2,5)
assertion("tile " + str(coords) + " is not walkable", not test_map.tile_is_walkable(coords))

player = test_map.get_players()[0]
player1 = test_map.get_players()[1]
player2 = test_map.get_players()[2]
player3 = test_map.get_players()[3]

print("init AI for player 0")
ai = bombman.AI(player,test_map)

assertion("player 0 is not boxing", not player.is_boxing())
assertion("player 0 is not teleporting", not player.is_teleporting())
assertion("player 0 is not throwing", not player.is_throwing())
assertion("player 0 is not dead", not player.is_dead())
assertion("player 0 has 0 kills", player.get_kills() == 0)
assertion("player 0 state time = 0", player.get_state_time() == 0)
assertion("player 0 is not enemy of player 0", not player.is_enemy(player))
assertion("player 0 is enemy of player 1", player.is_enemy(test_map.get_players()[1]))
assertion("player 0 forward tile", player.get_forward_tile_position() == (0,1))
assertion("AI - player 0 is not trapped", not ai.is_trapped())


print("give some items to player 3")

player3.give_item(bombman.GameMap.ITEM_BOMB)
player3.give_item(bombman.GameMap.ITEM_BOMB)
player3.give_item(bombman.GameMap.ITEM_BOMB)
player3.give_item(bombman.GameMap.ITEM_SPEEDUP)

print(player3.get_item_count(bombman.GameMap.ITEM_BOMB))
assertion("right item count for ITEM_BOMB",player3.get_item_count(bombman.GameMap.ITEM_BOMB) == 4) # three plus one default bomb
assertion("right item count for ITEM_SPEEDUP",player3.get_item_count(bombman.GameMap.ITEM_SPEEDUP) == 1)
assertion("right item count for ITEM_SHOE",player3.get_item_count(bombman.GameMap.ITEM_SHOE) == 0)
assertion("total number of items",len(player3.get_items()) == 7)

tile = (0,0)
assertion("AI - number of blocks next to " + str(tile) + " = 0", ai.number_of_blocks_next_to_tile(tile) == 0)
tile = (1,1)
assertion("AI - number of blocks next to " + str(tile) + " = 2", ai.number_of_blocks_next_to_tile(tile) == 2)
tile = (0,5)
assertion("AI - number of blocks next to " + str(tile) + " = 0", ai.number_of_blocks_next_to_tile(tile) == 0)
tile = (0,0)
assertion("AI - tile " + str(tile) + " is escapable", ai.tile_is_escapable(tile))
assertion("AI - no players nearby",ai.players_nearby() == (0,0))

tile = (4,3)
print("make player 1 lay bomb at " + str(tile))
player1.lay_bomb(test_map,tile)

fyling_bomb = test_map.bomb_on_tile(tile)

direction_ratings = ai.rate_bomb_escape_directions(tile)
assertion("AI - escape direction ratings from tile " + str(tile) + " = (2, 1, 0, 1)",direction_ratings == (2,1,0,1))

print("send the bomb flying left")
fyling_bomb.send_flying((-1,tile[1]))

print("updating map, dt = 500")
test_map.update(500)
print("updating map, dt = 300")
test_map.update(300)

assertion("map state = STATE_WAITING_TO_PLAY", test_map.get_state() == bombman.GameMap.STATE_WAITING_TO_PLAY)

print("updating map, dt = 4000")
test_map.update(4000)

assertion("map state = STATE_PLAYING", test_map.get_state() == bombman.GameMap.STATE_PLAYING)
assertion("map time = 4800", test_map.get_map_time() == 4800)

actions = [(0,bombman.PlayerKeyMaps.ACTION_RIGHT)]

dt = 100

for i in range(20):
  print("moving player 0 to the right using inputs, dt = " + str(dt))
  player.react_to_inputs(actions,dt,test_map)
  test_map.update(dt)

assertion("bomb position = (11,3)",  fyling_bomb.get_tile_position() == (11,3))

expected_position = (1,0)

assertion("player 0 tile position = " + str(expected_position), player.get_tile_position() == expected_position)

print("making player 0 lay bomb")

actions = [(0,bombman.PlayerKeyMaps.ACTION_BOMB)]
player.react_to_inputs(actions,dt,test_map)
test_map.update(dt)

bombs = test_map.bombs_on_tile(expected_position)
assertion("1 bomb on tile " + str(expected_position), len(bombs) == 1)

bomb = bombs[0]

actions = [(0,bombman.PlayerKeyMaps.ACTION_DOWN)]

for i in range(10):
  print("moving player 0 to down using inputs, dt = " + str(dt))
  player.react_to_inputs(actions,dt,test_map)
  test_map.update(dt)

expected_bomb_time = bombman.Bomb.BOMB_EXPLODES_IN - 11 * dt

assertion("bomb explodes in " + str(expected_bomb_time), bomb.time_until_explosion() == expected_bomb_time)
assertion("bomb doesn't have detonator", not bomb.has_detonator())
assertion("bomb hasn't exploded", not bomb.has_exploded)
assertion("player tile position = (1,1)", player.get_tile_position() == (1,1))

actions = [(0,bombman.PlayerKeyMaps.ACTION_UP)]

for i in range(20):
  print("moving player 0 up using inputs, dt = " + str(dt))
  player.react_to_inputs(actions,dt,test_map)
  test_map.update(dt)

assertion("bomb has exploded", bomb.has_exploded)

tile = (0,0)
assertion("tile " + str(tile) + " has flame and danger value = 0", test_map.tile_has_flame(tile) and test_map.get_danger_value(tile) == 0)
tile = (1,0)
assertion("tile " + str(tile) + " has flame and danger value = 0", test_map.tile_has_flame(tile) and test_map.get_danger_value(tile) == 0)
tile = (2,0)
assertion("tile " + str(tile) + " has flame and danger value = 0", test_map.tile_has_flame(tile) and test_map.get_danger_value(tile) == 0)
tile = (1,1)
assertion("tile " + str(tile) + " has flame and danger value = 0", test_map.tile_has_flame(tile) and test_map.get_danger_value(tile) == 0)
tile = (0,1)
assertion("tile " + str(tile) + " doesn't have flame and danger value != 0", not test_map.tile_has_flame(tile) and test_map.get_danger_value(tile) != 0)

assertion("player 0 is dead",player.is_dead())

actions = [(1,bombman.PlayerKeyMaps.ACTION_RIGHT)]

for i in range(30):
  print("moving player 1 to the right using inputs, dt = " + str(dt))
  player1.react_to_inputs(actions,dt,test_map)
  test_map.update(dt)

assertion("player 1 tile position = (14,0)",player1.get_tile_position() == (14,0))

tile = (2,0)
assertion("tile " + str(tile) + " is walkable (destroyed by flame)", test_map.tile_is_walkable(tile))
tile = (3,0)
assertion("tile " + str(tile) + " is not walkable", not test_map.tile_is_walkable(tile))
tile = (1,2)
assertion("tile " + str(tile) + " is walkable (destroyed by flame)", test_map.tile_is_walkable(tile))

print("making players 1 and 2 lay bombs")
actions = [(1,bombman.PlayerKeyMaps.ACTION_BOMB),(2,bombman.PlayerKeyMaps.ACTION_BOMB)]

player1.react_to_inputs(actions,dt,test_map)
player2.react_to_inputs(actions,dt,test_map)
test_map.update(dt)

assertion("2 bombs on map",len(test_map.get_bombs()) == 2)

tile = (0,0)
assertion("tile " + str(tile) + " - danger value is safe",test_map.get_danger_value(tile) >= bombman.GameMap.SAFE_DANGER_VALUE)
tile = (5,6)
assertion("tile " + str(tile) + " - danger value = 0",test_map.get_danger_value(tile) == 0)
tile = player2.get_tile_position()
assertion("tile 1 up from player 2 danger value >= bom explosion time - dt",test_map.get_danger_value(tile) >= bombman.Bomb.BOMB_EXPLODES_IN - dt)

for i in range(40):
  print("updating map, dt = " + str(dt))
  test_map.update(dt)

assertion("player 1 and player 2 are dead, player 3 is alive",player1.is_dead() and player2.is_dead() and not player3.is_dead())
assertion("map state = STATE_FINISHING",test_map.get_state() == bombman.GameMap.STATE_FINISHING)
assertion("number of block tiles on map = 105",test_map.get_number_of_block_tiles() == 105)

print("wait for a while")

for i in range(50):
  test_map.update(dt)

assertion("map state = STATE_GAME_OVER",test_map.get_state() == bombman.GameMap.STATE_GAME_OVER)
assertion("map winning team = 3",test_map.get_winner_team() == 3)

#       ================
#       test time limit
#       ================

print("setting time limit: increase from no limit, then decrease twice (wraps around)")
test_play_setup = bombman.PlaySetup()
assertion("time limit = 0 by default",test_play_setup.get_time_limit() == 0)
test_play_setup.increase_time_limit()
assertion("time limit = 60",test_play_setup.get_time_limit() == 60)
test_play_setup.decrease_time_limit()
test_play_setup.decrease_time_limit()
assertion("time limit = last option",test_play_setup.get_time_limit() == bombman.PlaySetup.TIME_LIMIT_OPTIONS[-1])

assertion("map without time limit has no time left",test_map.get_time_left() == None)

test_play_setup.set_time_limit(60)
test_map = bombman.GameMap(map_data,test_play_setup,0,0)
assertion("time left = limit + start delay before start",test_map.get_time_left() == 60000 + bombman.GameMap.START_GAME_AFTER)

print("playing until the time runs out")

for i in range((bombman.GameMap.START_GAME_AFTER + 60000) // 100 - 1):
  test_map.update(100)

assertion("map state = STATE_PLAYING right before time is up",test_map.get_state() == bombman.GameMap.STATE_PLAYING)
test_map.update(100)
assertion("time is up",test_map.time_is_up())
assertion("map state = STATE_FINISHING after time is up",test_map.get_state() == bombman.GameMap.STATE_FINISHING)

for i in range(60):
  test_map.update(100)

assertion("map state = STATE_GAME_OVER",test_map.get_state() == bombman.GameMap.STATE_GAME_OVER)
assertion("time up = draw",test_map.get_winner_team() == -1)

#       =================
#       test other things
#       =================

assertion("ACTION_DOWN is opposite of ACTION_UP",bombman.PlayerKeyMaps.get_opposite_action(bombman.PlayerKeyMaps.ACTION_UP) == bombman.PlayerKeyMaps.ACTION_DOWN)
assertion("ACTION_LEFT is opposite of ACTION_RIGHT",bombman.PlayerKeyMaps.get_opposite_action(bombman.PlayerKeyMaps.ACTION_LEFT) == bombman.PlayerKeyMaps.ACTION_RIGHT)

print("init game")
game = bombman.Game()

print("init animation")

animation = bombman.Animation(os.path.join(bombman.Game.RESOURCE_PATH,"animation_explosion"),1,10,".png",7)

print("init main menu")
main_menu = bombman.MainMenu(game.sound_player)

main_menu.process_inputs([])     # needed

print("test pause menu restart option")

pause_menu = bombman.PlayMenu(game.sound_player)

assertion(
    "pause menu has resume, restart and main menu options",
    pause_menu.get_items()[0] == ("resume","restart game","to main menu")
)

pause_menu.selected_item = (1,0)

pause_menu.action_pressed(bombman.PlayerKeyMaps.ACTION_BOMB)

assertion(
    "restart option asks for confirmation",
    pause_menu.get_state() == bombman.Menu.MENU_STATE_CONFIRM_PROMPT
)

print("test random map selection")

map_select_menu = bombman.MapSelectMenu(game.sound_player)

map_count = len(map_select_menu.map_filenames)

refill_threshold = max(1, map_count // 2)
selections_before_refill = map_count - refill_threshold
randomized_map_names = []
previous_map_name = None

for i in range(selections_before_refill + 1):
    selected_map_name = map_select_menu.get_random_map_name(previous_map_name)
    randomized_map_names.append(selected_map_name)
    previous_map_name = selected_map_name

first_selection_cycle = randomized_map_names[:-1]
next_random_map = randomized_map_names[-1]

assertion(
    "random selection returns only available map names",
    map_count > 1 and all(name in map_select_menu.map_filenames for name in randomized_map_names)
)
assertion(
    "random selection does not repeat within a bag cycle",
    map_count > 1 and len(set(first_selection_cycle)) == len(first_selection_cycle)
)
assertion(
    "random selection avoids repetition when the bag is renewed",
    map_count > 1 and next_random_map != first_selection_cycle[-1]
)

saved_map_filenames = map_select_menu.map_filenames
saved_random_map_bag = map_select_menu.random_map_bag
map_select_menu.map_filenames = []
assertion(
    "random selection returns None when no maps are available",
    map_select_menu.get_random_map_name() is None
)
map_select_menu.map_filenames = saved_map_filenames
map_select_menu.random_map_bag = saved_random_map_bag

print("press down and right")
actions = [(0,bombman.PlayerKeyMaps.ACTION_DOWN),(0,bombman.PlayerKeyMaps.ACTION_RIGHT)]
main_menu.process_inputs(actions)

print("scrolling (should do nothing)")
main_menu.scroll(True)

assertion("scroll position = 0",main_menu.scroll_position == 0)
assertion("menu state = MENU_STATE_SELECTING",main_menu.get_state() == bombman.Menu.MENU_STATE_SELECTING)
assertion("selected item = (1,0)",main_menu.get_selected_item() == (1,0))

print("press bomb")
actions = [(0,bombman.PlayerKeyMaps.ACTION_BOMB)]
main_menu.process_inputs(actions)
assertion("menu state = MENU_STATE_CONFIRM",main_menu.get_state() == bombman.Menu.MENU_STATE_CONFIRM)

print("results screen: tie between teams 2 and 3, team 3 has two players")
results_players = test_map.get_players()
for result_player, team, wins in zip(results_players,(2,3,3,0),(1,1,1,0)):
  result_player.set_team_number(team)
  result_player.set_wins(wins)

result_menu = bombman.ResultMenu(game.sound_player)
result_menu.set_results(results_players)
assertion("tie announces both teams",result_menu.get_text().startswith("Winners teams are: "))
assertion("each winning team listed once",result_menu.get_text().split("\n")[0].count(bombman.Game.COLOR_NAMES[3]) == 1)

print("results screen: single team with two players")
results_players[0].set_wins(0)
result_menu.set_results(results_players)
assertion("single winning team announced",result_menu.get_text().startswith("Winner team is "))

print("init key map")
key_maps = bombman.PlayerKeyMaps()

print("set some keys")
key_maps.set_one_key_map(pygame.K_a,0,bombman.PlayerKeyMaps.ACTION_UP)
key_maps.set_one_key_map(pygame.K_ESCAPE,1,bombman.PlayerKeyMaps.ACTION_DOWN)
key_maps.set_one_key_map(pygame.K_b,0,bombman.PlayerKeyMaps.ACTION_BOMB)
key_maps.set_one_key_map(pygame.K_c,0,bombman.PlayerKeyMaps.ACTION_LEFT)

key_map0 = key_maps.get_players_key_mapping(0)
key_map1 = key_maps.get_players_key_mapping(1)

assertion("action up, player 0 = 'a'",key_map0[bombman.PlayerKeyMaps.ACTION_UP] == pygame.K_a)
assertion("action left, player 0 = 'c'",key_map0[bombman.PlayerKeyMaps.ACTION_LEFT] == pygame.K_c)
assertion("action down, player 1 = 'esc'",key_map1[bombman.PlayerKeyMaps.ACTION_DOWN] == pygame.K_ESCAPE)

print("init settings and set some values")

settings = bombman.Settings(key_maps)
settings.player_key_maps.set_one_key_map(pygame.K_a,0,bombman.PlayerKeyMaps.ACTION_UP)

settings.music_volume = 0.3
settings.sound_volume = 0
settings.screen_resolution = (1920,1080)
settings.fullscreen = True
settings.control_by_mouse = True

print("save and reload settings to/from string")

settings_string = settings.save_to_string()
settings.load_from_string(settings_string)

assertion("music volume",settings.music_volume == 0.3)
assertion("sound volume",settings.sound_volume == 0)
assertion("music on",settings.music_is_on())
assertion("sound off",not settings.sound_is_on())
assertion("screen resolution",settings.screen_resolution == (1920,1080))
assertion("fullscreen",settings.fullscreen)
assertion("mouse control",settings.control_by_mouse)
assertion("key map - action up, player 0 = 'a'",settings.player_key_maps.get_players_key_mapping(0)[bombman.PlayerKeyMaps.ACTION_UP] == pygame.K_a)

#       ==========================================
#       additional regression and boundary tests
#       ==========================================

print("validate every available map")
map_filenames = sorted(
    filename for filename in os.listdir(bombman.Game.MAP_PATH)
    if os.path.isfile(os.path.join(bombman.Game.MAP_PATH, filename))
)
assertion("map directory contains map files", len(map_filenames) > 0)

for map_filename in map_filenames:
  map_is_valid = False
  try:
    map_path = os.path.join(bombman.Game.MAP_PATH, map_filename)
    with open(map_path, "r") as map_file:
      map_data = map_file.read()

    loaded_map = bombman.GameMap(map_data, bombman.PlaySetup(), None)
    loaded_tiles = loaded_map.get_tiles()
    correct_dimensions = (
      len(loaded_tiles) == bombman.GameMap.MAP_HEIGHT and
      all(len(row) == bombman.GameMap.MAP_WIDTH for row in loaded_tiles)
    )
    valid_starting_positions = all(
      loaded_map.tile_is_withing_map(bombman.Positionable.position_to_tile(position)) and
      loaded_map.tile_is_walkable(bombman.Positionable.position_to_tile(position))
      for position in loaded_map.get_starting_positions()
    )
    counted_blocks = sum(
      1
      for row in loaded_tiles
      for tile in row
      if tile.kind == bombman.MapTile.TILE_BLOCK
    )
    correct_block_count = counted_blocks == loaded_map.get_number_of_block_tiles()
    map_is_valid = correct_dimensions and valid_starting_positions and correct_block_count
  except Exception as map_error:
    print("  MAP ERROR: " + map_filename + ": " + str(map_error))

  assertion(
    "map '" + map_filename + "' loads with valid dimensions, spawn points and block count",
    map_is_valid
  )


def create_test_map(spawn_positions, wall_positions=(), block_positions=(), lava_positions=(), team_numbers=None, special_positions=None):
  """Create a small deterministic map using the production map parser."""
  grid = [
    ["." for x in range(bombman.GameMap.MAP_WIDTH)]
    for y in range(bombman.GameMap.MAP_HEIGHT)
  ]

  for player_number, position in enumerate(spawn_positions):
    x, y = position
    grid[y][x] = str(player_number)

  for x, y in wall_positions:
    grid[y][x] = "#"

  for x, y in block_positions:
    grid[y][x] = "x"

  for x, y in lava_positions:
    grid[y][x] = "V"

  for (x, y), character in (special_positions or {}).items():
    grid[y][x] = character

  map_data = "testenv;;;" + "".join("".join(row) for row in grid)

  play_setup = bombman.PlaySetup()
  play_setup.player_slots = [None for i in range(10)]

  for player_number in range(len(spawn_positions)):
    team_number = team_numbers[player_number] if team_numbers is not None else player_number
    play_setup.player_slots[player_number] = (player_number, team_number)

  return bombman.GameMap(map_data, play_setup, None)


print("test player collision against a wall and map boundary")
wall_collision_map = create_test_map([(1, 1)], wall_positions=[(2, 1)])
wall_collision_map.state = bombman.GameMap.STATE_PLAYING
wall_collision_player = wall_collision_map.get_players()[0]
wall_collision_player.react_to_inputs(
  [(0, bombman.PlayerKeyMaps.ACTION_RIGHT)], 200, wall_collision_map
)
assertion(
  "player cannot move through a wall",
  tuple(wall_collision_player.get_position()) == (1.5, 1.5)
)

boundary_collision_map = create_test_map([(0, 1)])
boundary_collision_map.state = bombman.GameMap.STATE_PLAYING
boundary_collision_player = boundary_collision_map.get_players()[0]
boundary_collision_player.react_to_inputs(
  [(0, bombman.PlayerKeyMaps.ACTION_LEFT)], 200, boundary_collision_map
)
assertion(
  "player cannot move outside the left map boundary",
  tuple(boundary_collision_player.get_position()) == (0.5, 1.5)
)


print("test bomb placement, explosion range and block destruction")
bomb_test_map = create_test_map(
  [(1, 1)],
  wall_positions=[(7, 4)],
  block_positions=[(8, 5)]
)
bomb_test_player = bomb_test_map.get_players()[0]
initial_bombs_left = bomb_test_player.get_bombs_left()
bomb_test_player.lay_bomb(bomb_test_map, (7, 5))
placed_bomb = bomb_test_map.bomb_on_tile((7, 5))
assertion(
  "laying a bomb registers it and consumes one available bomb",
  placed_bomb is not None and bomb_test_player.get_bombs_left() == initial_bombs_left - 1
)

bomb_test_map.bomb_explodes(placed_bomb)
assertion(
  "exploded bomb is removed and returned to the player's bomb inventory",
  placed_bomb.has_exploded and placed_bomb not in bomb_test_map.get_bombs() and
  bomb_test_player.get_bombs_left() == initial_bombs_left
)
assertion(
  "explosion creates flame on the bomb tile and adjacent destructible block",
  bomb_test_map.tile_has_flame((7, 5)) and bomb_test_map.tile_has_flame((8, 5))
)
assertion(
  "explosion does not pass through a wall or destructible block",
  not bomb_test_map.tile_has_flame((7, 4)) and
  not bomb_test_map.tile_has_flame((7, 3)) and
  not bomb_test_map.tile_has_flame((9, 5))
)

bomb_test_map.update(1001)
bomb_test_map.update(1)
assertion(
  "block hit by an explosion is removed after the flame burns out",
  bomb_test_map.get_tile_at((8, 5)).kind == bombman.MapTile.TILE_FLOOR and
  bomb_test_map.get_number_of_block_tiles() == 0
)


print("test chain reaction between bombs")
chain_test_map = create_test_map([(1, 1)])
chain_test_player = chain_test_map.get_players()[0]
first_chain_bomb = bombman.Bomb(chain_test_player)
first_chain_bomb.move_to_tile_center((5, 5))
second_chain_bomb = bombman.Bomb(chain_test_player)
second_chain_bomb.move_to_tile_center((6, 5))
chain_test_map.add_bomb(first_chain_bomb)
chain_test_map.add_bomb(second_chain_bomb)
chain_test_map.bomb_explodes(first_chain_bomb)
chain_test_map.update(1)
assertion(
  "flame from one bomb detonates an adjacent bomb",
  first_chain_bomb.has_exploded and second_chain_bomb.has_exploded and
  len(chain_test_map.get_bombs()) == 0
)


print("test additional AI map evaluation cases")
ai_test_map = create_test_map(
  [(1, 1)],
  wall_positions=[(2, 1)],
  block_positions=[(3, 1)],
  lava_positions=[(4, 1)]
)
ai_test = bombman.AI(ai_test_map.get_players()[0], ai_test_map)
assertion("AI considers an ordinary floor tile escapable", ai_test.tile_is_escapable((1, 1)))
assertion("AI does not consider a wall escapable", not ai_test.tile_is_escapable((2, 1)))
assertion("AI does not consider a destructible block escapable", not ai_test.tile_is_escapable((3, 1)))
assertion("AI does not consider lava escapable", not ai_test.tile_is_escapable((4, 1)))
assertion("AI does not consider an outside-map tile escapable", not ai_test.tile_is_escapable((-1, 1)))

trapped_test_map = create_test_map(
  [(7, 5)],
  wall_positions=[(7, 4), (8, 5), (7, 6), (6, 5)]
)
trapped_ai = bombman.AI(trapped_test_map.get_players()[0], trapped_test_map)
assertion("AI identifies a player surrounded by walls as trapped", trapped_ai.is_trapped())

free_test_map = create_test_map([(7, 5)])
free_ai = bombman.AI(free_test_map.get_players()[0], free_test_map)
assertion("AI does not identify a player with open exits as trapped", not free_ai.is_trapped())

nearby_test_map = create_test_map(
  [(5, 5), (6, 5), (5, 6)],
  team_numbers=[0, 1, 0]
)
nearby_players = nearby_test_map.get_players()
nearby_ai = bombman.AI(nearby_players[0], nearby_test_map)
assertion(
  "AI counts nearby enemies and allies separately",
  nearby_ai.players_nearby() == (1, 1)
)
nearby_players[2].state = bombman.Player.STATE_DEAD
assertion(
  "AI ignores dead players when counting nearby players",
  nearby_ai.players_nearby() == (1, 0)
)


print("test power-up effects and item accounting")
powerup_player = bombman.Player()
initial_bombs_left = powerup_player.get_bombs_left()
powerup_player.give_item(bombman.GameMap.ITEM_BOMB)
assertion(
  "bomb item increases available bomb inventory",
  powerup_player.get_bombs_left() == initial_bombs_left + 1 and
  powerup_player.get_item_count(bombman.GameMap.ITEM_BOMB) == 2
)
powerup_player.give_item(bombman.GameMap.ITEM_FLAME)
assertion("flame item increases flame length", powerup_player.get_flame_length() == 2)
powerup_player.give_item(bombman.GameMap.ITEM_SUPERFLAME)
assertion(
  "superflame sets flame length to cover the map dimension",
  powerup_player.get_flame_length() == max(bombman.GameMap.MAP_WIDTH, bombman.GameMap.MAP_HEIGHT)
)
powerup_player.give_item(bombman.GameMap.ITEM_MULTIBOMB)
assertion(
  "multibomb enables simultaneous bomb placement",
  powerup_player.has_multibomb and powerup_player.get_multibomb_count() == powerup_player.get_bombs_left()
)
powerup_player.speed = bombman.Player.MAX_SPEED - 1
powerup_player.give_item(bombman.GameMap.ITEM_SPEEDUP)
powerup_player.give_item(bombman.GameMap.ITEM_SPEEDUP)
assertion("speed upgrades are capped at maximum speed", powerup_player.speed == bombman.Player.MAX_SPEED)
powerup_player.give_item(bombman.GameMap.ITEM_SPRING)
powerup_player.give_item(bombman.GameMap.ITEM_SHOE)
powerup_player.give_item(bombman.GameMap.ITEM_BOXING_GLOVE)
powerup_player.give_item(bombman.GameMap.ITEM_THROWING_GLOVE)
assertion(
  "spring, shoe, boxing glove and throwing glove activate their abilities",
  powerup_player.bombs_have_spring() and powerup_player.has_kicking_shoe() and
  powerup_player.can_box() and powerup_player.can_throw()
)

random_item_player = bombman.Player()
original_random_choice = bombman.random.choice
try:
  bombman.random.choice = lambda choices: bombman.GameMap.ITEM_BOMB
  random_item_player.give_item(bombman.GameMap.ITEM_RANDOM)
finally:
  bombman.random.choice = original_random_choice
assertion(
  "random item applies the selected power-up and records the random item",
  random_item_player.get_bombs_left() == 2 and
  random_item_player.get_item_count(bombman.GameMap.ITEM_RANDOM) == 1
)


def new_playing_test_map(spawn_positions, **kwargs):
  result = create_test_map(spawn_positions, **kwargs)
  result.state = bombman.GameMap.STATE_PLAYING
  return result


print("test multibomb and detonator actions")
multibomb_map = new_playing_test_map([(3, 3)])
multibomb_player = multibomb_map.get_players()[0]
multibomb_player.give_item(bombman.GameMap.ITEM_MULTIBOMB)
multibomb_player.bombs_left = 3
multibomb_player.react_to_inputs([(0, bombman.PlayerKeyMaps.ACTION_BOMB_DOUBLE)], 100, multibomb_map)
multibomb_positions = sorted(bomb.get_tile_position() for bomb in multibomb_map.get_bombs())
assertion(
  "multibomb action places consecutive bombs in facing direction",
  multibomb_positions == [(3, 4), (3, 5), (3, 6)] and multibomb_player.get_bombs_left() == 0
)

detonator_map = new_playing_test_map([(1, 1)])
detonator_player = detonator_map.get_players()[0]
detonator_player.give_item(bombman.GameMap.ITEM_DETONATOR)
detonator_player.lay_bomb(detonator_map, (5, 5))
detonator_bomb = detonator_map.bomb_on_tile((5, 5))
assertion(
  "detonator item equips the next three bombs",
  detonator_bomb is not None and detonator_bomb.has_detonator() and detonator_player.detonator_bombs_left == 2
)
detonator_player.react_to_inputs([(0, bombman.PlayerKeyMaps.ACTION_SPECIAL)], 100, detonator_map)
assertion(
  "special action detonates a bomb equipped with a detonator",
  detonator_bomb.has_exploded and detonator_bomb not in detonator_map.get_bombs()
)


print("test disease effects and expiration")
short_flame_map = new_playing_test_map([(1, 1)])
short_flame_player = short_flame_map.get_players()[0]
short_flame_player.set_disease(bombman.Player.DISEASE_SHORT_FLAME, 1000)
short_flame_player.lay_bomb(short_flame_map, (5, 5))
short_flame_bomb = short_flame_map.bomb_on_tile((5, 5))
assertion("short-flame disease limits the next bomb flame length", short_flame_bomb.flame_length == 1)

fast_bomb_map = new_playing_test_map([(1, 1)])
fast_bomb_player = fast_bomb_map.get_players()[0]
fast_bomb_player.set_disease(bombman.Player.DISEASE_FAST_BOMB, 1000)
fast_bomb_player.lay_bomb(fast_bomb_map, (5, 5))
fast_bomb = fast_bomb_map.bomb_on_tile((5, 5))
assertion(
  "fast-bomb disease reduces the bomb fuse",
  fast_bomb.explodes_in == bombman.Bomb.EXPLODES_IN_QUICK
)

no_bomb_map = new_playing_test_map([(1, 1)])
no_bomb_player = no_bomb_map.get_players()[0]
no_bomb_player.set_disease(bombman.Player.DISEASE_NO_BOMB, 1000)
no_bomb_player.react_to_inputs([(0, bombman.PlayerKeyMaps.ACTION_BOMB)], 100, no_bomb_map)
assertion("no-bomb disease prevents bomb placement", len(no_bomb_map.get_bombs()) == 0)

reverse_map = new_playing_test_map([(1, 1)])
reverse_player = reverse_map.get_players()[0]
reverse_player.move_to_tile_center((5, 5))
reverse_player.set_disease(bombman.Player.DISEASE_REVERSE_CONTROLS, 1000)
reverse_player.react_to_inputs([(0, bombman.PlayerKeyMaps.ACTION_RIGHT)], 100, reverse_map)
assertion(
  "reverse-controls disease reverses horizontal movement",
  reverse_player.get_position()[0] < 5.5 and reverse_player.get_position()[1] == 5.5
)

slow_map = new_playing_test_map([(1, 1)])
slow_player = slow_map.get_players()[0]
slow_player.move_to_tile_center((5, 5))
slow_player.set_disease(bombman.Player.DISEASE_SLOW, 100)
slow_player.react_to_inputs([(0, bombman.PlayerKeyMaps.ACTION_RIGHT)], 100, slow_map)
assertion(
  "slow disease reduces movement speed and expires at zero time",
  abs(slow_player.get_position()[0] - 5.65) < 0.0001 and
  slow_player.get_disease() == bombman.Player.DISEASE_NONE and slow_player.get_disease_time() == 0
)

diarrhea_map = new_playing_test_map([(1, 1)])
diarrhea_player = diarrhea_map.get_players()[0]
diarrhea_player.set_disease(bombman.Player.DISEASE_DIARRHEA, 1000)
diarrhea_player.react_to_inputs([], 100, diarrhea_map)
assertion(
  "diarrhea disease automatically places a bomb",
  diarrhea_map.tile_has_bomb((1, 1))
)

disease_transmission_map = new_playing_test_map([(5, 5), (6, 5)])
infected_player, healthy_player = disease_transmission_map.get_players()
infected_player.move_to_tile_center((5, 5))
healthy_player.move_to_tile_center((5, 5))
infected_player.set_disease(bombman.Player.DISEASE_SLOW, 1200)
disease_transmission_map.update(1)
assertion(
  "disease spreads to a healthy player sharing the same tile",
  healthy_player.get_disease() == bombman.Player.DISEASE_SLOW and healthy_player.get_disease_time() == 1200
)


print("test teleport and trampoline transitions")
teleport_map = new_playing_test_map(
  [(1, 1)],
  special_positions={(3, 3): "A", (10, 8): "A"}
)
teleport_player = teleport_map.get_players()[0]
teleport_player.move_to_tile_center((3, 3))
teleport_player.teleport(teleport_map)
assertion(
  "teleport endpoints are paired in both directions",
  teleport_map.get_tile_at((3, 3)).destination_teleport == (10, 8) and
  teleport_map.get_tile_at((10, 8)).destination_teleport == (3, 3)
)
assertion(
  "player enters teleporting state with the paired destination",
  teleport_player.is_teleporting() and teleport_player.get_teleport_destination() == (10, 8)
)
teleport_player.react_to_inputs([], bombman.Player.TELEPORT_DURATION // 2 + 1, teleport_map)
teleport_map.update(1)
assertion(
  "player is moved to the destination during teleport transition",
  teleport_player.get_tile_position() == (10, 8)
)
teleport_player.react_to_inputs([], bombman.Player.TELEPORT_DURATION // 2, teleport_map)
assertion(
  "teleport transition finishes and clears its destination",
  not teleport_player.is_teleporting() and teleport_player.get_teleport_destination() is None
)

teleport_safety_map = new_playing_test_map(
  [(1, 1)],
  special_positions={(3, 3): "A", (10, 8): "A"}
)
teleport_safety_player = teleport_safety_map.get_players()[0]
teleport_safety_player.move_to_tile_center((3, 3))
teleport_safety_player.teleport(teleport_safety_map)
teleport_flame = bombman.Flame()
teleport_flame.player = teleport_safety_player
teleport_safety_map.get_tile_at((3, 3)).flames.append(teleport_flame)
teleport_safety_map.update(1)
assertion(
  "player is protected from flame damage during teleport transition",
  not teleport_safety_player.is_dead()
)

trampoline_map = new_playing_test_map(
  [(1, 1)],
  special_positions={(7, 5): "T"}
)
trampoline_player = trampoline_map.get_players()[0]
trampoline_player.move_to_tile_center((7, 5))
trampoline_player.send_to_air(trampoline_map)
jump_destination = trampoline_player.get_jump_destination()
assertion(
  "trampoline selects a valid walkable landing tile",
  trampoline_player.is_in_air() and jump_destination is not None and
  trampoline_map.tile_is_walkable(jump_destination) and
  trampoline_map.get_tile_at(jump_destination).special_object is None
)
trampoline_player.react_to_inputs([], bombman.Player.JUMP_DURATION // 2 + 1, trampoline_map)
trampoline_map.update(1)
assertion(
  "player reaches the landing tile during the jump",
  trampoline_player.get_tile_position() == jump_destination
)
trampoline_player.react_to_inputs([], bombman.Player.JUMP_DURATION // 2, trampoline_map)
assertion(
  "jump transition finishes and clears its destination",
  not trampoline_player.is_in_air() and trampoline_player.get_jump_destination() is None
)


print("test bomb kicking and boxing")
kicking_map = new_playing_test_map([(1, 1)])
kicking_player = kicking_map.get_players()[0]
kicking_player.give_item(bombman.GameMap.ITEM_SHOE)
kicking_bomb = bombman.Bomb(kicking_player)
kicking_bomb.move_to_tile_center((2, 1))
kicking_map.add_bomb(kicking_bomb)
kicking_player.react_to_inputs([(0, bombman.PlayerKeyMaps.ACTION_RIGHT)], 200, kicking_map)
assertion(
  "kicking shoe starts rolling a bomb in the direction of movement",
  kicking_bomb.movement == bombman.Bomb.BOMB_ROLLING_RIGHT
)

boxing_map = new_playing_test_map([(1, 1)])
boxing_player = boxing_map.get_players()[0]
boxing_player.give_item(bombman.GameMap.ITEM_BOXING_GLOVE)
boxing_bomb = bombman.Bomb(boxing_player)
boxing_bomb.move_to_tile_center((2, 1))
boxing_map.add_bomb(boxing_bomb)
boxing_player.react_to_inputs(
  [(0, bombman.PlayerKeyMaps.ACTION_RIGHT), (0, bombman.PlayerKeyMaps.ACTION_SPECIAL)],
  200,
  boxing_map
)
assertion(
  "boxing glove sends a bomb flying when the player punches it",
  boxing_bomb.movement == bombman.Bomb.BOMB_FLYING and
  boxing_bomb.flight_info.direction == (1, 0)
)


print("test map item pickup and lava hazard")
pickup_map = new_playing_test_map([(5, 5)])
pickup_player = pickup_map.get_players()[0]
initial_flame_length = pickup_player.get_flame_length()
pickup_map.get_tile_at((5, 5)).item = bombman.GameMap.ITEM_FLAME
pickup_map.update(1)
assertion(
  "player picks up an item from the tile and the item is removed",
  pickup_player.get_flame_length() == initial_flame_length + 1 and
  pickup_map.get_tile_at((5, 5)).item is None
)

lava_map = new_playing_test_map([(1, 1)], lava_positions=[(5, 5)])
lava_player = lava_map.get_players()[0]
lava_player.move_to_tile_center((5, 5))
lava_map.update(1)
assertion("player is eliminated when standing on lava", lava_player.is_dead())


print("test spring bombs and throwing glove")
spring_map = new_playing_test_map([(1, 1)], wall_positions=[(4, 1)])
spring_player = spring_map.get_players()[0]
spring_player.give_item(bombman.GameMap.ITEM_SPRING)
spring_bomb = bombman.Bomb(spring_player)
spring_bomb.set_position((3.7, 1.5))
spring_bomb.movement = bombman.Bomb.BOMB_ROLLING_RIGHT
spring_map.add_bomb(spring_bomb)
spring_map.update(100)
assertion(
  "spring bomb reverses direction after hitting a wall",
  spring_bomb.movement == bombman.Bomb.BOMB_ROLLING_LEFT
)

throwing_map = new_playing_test_map([(2, 1)])
throwing_player = throwing_map.get_players()[0]
throwing_player.give_item(bombman.GameMap.ITEM_THROWING_GLOVE)
throwing_player.state = bombman.Player.STATE_IDLE_RIGHT
throwing_player.lay_bomb(throwing_map)
throwing_bomb = throwing_map.bomb_on_tile((2, 1))
throwing_player.react_to_inputs([(0, bombman.PlayerKeyMaps.ACTION_BOMB_DOUBLE)], 100, throwing_map)
assertion(
  "throwing glove launches a bomb from the player's tile",
  throwing_bomb is not None and throwing_bomb.movement == bombman.Bomb.BOMB_FLYING and
  throwing_bomb.flight_info.direction == (1, 0) and throwing_player.is_throwing()
)


print("test key mapping conflict resolution")
conflict_key_maps = bombman.PlayerKeyMaps()
conflict_key_maps.set_one_key_map(pygame.K_z, 0, bombman.PlayerKeyMaps.ACTION_UP)
conflict_key_maps.set_one_key_map(pygame.K_x, 0, bombman.PlayerKeyMaps.ACTION_UP)
assertion(
  "remapping an action removes its previous key",
  conflict_key_maps.get_players_key_mapping(0)[bombman.PlayerKeyMaps.ACTION_UP] == pygame.K_x and
  pygame.K_z not in conflict_key_maps.key_maps
)
conflict_key_maps.set_one_key_map(pygame.K_x, 1, bombman.PlayerKeyMaps.ACTION_BOMB)
assertion(
  "assigning an occupied key removes its previous player mapping",
  conflict_key_maps.get_players_key_mapping(0)[bombman.PlayerKeyMaps.ACTION_UP] is None and
  conflict_key_maps.get_players_key_mapping(1)[bombman.PlayerKeyMaps.ACTION_BOMB] == pygame.K_x
)

#       ==================================================================
#       test active power-ups HUD and detailed "How to play" tutorial menu
#       ==================================================================

print("testing active power-ups, temporary effects, HUD rendering and How to Play guide")

hud_setup = bombman.PlaySetup()
hud_setup.set_time_limit(90)
hud_map = bombman.GameMap("env1;;;" + map_data.split(";")[3],hud_setup,bombman.RoundInfo(1,5))
hud_map.update(3000)

human_players = hud_map.get_human_players()
assertion("1 human player detected by default",len(human_players) == 1 and human_players[0].get_number() == 0)

p_hud = human_players[0]
default_keys = bombman.PlayerKeyMaps()

assertion("no active bonus effects on empty start",len(p_hud.get_active_effects(hud_map,default_keys)) == 0)

p_hud.give_item(bombman.GameMap.ITEM_SHOE,hud_map)
p_hud.give_item(bombman.GameMap.ITEM_BOXING_GLOVE,hud_map)
p_hud.give_item(bombman.GameMap.ITEM_DETONATOR,hud_map)
p_hud.set_disease(bombman.Player.DISEASE_REVERSE_CONTROLS,15000)
hud_map.start_earthquake()

active_effects = p_hud.get_active_effects(hud_map,default_keys)
effect_names = [e["name"] for e in active_effects]

assertion("Curse: Reverse listed first as negative timed effect",active_effects[0]["name"] == "Curse: Reverse" and active_effects[0]["is_negative"] and active_effects[0]["is_timed"])
assertion("Curse: Earthquake listed while active","Curse: Earthquake" in effect_names)
assertion("Detonator listed with 3 charges",any(e["name"] == "Detonator" and e["badge"] == "3 left" for e in active_effects))
assertion("Boxing Glove description shows mapped special key [V]",any(e["name"] == "Boxing Glove" and "[V]" in e["description"] for e in active_effects))
assertion("Kicking Shoe has non-empty description",any(e["name"] == "Kicking Shoe" and len(e["description"]) > 10 for e in active_effects))
assertion("overhead curse status present while diseased",p_hud.get_overhead_status() != None and "REVERSE" in p_hud.get_overhead_status()[0])

# render HUD in both compact top-bar (960x720) and widescreen sidebar (1280x720) modes
game.settings.screen_resolution = (960,720)
game.apply_screen_settings()
rendered_960 = game.renderer.render_map(hud_map,default_keys)
assertion("rendered 960x720 surface has right dimensions",rendered_960.get_size() == (960,720))

game.settings.screen_resolution = (1280,720)
game.apply_screen_settings()
rendered_1280 = game.renderer.render_map(hud_map,default_keys)
assertion("rendered 1280x720 surface has right dimensions",rendered_1280.get_size() == (1280,720))

# expire disease and earthquake and check they are removed from active effects
p_hud.react_to_inputs([],16000,hud_map)
hud_map.update(11000)
active_after_expiry = p_hud.get_active_effects(hud_map,default_keys)
names_after_expiry = [e["name"] for e in active_after_expiry]
assertion("expired curse and earthquake removed from active effects","Curse: Reverse" not in names_after_expiry and "Curse: Earthquake" not in names_after_expiry)
assertion("permanent power-ups remain on screen after temporary curses expire","Kicking Shoe" in names_after_expiry and "Boxing Glove" in names_after_expiry)
assertion("overhead status cleared after curse expires",p_hud.get_overhead_status() == None)

# test How to Play (TutorialMenu) tabs, detailed descriptions and rendering
tutorial = game.menu_tutorial
tutorial.update_text()
tutorial_text = tutorial.get_text()
assertion("How to Play documents all 11 power-ups",all(entry[1] in tutorial_text for entry in bombman.TutorialMenu.POWERUP_GUIDE))
assertion("How to Play documents all 8 skull curses",all(bombman.Player.DISEASE_INFO[d][0] in tutorial_text for d in bombman.TutorialMenu.CURSE_ORDER))
assertion("How to Play starts on Controls tab",tutorial.get_current_page() == bombman.TutorialMenu.PAGE_CONTROLS)

tutorial.action_pressed(bombman.PlayerKeyMaps.ACTION_RIGHT)
assertion("pressing RIGHT switches How to Play to Power-Ups tab",tutorial.get_current_page() == bombman.TutorialMenu.PAGE_POWERUPS)
tutorial.action_pressed(bombman.PlayerKeyMaps.ACTION_BOMB)
assertion("confirming a guide tab keeps How to Play open",tutorial.get_state() == bombman.Menu.MENU_STATE_SELECTING)

tutorial.action_pressed(bombman.PlayerKeyMaps.ACTION_RIGHT)
assertion("pressing RIGHT switches How to Play to Skull Curses tab",tutorial.get_current_page() == bombman.TutorialMenu.PAGE_CURSES)

for page_idx in (0,1,2):
  tutorial.set_current_page(page_idx)
  tut_surf = game.renderer.render_menu(tutorial,game)
  assertion("rendered How to Play page " + str(page_idx) + " without error",tut_surf.get_size() == game.settings.screen_resolution)

tutorial.action_pressed(bombman.PlayerKeyMaps.ACTION_RIGHT)
tutorial.action_pressed(bombman.PlayerKeyMaps.ACTION_BOMB)
assertion("confirming Back to Menu exits How to Play",tutorial.get_state() == bombman.Menu.MENU_STATE_CONFIRM)

print("=====================")
print("total errors: " + str(errors_total))
if errors_total:
  raise SystemExit(1)

print("all tests passed")
