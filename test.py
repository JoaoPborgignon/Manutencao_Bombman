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

print("number of players in play setup: " + str(len(test_play_setup.get_slots())))

map_file = open(os.path.join(bombman.Game.MAP_PATH,"classic"))
map_data = map_file.read()
map_file.close()

print("initialising Map object (\"classic\") with play setup")

test_map = bombman.GameMap(map_data,test_play_setup,0,0)

assertion("number of block tiles on map = 122",test_map.get_number_of_block_tiles() == 122)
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
assertion("AI - all escape directions from tile " + str(tile) + " are rated 0",direction_ratings == (0,0,0,0))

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
assertion("number of block tiles on map = 117",test_map.get_number_of_block_tiles() == 117)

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

randomized_map_names = [
    map_select_menu.get_random_map_name()
    for i in range(map_count)
]

assertion(
    "random selection uses every map before repeating",
    map_count > 1 and len(set(randomized_map_names)) == map_count
)

next_random_map = map_select_menu.get_random_map_name(
    randomized_map_names[-1]
)

assertion(
    "random selection avoids repetition when the list is renewed",
    next_random_map != randomized_map_names[-1]
)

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
assertion("action left, player 1 = 'esc'",key_map1[bombman.PlayerKeyMaps.ACTION_DOWN] == pygame.K_ESCAPE)

print("init settings and set some values")

settings = bombman.Settings(key_maps)
settings.player_key_maps.set_one_key_map(pygame.K_a,0,bombman.PlayerKeyMaps.ACTION_UP)

settings.music_volume = 0.3
settings.sound_volume = 0
settings.fullscreen = True
settings.control_by_mouse = True

print("save and reload settings to/from string")

settings_string = settings.save_to_string()
settings.load_from_string(settings_string)

assertion("music volume",settings.music_volume == 0.3)
assertion("sound volume",settings.sound_volume == 0)
assertion("music on",settings.music_is_on())
assertion("sound off",not settings.sound_is_on())
assertion("fullscreen",settings.fullscreen)
assertion("mouse control",settings.control_by_mouse)
assertion("key map - action up, player 0 = 'a'",settings.player_key_maps.get_players_key_mapping(0)[bombman.PlayerKeyMaps.ACTION_UP] == pygame.K_a)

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
