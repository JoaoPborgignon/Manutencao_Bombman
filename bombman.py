#!/usr/bin/env python3
# coding=utf-8
#
# Bombman - free and open-source Bomberman clone
#
# Copyright (C) 2016 Miloslav Číž
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
# ========================== A FEW COMMENTS ===========================
#
# Version numbering system:
#
# major.minor
#
# Major number increases with significant new features added (multiplayer, ...),
# minor number increases with small changes (bug fixes, AI improvements, ...) and
# it does so in this way: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 91, 92, 93, etc.
#
# ---------------------------------------------------------------------
#
# Map string format (may contain spaces and newlines, which will be ignored):
#
# <environment>;<player items>;<map items>;<tiles>
#    
# <environment>   - Name of the environment of the map (affects only visual appearance).
# <player items>  - Items that players have from the start of the game (can be an empty string),
#                   each item is represented by one letter (the same letter can appear multiple times):
#                     f - flame
#                     F - superflame
#                     b - bomb
#                     k - kicking shoe
#                     s - speedup
#                     p - spring
#                     d - disease
#                     m - multibomb
#                     r - random
#                     x - boxing glove
#                     e - detonator
#                     t - throwing glove
# <map items>     - Set of items that will be hidden in block on the map. This is a string of the
#                   same format as in <player items>. If there is more items specified than there is
#                   block tiles, then some items will be left out.
# <tiles>         - Left to right, top to bottom sequenced array of map tiles:
#                     . - floor
#                     x - block (destroyable)
#                     # - wall (undestroyable)
#                     A - teleport A
#                     B - teleport B
#                     T - trampoline
#                     V - lava
#                     u - arrow up, floor tile
#                     r - arrow right, floor tile
#                     d - arrow down, floor tile
#                     l - arrow left, floor tile
#                     U - arrow up, under block tile
#                     R - arrow right, under block tile
#                     D - arrow down, under block tile
#                     L - arrow left, under block tile
#                     <0-9> - starting position of the player specified by the number

import sys
import pygame
import os
import math
import copy
import random
import re
import time

DEBUG_PROFILING = False
DEBUG_FPS = False
DEBUG_VERBOSE = False

#------------------------------------------------------------------------------

def debug_log(message):
  if DEBUG_VERBOSE:      
    print(message)

#------------------------------------------------------------------------------

MINIMUM_PYGAME_VERSION = (2,0,0)

## Exits with a readable message if the installed pygame is too old for the
#  APIs used here (SDL2 event types, sparse key codes).

def check_pygame_version():
  if tuple(pygame.version.vernum)[:3] < MINIMUM_PYGAME_VERSION:
    sys.exit(
      "Bombman needs pygame " + ".".join(str(number) for number in MINIMUM_PYGAME_VERSION) +
      " or newer (found " + pygame.version.ver + "), install the dependencies with: pip install -r requirements.txt")

#------------------------------------------------------------------------------

## Returns all key codes pygame knows about, sorted. Since pygame 2 the codes
#  are sparse (SDL2 puts arrows, modifiers and other special keys above 2 ** 30),
#  so they can no longer be enumerated with range(len(pygame.key.get_pressed())).

def all_pygame_key_codes():
  return sorted(set(
    value for name, value in vars(pygame).items()
    if name.startswith("K_") and isinstance(value,int)))

#==============================================================================

class Profiler(object):
  SHOW_LAST = 10

  #----------------------------------------------------------------------------

  def __init__(self):
    self.sections = {}
    
  #----------------------------------------------------------------------------

  def measure_start(self, section_name):
    if not DEBUG_PROFILING:
      return
      
    if not (section_name in self.sections):
      self.sections[section_name] = [0.0 for i in range(Profiler.SHOW_LAST)]

    section_values = self.sections[section_name]
        
    section_values[0] -= pygame.time.get_ticks()

  #----------------------------------------------------------------------------

  def measure_stop(self, section_name):
    if not DEBUG_PROFILING:
      return
      
    if not section_name in self.sections:
      return
  
    section_values = self.sections[section_name]
    
    section_values[0] += pygame.time.get_ticks()

  #----------------------------------------------------------------------------
     
  def end_of_frame(self):
    for section_name in self.sections:
      section_values = self.sections[section_name]
      section_values.pop()
      section_values.insert(0,0)

  #----------------------------------------------------------------------------
    
  def get_profile_string(self):
    result = "PROFILING INFO:"
    
    section_names = list(self.sections.keys())
    section_names.sort()
    
    for section_name in section_names:
      result += "\n" + section_name.ljust(25) + ": "
      
      section_values = self.sections[section_name]
      
      for i in range(len(section_values)):
        result += str(section_values[i]).ljust(5)
        
      result += " AVG: " + str(sum(section_values) / float(len(section_values)))
        
    return result

#==============================================================================

## Something that has a float position on the map.

class Positionable(object):

  ## How close (in tile units) to a tile's center an object must be to count as centered.

  TILE_CENTER_TOLERANCE = 0.2

  #----------------------------------------------------------------------------

  def __init__(self):
    self.position = (0.0,0.0)

  #----------------------------------------------------------------------------

  def set_position(self,position):
    self.position = position

  #----------------------------------------------------------------------------

  def get_position(self):
    return self.position

  #----------------------------------------------------------------------------
  
  ## Returns coordinates of the four tiles next to given tile, in the order
  #  top, right, down, left. Other code (AI) relies on this order.

  @staticmethod
  def get_neighbours_of(tile_coordinates):
    top = (tile_coordinates[0],tile_coordinates[1] - 1)
    right = (tile_coordinates[0] + 1,tile_coordinates[1])
    down = (tile_coordinates[0],tile_coordinates[1] + 1)
    left = (tile_coordinates[0] - 1,tile_coordinates[1])

    return (top,right,down,left)

  #----------------------------------------------------------------------------

  def get_neighbour_tile_coordinates(self):
    return Positionable.get_neighbours_of(self.get_tile_position())

  #----------------------------------------------------------------------------
  
  def get_tile_position(self):
    return Positionable.position_to_tile(self.position)

  #----------------------------------------------------------------------------
  
  ## Moves the object to center of tile (if not specified, objects current tile is used).
  
  def move_to_tile_center(self, tile_coordinates=None):
    if tile_coordinates != None:
      self.position = tile_coordinates
    
    self.position = (math.floor(self.position[0]) + 0.5,math.floor(self.position[1]) + 0.5)

  #----------------------------------------------------------------------------

  ## Converts float position to integer tile position.

  @staticmethod
  def position_to_tile(position):
    return (int(math.floor(position[0])),int(math.floor(position[1])))

  #----------------------------------------------------------------------------

  def is_near_tile_center(self):
    position_within_tile = (self.position[0] % 1, self.position[1] % 1)

    lower = Positionable.TILE_CENTER_TOLERANCE
    upper = 1.0 - lower

    return (lower < position_within_tile[0] < upper) and (lower < position_within_tile[1] < upper)
#==============================================================================

class Player(Positionable):
  # possible player states
  STATE_IDLE_UP = 0
  STATE_IDLE_RIGHT = 1
  STATE_IDLE_DOWN = 2
  STATE_IDLE_LEFT = 3
  STATE_WALKING_UP = 4
  STATE_WALKING_RIGHT = 5
  STATE_WALKING_DOWN = 6
  STATE_WALKING_LEFT = 7
  STATE_IN_AIR = 8
  STATE_TELEPORTING = 9
  STATE_DEAD = 10

  DISEASE_NONE = 0
  DISEASE_DIARRHEA = 1
  DISEASE_SLOW = 2
  DISEASE_REVERSE_CONTROLS = 3
  DISEASE_SHORT_FLAME = 4
  DISEASE_SWITCH_PLAYERS = 5
  DISEASE_FAST_BOMB = 6
  DISEASE_NO_BOMB = 7
  DISEASE_EARTHQUAKE = 8

  INITIAL_SPEED = 3
  SLOW_SPEED = 1.5
  MAX_SPEED = 10
  SPEEDUP_VALUE = 1
  DISEASE_TIME = 20000
  
  JUMP_DURATION = 2000
  TELEPORT_DURATION = 1500
  SWAP_EFFECT_DURATION = 4000
  EFFECT_HIGHLIGHT_DURATION = 3000

  ## Metadata for every temporary skull curse: (hud_name, overhead_tag, hud_desc, duration_label, detailed_desc).
  DISEASE_INFO = {
    DISEASE_DIARRHEA: (
      "Curse: Diarrhea",
      "DIARRHEA",
      "Drops bombs uncontrollably!",
      "20s (Contagious)",
      "Forces you to drop bombs automatically wherever you walk until the curse expires."
    ),
    DISEASE_SLOW: (
      "Curse: Slowness",
      "SLOW",
      "Movement speed halved!",
      "20s (Contagious)",
      "Overrides all Speed Ups and cuts your walking speed down to 1.5 tiles/s."
    ),
    DISEASE_REVERSE_CONTROLS: (
      "Curse: Reverse",
      "REVERSE",
      "Movement controls inverted!",
      "20s (Contagious)",
      "Inverts all directional controls (Up/Down and Left/Right are swapped)."
    ),
    DISEASE_SHORT_FLAME: (
      "Curse: Weak Flame",
      "WEAK FLAME",
      "Blast range reduced to 1 tile",
      "20s (Contagious)",
      "Temporarily shrinks your bomb explosion range to 1 tile regardless of Flame Ups."
    ),
    DISEASE_FAST_BOMB: (
      "Curse: Short Fuse",
      "SHORT FUSE",
      "Bombs detonate much faster!",
      "20s (Contagious)",
      "Bombs explode in 0.8s instead of 3.0s, leaving very little time to escape."
    ),
    DISEASE_NO_BOMB: (
      "Curse: No Bombs",
      "NO BOMBS",
      "Cannot place any bombs!",
      "20s (Contagious)",
      "Jams your bomb supply completely so you cannot lay new bombs."
    ),
    DISEASE_EARTHQUAKE: (
      "Curse: Earthquake",
      "EARTHQUAKE",
      "Violently shakes the arena!",
      "10s (Arena-wide)",
      "Triggers a 10-second tremor that shakes and tilts the entire arena view."
    ),
    DISEASE_SWITCH_PLAYERS: (
      "Curse: Position Swap",
      "SWAPPED!",
      "Swapped places with a player!",
      "Instant",
      "Instantly teleports and swaps your position with another living player."
    )
  }

  #----------------------------------------------------------------------------

  def __init__(self):
    super(Player,self).__init__()
    self.number = 0                       ##< player's number
    self.team_number = 0                  ##< team number, determines player's color
    self.controller_number = -1           ##< human controller slot (0..3), or -1 for AI
    self.state = Player.STATE_IDLE_DOWN
    self.state_time = 0                   ##< how much time (in ms) has been spent in current state
    self.speed = Player.INITIAL_SPEED     ##< speed in tiles per second
    self.bombs_left = 1                   ##< how many more bombs the player can put at the time
    self.flame_length = 1                 ##< how long the flame is in tiles
    self.items = {}                       ##< which items and how many the player has, format: [item code]: count
    self.has_spring = False               ##< whether player's bombs have springs
    self.has_shoe = False                 ##< whether player has a kicking shoe
    self.disease_time_left = 0
    self.disease = Player.DISEASE_NONE
    self.swap_effect_time_left = 0        ##< visual timer (in ms) after instant player swap curse
    self.effect_highlights = {}           ##< maps effect keys to remaining highlight time (in ms)
    self.had_active_detonator = False     ##< tracks detonator state changes for info board refresh
    self.has_multibomb = False
    self.has_boxing_glove = False
    self.has_throwing_glove = False
    self.boxing = False
    self.detonator_bombs_left = 0         ##< what number of following bombs will have detonators
    self.detonator_bombs = []             ##< references to bombs to be detonated
    self.wait_for_special_release = False ##< helper used to wait for special key release
    self.wait_for_bomb_release = False
    self.throwing_time_left = 0           ##< for how longer (in ms) the player will be in a state of throwing (only for visuals)
    self.state_backup = Player.STATE_IDLE_UP    ##< used to restore previous state, for example after jump
    self.jumping_to = (0,0)               ##< coordinates of a tile the player is jumping to
    self.teleporting_to = (0,0)
    self.wait_for_tile_transition = False ##< used to stop the destination teleport from teleporting the player back immediatelly
    self.invincible = False               ##< can be used to make the player immortal
    self.info_board_update_needed = True
    self.kills = 0
    self.wins = 0
  
    self.items[GameMap.ITEM_BOMB] = 1
    self.items[GameMap.ITEM_FLAME] = 1

  #----------------------------------------------------------------------------
    
  def get_kills(self):
    return self.kills

  #----------------------------------------------------------------------------
    
  def set_kills(self, kills):
    self.kills = kills
    self.info_board_update_needed = True

  #----------------------------------------------------------------------------
    
  def get_wins(self):
    return self.wins

  #----------------------------------------------------------------------------    

  def set_wins(self, wins):
    self.wins = wins
    self.info_board_update_needed = True

  #----------------------------------------------------------------------------
    
  def info_board_needs_update(self):
    if self.info_board_update_needed:
      self.info_board_update_needed = False
      return True
    
    return False

  #----------------------------------------------------------------------------
  
  ## Makes the player not react to bomb key immediatelly, but only after it
  #  has been released and pressed again.
  
  def wait_for_bomb_action_release(self):
    self.wait_for_bomb_release = True

  #----------------------------------------------------------------------------
    
  ## Makes the player not react to special key immediatelly, but only after it
  #  has been released and pressed again.
  
  def wait_for_special_action_release(self):
    self.wait_for_special_release = True

  #----------------------------------------------------------------------------
    
  def is_walking(self):
    return self.state in [Player.STATE_WALKING_UP,Player.STATE_WALKING_RIGHT,Player.STATE_WALKING_DOWN,Player.STATE_WALKING_LEFT]

  #----------------------------------------------------------------------------
    
  def is_boxing(self):
    return self.boxing

  ## Checks if there are any bombs waiting to be detonated with detonator by
  #  the player.

  #----------------------------------------------------------------------------

  def detonator_is_active(self):
    return len(self.detonator_bombs) > 0

  #----------------------------------------------------------------------------

  def kill(self, game_map):
    if self.invincible:
      return
    
    self.info_board_update_needed = True
    
    self.state = Player.STATE_DEAD
    game_map.add_sound_event(SoundPlayer.SOUND_EVENT_DEATH)
    
    random_animation = random.choice((
      Renderer.ANIMATION_EVENT_DIE,
      Renderer.ANIMATION_EVENT_EXPLOSION,
      Renderer.ANIMATION_EVENT_RIP,
      Renderer.ANIMATION_EVENT_SKELETION))
    
    game_map.add_animation_event(random_animation,Renderer.map_position_to_pixel_position(self.position,(0,-15)))
    game_map.give_away_items(self.get_items())

  #----------------------------------------------------------------------------

  def is_enemy(self, another_player):
    return self.team_number != another_player.get_team_number()

  #----------------------------------------------------------------------------

  ## Returns a number that says which way the player is facing (0 - up, 1 - right,
  #  2 - down, 3 - left).

  def get_direction_number(self):
    if self.state in [Player.STATE_IDLE_UP, Player.STATE_WALKING_UP]:
      return 0
    elif self.state in [Player.STATE_IDLE_RIGHT, Player.STATE_WALKING_RIGHT]:
      return 1
    elif self.state in [Player.STATE_IDLE_DOWN, Player.STATE_WALKING_DOWN]:
      return 2
    else:
      return 3

  #----------------------------------------------------------------------------
    
  def is_dead(self):
    return self.state == Player.STATE_DEAD

  #----------------------------------------------------------------------------

  ## Returns a number of bomb the player can currently lay with multibomb (if
  #   the player doesn't have multibomb, either 1 or 0 will be returned).

  def get_multibomb_count(self):
    if not self.has_multibomb:
      return 1 if self.bombs_left > 0 else 0
    
    return self.bombs_left

  #----------------------------------------------------------------------------

  ## Initialises the teleporting of the player with teleport they are standing on (if they're
  #   not standing on a teleport, nothing happens).

  def teleport(self, game_map):
    if self.wait_for_tile_transition:
      return
    
    current_tile = self.get_tile_position()
    destination_coordinates = game_map.get_tile_at(current_tile).destination_teleport
    
    if destination_coordinates == None:
      return
    
    game_map.add_sound_event(SoundPlayer.SOUND_EVENT_TELEPORT)
    
    self.move_to_tile_center()
    self.teleporting_to = destination_coordinates
    
    self.state_backup = self.state
    self.state = Player.STATE_TELEPORTING
    self.state_time = 0
    self.wait_for_tile_transition = True

  #----------------------------------------------------------------------------

  def get_items(self):
    result = []
    
    for item in self.items:
      result += [item for i in range(self.items[item])]
        
    return result

  #----------------------------------------------------------------------------

  def send_to_air(self, game_map):
    if self.state == Player.STATE_IN_AIR:
      return
    
    game_map.add_sound_event(SoundPlayer.SOUND_EVENT_TRAMPOLINE)
    
    self.state_backup = self.state
    self.state = Player.STATE_IN_AIR
    self.jumping_from = self.get_tile_position()
    
    landing_tiles = []             # potential tiles to land on
    
    # find a landing tile
    
    for y in range (self.jumping_from[1] - 3,self.jumping_from[1] + 4):
      for x in range (self.jumping_from[0] - 3,self.jumping_from[0] + 4):
        tile = game_map.get_tile_at((x,y))
        
        if tile != None and game_map.tile_is_walkable((x,y)) and tile.special_object == None:
          landing_tiles.append((x,y))
    
    if len(landing_tiles) == 0:    # this should practically not happen
      self.jumping_to = (self.jumping_from[0],self.jumping_from[1] + 1)
    else:
      self.jumping_to = random.choice(landing_tiles)
    
    self.state_time = 0

  #refactor 2: Removido get_state_time morto
  #----------------------------------------------------------------------------

  def get_teleport_destination(self):
    return self.teleporting_to

  #----------------------------------------------------------------------------

  def get_jump_destination(self):
    return self.jumping_to

  #----------------------------------------------------------------------------

  def is_teleporting(self):
    return self.state == Player.STATE_TELEPORTING

  #----------------------------------------------------------------------------

  def is_in_air(self):
    return self.state == Player.STATE_IN_AIR

  #----------------------------------------------------------------------------

  def is_throwing(self):
    return self.throwing_time_left > 0

  #----------------------------------------------------------------------------

  def can_box(self):
    return self.has_boxing_glove

  #----------------------------------------------------------------------------

  def can_throw(self):
    return self.has_throwing_glove

  #----------------------------------------------------------------------------

  def get_item_count(self, item):
    if not item in self.items:
      return 0
    
    return self.items[item]

  #----------------------------------------------------------------------------

  ## Gives player an item with given code (see GameMap class constants). game_map
  #  is needed so that sounds can be made on item pickup - if no map is provided,
  #  no sounds will be generated.

  def give_item(self, item, game_map=None):
    if item == GameMap.ITEM_RANDOM:
      item = random.choice((
        GameMap.ITEM_BOMB,
        GameMap.ITEM_FLAME,
        GameMap.ITEM_SUPERFLAME,
        GameMap.ITEM_MULTIBOMB,
        GameMap.ITEM_SPRING,
        GameMap.ITEM_SHOE,
        GameMap.ITEM_SPEEDUP,
        GameMap.ITEM_DISEASE,
        GameMap.ITEM_BOXING_GLOVE,
        GameMap.ITEM_DETONATOR,
        GameMap.ITEM_THROWING_GLOVE
        ))

    self.items[item] = 1 if not item in self.items else self.items[item] + 1
      
    self.info_board_update_needed = True
      
    sound_to_make = SoundPlayer.SOUND_EVENT_CLICK
    highlight_key = ("item",item)
      
    if item == GameMap.ITEM_BOMB:
      self.bombs_left += 1
    elif item == GameMap.ITEM_FLAME:
      self.flame_length += 1
      if self.get_item_count(GameMap.ITEM_SUPERFLAME) >= 1:
        highlight_key = ("item",GameMap.ITEM_SUPERFLAME)
    elif item == GameMap.ITEM_SUPERFLAME:
      self.flame_length = max(GameMap.MAP_WIDTH,GameMap.MAP_HEIGHT)
    elif item == GameMap.ITEM_MULTIBOMB:
      self.has_multibomb = True
    elif item == GameMap.ITEM_DETONATOR:
      self.detonator_bombs_left = 3
      self.had_active_detonator = True
    elif item == GameMap.ITEM_SPRING:
      self.has_spring = True
      sound_to_make = SoundPlayer.SOUND_EVENT_SPRING
    elif item == GameMap.ITEM_SPEEDUP:
      self.speed = min(self.speed + Player.SPEEDUP_VALUE,Player.MAX_SPEED)
    elif item == GameMap.ITEM_SHOE:
      self.has_shoe = True
    elif item == GameMap.ITEM_BOXING_GLOVE:
      self.has_boxing_glove = True
    elif item == GameMap.ITEM_THROWING_GLOVE:
      self.has_throwing_glove = True
    elif item == GameMap.ITEM_DISEASE:
      highlight_key = None
      sound_to_make = self.__apply_disease(game_map)

    if game_map != None and highlight_key != None:
      self.trigger_effect_highlight(highlight_key)
    
    if game_map != None and sound_to_make != None:
      game_map.add_sound_event(sound_to_make)

  #----------------------------------------------------------------------------

  ## Picks a random disease as a (disease, sound event) pair.

  def __pick_random_disease(self):
    return random.choice([
      (Player.DISEASE_SHORT_FLAME,SoundPlayer.SOUND_EVENT_DISEASE),
      (Player.DISEASE_SLOW,SoundPlayer.SOUND_EVENT_SLOW),
      (Player.DISEASE_DIARRHEA,SoundPlayer.SOUND_EVENT_DIARRHEA),
      (Player.DISEASE_FAST_BOMB,SoundPlayer.SOUND_EVENT_DISEASE),
      (Player.DISEASE_REVERSE_CONTROLS,SoundPlayer.SOUND_EVENT_DISEASE),
      (Player.DISEASE_SWITCH_PLAYERS,SoundPlayer.SOUND_EVENT_DISEASE),
      (Player.DISEASE_NO_BOMB,SoundPlayer.SOUND_EVENT_DISEASE),
      (Player.DISEASE_EARTHQUAKE,SoundPlayer.SOUND_EVENT_EARTHQUAKE)
      ])

  #----------------------------------------------------------------------------

  ## Swaps this player's position with that of another living player.

  def __swap_position_with_random_player(self, game_map):
    players = list(filter(lambda p: not p.is_dead(), game_map.get_players()))

    player_to_switch = self

    if len(players) > 1:     # should always be true
      while player_to_switch == self:
        player_to_switch = random.choice(players)

    my_position = self.get_position()
    self.set_position(player_to_switch.get_position())
    player_to_switch.set_position(my_position)

    if player_to_switch != self:
      player_to_switch.swap_effect_time_left = Player.SWAP_EFFECT_DURATION
      player_to_switch.trigger_effect_highlight(("swap",0))

  #----------------------------------------------------------------------------

  ## Applies a random disease to the player. Returns the sound event to play.

  def __apply_disease(self, game_map):
    disease, sound = self.__pick_random_disease()

    if disease == Player.DISEASE_SWITCH_PLAYERS:
      self.swap_effect_time_left = Player.SWAP_EFFECT_DURATION
      self.trigger_effect_highlight(("swap",0))
      if game_map != None:
        self.__swap_position_with_random_player(game_map)
    elif disease == Player.DISEASE_EARTHQUAKE:
      self.trigger_effect_highlight(("earthquake",0))
      if game_map != None:
        game_map.start_earthquake()
        for other_player in game_map.get_players():
          other_player.trigger_effect_highlight(("earthquake",0))
    else:
      self.disease = disease
      self.disease_time_left = Player.DISEASE_TIME
      if game_map != None:
        self.trigger_effect_highlight(("disease",self.disease))

    return sound

  #----------------------------------------------------------------------------
    
  def lay_bomb(self, game_map, tile_coordinates=None):  
    new_bomb = Bomb(self)
    
    if tile_coordinates != None:
      new_bomb.set_position(tile_coordinates)
      new_bomb.move_to_tile_center()
    
    game_map.add_bomb(new_bomb)
    game_map.add_sound_event(SoundPlayer.SOUND_EVENT_BOMB_PUT)
    self.bombs_left -= 1
      
    if self.disease == Player.DISEASE_SHORT_FLAME:
      new_bomb.flame_length = 1
    elif self.disease == Player.DISEASE_FAST_BOMB:
      new_bomb.explodes_in = Bomb.EXPLODES_IN_QUICK
      
    if self.detonator_bombs_left > 0:
      new_bomb.detonator_time = Bomb.DETONATOR_EXPIRATION_TIME
      self.detonator_bombs.append(new_bomb)
      self.detonator_bombs_left -= 1
      self.info_board_update_needed = True

  #----------------------------------------------------------------------------

  def set_controller_number(self, controller_number):
    self.controller_number = controller_number

  #----------------------------------------------------------------------------

  def get_controller_number(self):
    return self.controller_number

  #----------------------------------------------------------------------------

  def is_human_controlled(self):
    return self.controller_number >= 0

  #----------------------------------------------------------------------------

  def trigger_effect_highlight(self, effect_key):
    self.effect_highlights[effect_key] = Player.EFFECT_HIGHLIGHT_DURATION

  #----------------------------------------------------------------------------

  def get_effect_highlight_ratio(self, effect_key):
    if not (effect_key in self.effect_highlights):
      return 0.0
    return max(0.0,min(1.0,self.effect_highlights[effect_key] / float(Player.EFFECT_HIGHLIGHT_DURATION)))

  #----------------------------------------------------------------------------

  def get_active_detonator_bombs(self):
    self.detonator_bombs = [b for b in self.detonator_bombs if b.has_detonator() and not b.has_exploded]
    return self.detonator_bombs

  #----------------------------------------------------------------------------

  def has_active_detonator(self):
    return self.detonator_bombs_left > 0 or len(self.get_active_detonator_bombs()) > 0

  #----------------------------------------------------------------------------

  def update_effect_timers(self, dt):
    if self.swap_effect_time_left > 0:
      self.swap_effect_time_left = max(0,self.swap_effect_time_left - dt)

    expired_keys = []
    for key in self.effect_highlights:
      self.effect_highlights[key] = max(0,self.effect_highlights[key] - dt)
      if self.effect_highlights[key] <= 0:
        expired_keys.append(key)

    for key in expired_keys:
      del self.effect_highlights[key]

    currently_has_detonator = self.has_active_detonator()
    if self.had_active_detonator and not currently_has_detonator:
      self.had_active_detonator = False
      self.info_board_update_needed = True
    elif currently_has_detonator:
      self.had_active_detonator = True

  #----------------------------------------------------------------------------

  @staticmethod
  def format_action_key_label(key_maps, controller_number, action_code, fallback_label):
    if key_maps == None or controller_number < 0:
      return fallback_label

    mapping = key_maps.get_players_key_mapping(controller_number)
    if not (action_code in mapping) or mapping[action_code] == None:
      return fallback_label

    raw_label = PlayerKeyMaps.key_to_string(mapping[action_code]).upper()
    replacements = {
      "RETURN": "ENTER",
      "RSHIFT": "R-SHIFT",
      "LSHIFT": "L-SHIFT",
      "RCTRL": "R-CTRL",
      "LCTRL": "L-CTRL",
      "SPACE": "SPACE",
      "BACKSPACE": "BKSP"
    }
    return replacements.get(raw_label,raw_label)

  #----------------------------------------------------------------------------

  ## Returns short overhead status label (text, is_negative) for active temporary curses, or None.

  def get_overhead_status(self):
    if self.is_dead():
      return None

    if self.disease != Player.DISEASE_NONE and self.disease in Player.DISEASE_INFO:
      seconds_left = int(math.ceil(self.disease_time_left / 1000.0))
      return (Player.DISEASE_INFO[self.disease][1] + " " + str(seconds_left) + "s",True)

    if self.swap_effect_time_left > 0:
      return (Player.DISEASE_INFO[Player.DISEASE_SWITCH_PLAYERS][1],True)

    return None

  #----------------------------------------------------------------------------

  ## Returns ordered list of dicts describing all currently active temporary effects and power-ups.

  def get_active_effects(self, game_map=None, key_maps=None):
    effects = []

    bomb_key = Player.format_action_key_label(key_maps,self.controller_number,PlayerKeyMaps.ACTION_BOMB,"BOMB")
    special_key = Player.format_action_key_label(key_maps,self.controller_number,PlayerKeyMaps.ACTION_SPECIAL,"SPEC")

    # 1. Active timed curses / temporary negative effects
    if self.disease != Player.DISEASE_NONE and self.disease in Player.DISEASE_INFO:
      info = Player.DISEASE_INFO[self.disease]
      effect_key = ("disease",self.disease)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_DISEASE,
        "name": info[0],
        "badge": "%.1fs" % (self.disease_time_left / 1000.0),
        "description": info[2],
        "is_negative": True,
        "is_timed": True,
        "progress": max(0.0,min(1.0,self.disease_time_left / float(Player.DISEASE_TIME))),
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    if game_map != None and game_map.earthquake_is_active():
      eq_left = game_map.get_earthquake_time_left()
      effect_key = ("earthquake",0)
      info = Player.DISEASE_INFO[Player.DISEASE_EARTHQUAKE]
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_DISEASE,
        "name": info[0],
        "badge": "%.1fs" % (eq_left / 1000.0),
        "description": info[2],
        "is_negative": True,
        "is_timed": True,
        "progress": max(0.0,min(1.0,eq_left / float(GameMap.EARTHQUAKE_DURATION))),
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    if self.swap_effect_time_left > 0:
      effect_key = ("swap",0)
      info = Player.DISEASE_INFO[Player.DISEASE_SWITCH_PLAYERS]
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_DISEASE,
        "name": info[0],
        "badge": "%.1fs" % (self.swap_effect_time_left / 1000.0),
        "description": info[2],
        "is_negative": True,
        "is_timed": True,
        "progress": max(0.0,min(1.0,self.swap_effect_time_left / float(Player.SWAP_EFFECT_DURATION))),
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    # 2. Limited-use / timed equipment (Remote Detonator)
    if self.has_active_detonator():
      armed_bombs = self.get_active_detonator_bombs()
      effect_key = ("item",GameMap.ITEM_DETONATOR)
      if len(armed_bombs) > 0:
        min_rem_ms = min([max(0,Bomb.DETONATOR_EXPIRATION_TIME - b.time_of_existence) for b in armed_bombs])
        progress = max(0.0,min(1.0,min_rem_ms / float(Bomb.DETONATOR_EXPIRATION_TIME)))
        badge = "%d armed (%ds)" % (len(armed_bombs),int(math.ceil(min_rem_ms / 1000.0)))
        if self.detonator_bombs_left > 0:
          desc = "[%s] Detonate (%d charges left)" % (special_key,self.detonator_bombs_left)
        else:
          desc = "Press [%s] to detonate bombs" % special_key
      else:
        progress = max(0.0,min(1.0,self.detonator_bombs_left / 3.0))
        badge = "%d left" % self.detonator_bombs_left
        desc = "Next %d bombs use [%s] remote" % (self.detonator_bombs_left,special_key)

      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_DETONATOR,
        "name": "Detonator",
        "badge": badge,
        "description": desc,
        "is_negative": False,
        "is_timed": True,
        "progress": progress,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    # 3. Special ability power-ups
    if self.has_shoe:
      effect_key = ("item",GameMap.ITEM_SHOE)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_SHOE,
        "name": "Kicking Shoe",
        "badge": "ACTIVE",
        "description": "Walk into bombs to kick them",
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    if self.has_boxing_glove:
      effect_key = ("item",GameMap.ITEM_BOXING_GLOVE)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_BOXING_GLOVE,
        "name": "Boxing Glove",
        "badge": "[%s]" % special_key,
        "description": "Hold [%s] + walk to punch bombs" % special_key,
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    if self.has_throwing_glove:
      effect_key = ("item",GameMap.ITEM_THROWING_GLOVE)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_THROWING_GLOVE,
        "name": "Throwing Glove",
        "badge": "2x[%s]" % bomb_key,
        "description": "2x [%s] on a bomb to throw it" % bomb_key,
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    if self.has_multibomb:
      effect_key = ("item",GameMap.ITEM_MULTIBOMB)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_MULTIBOMB,
        "name": "Multibomb",
        "badge": "2x[%s]" % bomb_key,
        "description": "2x [%s] lays a line of bombs" % bomb_key,
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    if self.has_spring:
      effect_key = ("item",GameMap.ITEM_SPRING)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_SPRING,
        "name": "Bomb Spring",
        "badge": "ACTIVE",
        "description": "Kicked bombs bounce off walls",
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    # 4. Stat upgrade power-ups
    bomb_count = self.get_item_count(GameMap.ITEM_BOMB)
    if bomb_count > 1:
      effect_key = ("item",GameMap.ITEM_BOMB)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_BOMB,
        "name": "Extra Bomb",
        "badge": "x%d" % bomb_count,
        "description": "Place up to %d bombs at once" % bomb_count,
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    superflame_count = self.get_item_count(GameMap.ITEM_SUPERFLAME)
    flame_count = self.get_item_count(GameMap.ITEM_FLAME)
    if superflame_count >= 1:
      effect_key = ("item",GameMap.ITEM_SUPERFLAME)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_SUPERFLAME,
        "name": "Super Flame",
        "badge": "MAX",
        "description": "Full-map explosion blast range",
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })
    elif flame_count > 1:
      effect_key = ("item",GameMap.ITEM_FLAME)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_FLAME,
        "name": "Flame Up",
        "badge": "+%d" % (flame_count - 1),
        "description": "Blast radius: %d tiles" % self.flame_length,
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    speedup_count = self.get_item_count(GameMap.ITEM_SPEEDUP)
    if speedup_count >= 1:
      effect_key = ("item",GameMap.ITEM_SPEEDUP)
      effects.append({
        "key": effect_key,
        "icon_item": GameMap.ITEM_SPEEDUP,
        "name": "Speed Up",
        "badge": "MAX" if self.speed >= Player.MAX_SPEED else "+%d" % speedup_count,
        "description": "Increases movement speed",
        "is_negative": False,
        "is_timed": False,
        "progress": 1.0,
        "highlight": self.get_effect_highlight_ratio(effect_key)
      })

    return effects

  #----------------------------------------------------------------------------
    
  def get_bombs_left(self):
    return self.bombs_left

  #----------------------------------------------------------------------------
    
  def has_kicking_shoe(self):
    return self.has_shoe

  #----------------------------------------------------------------------------
      
  def get_disease(self):
    return self.disease

  #----------------------------------------------------------------------------
  
  def get_disease_time(self):
    return self.disease_time_left

  #----------------------------------------------------------------------------
  
  def set_disease(self, disease, time_left):
    self.disease = disease
    self.disease_time_left = time_left
    self.info_board_update_needed = True
    if disease != Player.DISEASE_NONE:
      self.trigger_effect_highlight(("disease",disease))

  #----------------------------------------------------------------------------
      
  def bombs_have_spring(self):
    return self.has_spring

  #----------------------------------------------------------------------------
      
  ## Says how many of a given item the player has.
      
  def how_many_items(self, item):
    if not item in self.items:
      return 0
    
    return self.items[item]

  #----------------------------------------------------------------------------
    
  def set_number(self, number):
    self.number = number

  #----------------------------------------------------------------------------
    
  def set_team_number(self, number):
    self.team_number = number

  #----------------------------------------------------------------------------

  ## Must be called when this player's bomb explodes so that their bomb limit is increased again.

  def bomb_exploded(self):
    self.bombs_left += 1

  #----------------------------------------------------------------------------

  def get_number(self):
    return self.number

  #----------------------------------------------------------------------------
  
  def get_team_number(self):
    return self.team_number

  #----------------------------------------------------------------------------
  
  def get_state(self):
    return self.state

  #----------------------------------------------------------------------------

  def get_state_time(self):
    return self.state_time

  #----------------------------------------------------------------------------

  def get_flame_length(self):
    return self.flame_length

  #----------------------------------------------------------------------------

  ## Gets a direction vector (x and y: 0, 1 or -1) depending on where the player is facing.

  def get_direction_vector(self):
    if self.state in [Player.STATE_WALKING_UP, Player.STATE_IDLE_UP]:
      return (0,-1)
    elif self.state in [Player.STATE_WALKING_RIGHT, Player.STATE_IDLE_RIGHT]:
      return (1,0)
    elif self.state in [Player.STATE_WALKING_DOWN, Player.STATE_IDLE_DOWN]:
      return (0,1)
    else:              # left
      return (-1,0)

  #----------------------------------------------------------------------------

  def get_forward_tile_position(self):
    direction_vector = self.get_direction_vector()
    position = self.get_tile_position()
    return (position[0] + direction_vector[0],position[1] + direction_vector[1])

  #----------------------------------------------------------------------------

  def __manage_input_actions(self, input_actions, game_map, distance_to_travel):
    moved = False         # to allow movement along only one axis at a time
    detonator_triggered = False
    special_was_pressed = False
    bomb_was_pressed = False

    for item in input_actions:
      if item[0] != self.number:
        continue                           # not an action for this player
      
      input_action = item[1]

      if self.disease == Player.DISEASE_REVERSE_CONTROLS:
        input_action = PlayerKeyMaps.get_opposite_action(input_action)
          
      if not moved:
        if input_action == PlayerKeyMaps.ACTION_UP:
          self.position[1] -= distance_to_travel
          self.state = Player.STATE_WALKING_UP
          moved = True
        elif input_action == PlayerKeyMaps.ACTION_DOWN:
          self.position[1] += distance_to_travel
          self.state = Player.STATE_WALKING_DOWN
          moved = True
        elif input_action == PlayerKeyMaps.ACTION_RIGHT:
          self.position[0] += distance_to_travel
          self.state = Player.STATE_WALKING_RIGHT
          moved = True
        elif input_action == PlayerKeyMaps.ACTION_LEFT:
          self.position[0] -= distance_to_travel
          self.state = Player.STATE_WALKING_LEFT
          moved = True
    
      if input_action == PlayerKeyMaps.ACTION_BOMB:
        bomb_was_pressed = True
        
        if not self.wait_for_bomb_release and self.bombs_left >= 1 and not game_map.tile_has_bomb(self.position) and not self.disease == Player.DISEASE_NO_BOMB:
          self.putting_bomb = True
    
      if input_action == PlayerKeyMaps.ACTION_BOMB_DOUBLE:  # check multibomb
        if self.has_throwing_glove:
          self.throwing = True
        elif self.has_multibomb: 
          self.putting_multibomb = True

      if input_action == PlayerKeyMaps.ACTION_SPECIAL:
        special_was_pressed = True
        
        if not self.wait_for_special_release:       
          while len(self.detonator_bombs) != 0:       # find a bomb to ddetonate (some may have exploded by themselves already)
            self.info_board_update_needed = True
            
            bomb_to_check = self.detonator_bombs.pop()
          
            if bomb_to_check.has_detonator() and not bomb_to_check.has_exploded and bomb_to_check.movement != Bomb.BOMB_FLYING:
              game_map.bomb_explodes(bomb_to_check)
              detonator_triggered = True
              self.wait_for_special_release = True    # to not detonate other bombs until the key is released and pressed again
              break
            
          if not detonator_triggered and self.has_boxing_glove:
            self.boxing = True
      
    if moved:
      game_map.add_sound_event(SoundPlayer.SOUND_EVENT_WALK)

    if not special_was_pressed:
      self.wait_for_special_release = False
      
    if not bomb_was_pressed:
      self.wait_for_bomb_release = False

  #----------------------------------------------------------------------------

  def __manage_kick_box(self, game_map, collision_happened):    
    if collision_happened: 
      bomb_movement = Bomb.BOMB_NO_MOVEMENT
    
      bomb_movement = {
        Player.STATE_WALKING_UP:    Bomb.BOMB_ROLLING_UP,
        Player.STATE_WALKING_RIGHT: Bomb.BOMB_ROLLING_RIGHT,
        Player.STATE_WALKING_DOWN:  Bomb.BOMB_ROLLING_DOWN,
        Player.STATE_WALKING_LEFT:  Bomb.BOMB_ROLLING_LEFT
        }[self.state]  

      direction_vector = self.get_direction_vector()
      forward_tile = self.get_forward_tile_position()

      if (self.has_shoe or self.has_boxing_glove) and game_map.tile_has_bomb(forward_tile):
          # kick or box happens
          bomb_hit = game_map.bomb_on_tile(forward_tile)
          
          if self.boxing:
            destination_tile = (forward_tile[0] + direction_vector[0] * 3,forward_tile[1] + direction_vector[1] * 3)           
            bomb_hit.send_flying(destination_tile)
            game_map.add_sound_event(SoundPlayer.SOUND_EVENT_KICK)
          elif self.has_shoe:
            # align the bomb in case of kicking an already moving bomb
            bomb_position = bomb_hit.get_position()
          
            if bomb_movement == Bomb.BOMB_ROLLING_LEFT or bomb_movement == Bomb.BOMB_ROLLING_RIGHT:
              bomb_hit.set_position((bomb_position[0],math.floor(bomb_position[1]) + 0.5))
            else:
              bomb_hit.set_position((math.floor(bomb_position[0]) + 0.5,bomb_position[1]))
             
            bomb_hit.movement = bomb_movement
            game_map.add_sound_event(SoundPlayer.SOUND_EVENT_KICK)
 
  #----------------------------------------------------------------------------

  def __resolve_collisions(self, game_map, distance_to_travel, previous_position):
    collision_type = game_map.get_position_collision_type(self.position)
    collision_happened = False

    if collision_type == GameMap.COLLISION_TOTAL:
      self.position = previous_position
      collision_happened = True
    else:
      helper_mapping = {
          GameMap.COLLISION_BORDER_UP:    (Player.STATE_WALKING_UP,    [Player.STATE_WALKING_LEFT, Player.STATE_WALKING_RIGHT], (0,distance_to_travel)),
          GameMap.COLLISION_BORDER_DOWN:  (Player.STATE_WALKING_DOWN,  [Player.STATE_WALKING_LEFT, Player.STATE_WALKING_RIGHT], (0,-1 * distance_to_travel)),
          GameMap.COLLISION_BORDER_RIGHT: (Player.STATE_WALKING_RIGHT, [Player.STATE_WALKING_UP, Player.STATE_WALKING_DOWN],    (- 1 * distance_to_travel,0)),
          GameMap.COLLISION_BORDER_LEFT:  (Player.STATE_WALKING_LEFT,  [Player.STATE_WALKING_UP, Player.STATE_WALKING_DOWN],    (distance_to_travel,0))
        }

      if collision_type in helper_mapping:
        helper_values = helper_mapping[collision_type]
        
        if self.state == helper_values[0]:           # walking against the border won't allow player to pass
          self.position = previous_position
          collision_happened = True
        elif self.state in helper_values[1]:         # walking along the border will shift the player sideways
          self.position[0] += helper_values[2][0]
          self.position[1] += helper_values[2][1]

    return collision_happened

  #----------------------------------------------------------------------------

  ## Advances a jump/teleport transition. Returns True if the player is still
  #  mid-transition and should not react to inputs this frame.

  def __update_transition_state(self, dt):
    if self.state not in (Player.STATE_IN_AIR, Player.STATE_TELEPORTING):
      return False

    self.state_time += dt
    duration = Player.JUMP_DURATION if self.state == Player.STATE_IN_AIR else Player.TELEPORT_DURATION

    if self.state_time < duration:
      return True

    self.state = self.state_backup
    self.state_time = 0
    self.jumping_to = None
    self.teleporting_to = None
    return False

  #----------------------------------------------------------------------------

  ## Sets the state and other attributes like position etc. of this player accoording to a list of input action (returned by PlayerKeyMaps.get_current_actions()).

  def react_to_inputs(self, input_actions, dt, game_map):
    if self.state == Player.STATE_DEAD or game_map.get_state() == GameMap.STATE_WAITING_TO_PLAY:
      return

    if self.__update_transition_state(dt):
      return

    current_speed = self.speed if self.disease != Player.DISEASE_SLOW else Player.SLOW_SPEED
    
    distance_to_travel = dt / 1000.0 * current_speed
    
    self.throwing_time_left = max(0,self.throwing_time_left - dt)

    self.position = list(self.position)    # in case position was tuple

    old_state = self.state
 
    if self.state in (Player.STATE_WALKING_UP,Player.STATE_IDLE_UP):
      self.state = Player.STATE_IDLE_UP
    elif self.state in (Player.STATE_WALKING_RIGHT,Player.STATE_IDLE_RIGHT):
      self.state = Player.STATE_IDLE_RIGHT
    elif self.state in (Player.STATE_WALKING_DOWN,Player.STATE_IDLE_DOWN):
      self.state = Player.STATE_IDLE_DOWN
    else:
      self.state = Player.STATE_IDLE_LEFT

    previous_position = copy.copy(self.position)    # in case of collision we save the previous position

    self.putting_bomb = False
    self.putting_multibomb = False
    self.throwing = False
    self.boxing = False
    
    if self.disease == Player.DISEASE_DIARRHEA:
      input_actions.append((self.number,PlayerKeyMaps.ACTION_BOMB))  # inject bomb put event

    self.__manage_input_actions(input_actions, game_map, distance_to_travel)
      
    # resolve collisions:
    check_collisions = True

    current_tile = self.get_tile_position()  
    previous_tile = Positionable.position_to_tile(previous_position)
    transitioning_tiles = current_tile != previous_tile
    
    if transitioning_tiles:
      self.wait_for_tile_transition = False
    
    if game_map.tile_has_bomb(current_tile):   # first check if the player is standing on a bomb
      if not transitioning_tiles:              
        check_collisions = False               # no transition between tiles -> let the player move

    collision_happened = False

    if check_collisions:
      collision_happened = self.__resolve_collisions(game_map, distance_to_travel, previous_position)
    
    if self.putting_bomb and not game_map.tile_has_bomb(self.get_tile_position()) and not game_map.tile_has_teleport(self.position):
      self.lay_bomb(game_map)
    
    # check if bomb kick or box happens
    self.__manage_kick_box(game_map, collision_happened)
    
    if self.throwing:
      bomb_thrown = game_map.bomb_on_tile(current_tile)
      game_map.add_sound_event(SoundPlayer.SOUND_EVENT_THROW)
    
      if bomb_thrown != None:
        forward_tile = self.get_forward_tile_position()
        direction_vector = self.get_direction_vector()
        destination_tile = (forward_tile[0] + direction_vector[0] * 3,forward_tile[1] + direction_vector[1] * 3)
        bomb_thrown.send_flying(destination_tile)
        self.wait_for_bomb_release = True
        self.throwing_time_left = 200
    
    elif self.putting_multibomb:                     # put multibomb
      current_tile = self.get_tile_position()
      
      if self.state in (Player.STATE_WALKING_UP,Player.STATE_IDLE_UP):
        tile_increment = (0,-1)
      elif self.state in (Player.STATE_WALKING_RIGHT,Player.STATE_IDLE_RIGHT):
        tile_increment = (1,0)
      elif self.state in (Player.STATE_WALKING_DOWN,Player.STATE_IDLE_DOWN):
        tile_increment = (0,1)
      else:     # left
        tile_increment = (-1,0)
  
      i = 1
  
      while self.bombs_left > 0:
        next_tile = (current_tile[0] + i * tile_increment[0],current_tile[1] + i * tile_increment[1])
        if not game_map.tile_is_walkable(next_tile) or game_map.tile_has_player(next_tile):
          break
        
        self.lay_bomb(game_map,next_tile)
        i += 1
  
    # check disease
    
    if self.disease != Player.DISEASE_NONE:
      self.disease_time_left = max(0,self.disease_time_left - dt)
      
      if self.disease_time_left == 0:
        self.disease = Player.DISEASE_NONE
        self.info_board_update_needed = True
    
    if old_state == self.state:
      self.state_time += dt
    else:
      self.state_time = 0                 # reset the state time

#==============================================================================

## Info about a bomb's flight (when boxed or thrown).

class BombFlightInfo(object):

  #----------------------------------------------------------------------------

  def __init__(self):
    self.total_distance_to_travel = 0     ##< in tiles
    self.distance_travelled = 0           ##< in tiles
    self.direction = (0,0)                ##< in which direction the bomb is flying, 0, 1 or -1

#==============================================================================

class Bomb(Positionable):
  ROLLING_SPEED = 4
  FLYING_SPEED = 5
  
  BOMB_ROLLING_UP = 0
  BOMB_ROLLING_RIGHT = 1
  BOMB_ROLLING_DOWN = 2
  BOMB_ROLLING_LEFT = 3
  BOMB_FLYING = 4
  BOMB_NO_MOVEMENT = 5
  
  DETONATOR_EXPIRATION_TIME = 20000

  BOMB_EXPLODES_IN = 3000
  EXPLODES_IN_QUICK = 800     ##< for when the player has quick explosion disease

  #----------------------------------------------------------------------------
  
  def __init__(self, player):
    super(Bomb,self).__init__()
    self.time_of_existence = 0                       ##< for how long (in ms) the bomb has existed
    self.flame_length = player.get_flame_length()    ##< how far the flame will go
    self.player = player                             ##< to which player the bomb belongs
    self.explodes_in = Bomb.BOMB_EXPLODES_IN         ##< time in ms in which the bomb explodes from the time it was created (detonator_time must expire before this starts counting down)
    self.detonator_time = 0                          ##< if > 0, the bomb has a detonator on it, after expiring it becomes a regular bomb
    self.set_position(player.get_position())
    self.move_to_tile_center()
    self.has_spring = player.bombs_have_spring()
    self.movement = Bomb.BOMB_NO_MOVEMENT
    self.has_exploded = False
    self.flight_info = BombFlightInfo()

  #----------------------------------------------------------------------------
      
  ## Sends the bomb flying from its currents position to given tile (can be outside the map boundaries, will fly over the border from the other side).
    
  def send_flying(self, destination_tile_coords):
    self.movement = Bomb.BOMB_FLYING

    current_tile = self.get_tile_position()
    self.flight_info.distance_travelled = 0

    axis = 1 if current_tile[0] == destination_tile_coords[0] else 0

    self.flight_info.total_distance_to_travel = abs(current_tile[axis] - destination_tile_coords[axis])
    self.flight_info.direction = [0,0]
    self.flight_info.direction[axis] = -1 if current_tile[axis] > destination_tile_coords[axis] else 1
    self.flight_info.direction = tuple(self.flight_info.direction)

    destination_tile_coords = (destination_tile_coords[0] % GameMap.MAP_WIDTH,destination_tile_coords[1] % GameMap.MAP_HEIGHT)
    self.move_to_tile_center(destination_tile_coords)

  #----------------------------------------------------------------------------

  def has_detonator(self):
    return self.detonator_time > 0 and self.time_of_existence < Bomb.DETONATOR_EXPIRATION_TIME

  #----------------------------------------------------------------------------

  ## Returns a time until the bomb explodes by itself.

  def time_until_explosion(self):
    return self.explodes_in + self.detonator_time - self.time_of_existence

  #----------------------------------------------------------------------------

  def explodes(self):
    if not self.has_exploded:
      self.player.bomb_exploded()
      self.has_exploded = True

#==============================================================================

## Represents a flame coming off of an exploding bomb.

class Flame(object):

  #----------------------------------------------------------------------------

  def __init__(self):
    self.player = None               ##< reference to player to which the exploding bomb belonged
    self.time_to_burnout = 1000      ##< time in ms till the flame disappears
    self.direction = "all"           ##< string representation of the flame direction

#==============================================================================

class MapTile(object):
  TILE_FLOOR = 0                     ##< walkable map tile
  TILE_BLOCK = 1                     ##< non-walkable but destroyable map tile
  TILE_WALL = 2                      ##< non-walkable and non-destroyable map tile
  
  SPECIAL_OBJECT_TRAMPOLINE = 0
  SPECIAL_OBJECT_TELEPORT_A = 1
  SPECIAL_OBJECT_TELEPORT_B = 2
  SPECIAL_OBJECT_ARROW_UP = 3
  SPECIAL_OBJECT_ARROW_RIGHT = 4
  SPECIAL_OBJECT_ARROW_DOWN = 5
  SPECIAL_OBJECT_ARROW_LEFT = 6
  SPECIAL_OBJECT_LAVA = 7

  #----------------------------------------------------------------------------

  def __init__(self, coordinates):
    self.kind = MapTile.TILE_FLOOR
    self.flames = []
    self.coordinates = coordinates
    self.to_be_destroyed = False     ##< Flag that marks the tile to be destroyed after the flames go out.
    self.item = None                 ##< Item that's present on the file
    self.special_object = None       ##< special object present on the tile, like trampoline or teleport
    self.destination_teleport = None ##< in case of special_object equal to SPECIAL_OBJECT_TELEPORT_A or SPECIAL_OBJECT_TELEPORT_B holds the destionation teleport tile coordinates

  def shouldnt_walk(self):
    return self.kind in [MapTile.TILE_WALL,MapTile.TILE_BLOCK] or len(self.flames) >= 1 or self.special_object == MapTile.SPECIAL_OBJECT_LAVA

#==============================================================================

class RoundInfo(object):
  """Which round of the match this map belongs to."""

  def __init__(self, game_number, max_games):
    self.game_number = game_number
    self.max_games = max_games

  def as_tuple(self):
    return (self.game_number, self.max_games)

  def is_last_round(self):
    return self.game_number >= self.max_games

class EventQueue(object):
  """Collects sound and animation events produced during a frame."""

  def __init__(self):
    self.sound_events = []
    self.animation_events = []

  def add_sound(self, sound_event):
    self.sound_events.append(sound_event)

  def add_animation(self, animation_event, coordinates):
    self.animation_events.append((animation_event, coordinates))

  def pop_sounds(self):
    result = self.sound_events[:]
    self.sound_events = []
    return result

  def pop_animations(self):
    result = self.animation_events[:]
    self.animation_events = []
    return result

## Holds and manipulates the map data including the players, bombs etc.

class GameMap(object):
  MAP_WIDTH = 15
  MAP_HEIGHT = 11
  WALL_MARGIN_HORIZONTAL = 0.2
  WALL_MARGIN_VERTICAL = 0.4
  
  COLLISION_BORDER_UP = 0       ##< position is inside upper border with non-walkable tile
  COLLISION_BORDER_RIGHT = 1    ##< position is inside right border with non-walkable tile
  COLLISION_BORDER_DOWN = 2     ##< position is inside bottom border with non-walkable tile
  COLLISION_BORDER_LEFT = 3     ##< position is inside left border with non-walkable tile
  COLLISION_TOTAL = 4           ##< position is inside non-walkable tile
  COLLISION_NONE = 5            ##< no collision

  ITEM_BOMB = 0
  ITEM_FLAME = 1
  ITEM_SUPERFLAME = 2
  ITEM_SPEEDUP = 3
  ITEM_DISEASE = 4
  ITEM_RANDOM = 5
  ITEM_SPRING = 6
  ITEM_SHOE = 7
  ITEM_MULTIBOMB = 8
  ITEM_BOXING_GLOVE = 9
  ITEM_DETONATOR = 10
  ITEM_THROWING_GLOVE = 11
  
  SAFE_DANGER_VALUE = 5000     ##< time in ms, used in danger map to indicate safe tile
  
  GIVE_AWAY_DELAY = 3000       ##< after how many ms the items of dead players will be given away
  
  START_GAME_AFTER = 2500      ##< delay in ms before the game begins
  
  STATE_WAITING_TO_PLAY = 0    ##< players can't do anything yet
  STATE_PLAYING = 1            ##< game is being played
  STATE_FINISHING = 2          ##< game is over but the map is still being updated for a while after
  STATE_GAME_OVER = 3          ##< the game is definitely over and should no longer be updated
  
  EARTHQUAKE_DURATION = 10000

  #----------------------------------------------------------------------------
  
  ## Initialises a new map from map_data (string) and a PlaySetup object.

  def __init__(self, map_data, play_setup, round_info, max_games_or_cheat=False, all_items_cheat=False):
    if isinstance(round_info,RoundInfo):
      all_items_cheat = bool(max_games_or_cheat)
    else:
      all_items_cheat = bool(all_items_cheat)
      round_info = RoundInfo(round_info,int(max_games_or_cheat))

    # make the tiles array:
    self.danger_map_is_up_to_date = False                    # to regenerate danger map only when needed
    self.tiles = []
    self.starting_positions = [(0.0,0.0) for i in range(10)] # starting position for each player

    map_data = map_data.replace(" ","").replace("\n","")     # get rid of white characters

    string_split = map_data.split(";")

    self.environment_name = string_split[0]

    self.end_game_at = -1                          ##< time at which the map should go to STATE_GAME_OVER state
    self.start_game_at = GameMap.START_GAME_AFTER
    self.win_announced = False
    self.announce_win_at = -1
    self.state = GameMap.STATE_WAITING_TO_PLAY
    self.winner_team = -1                          ##< if map state is GameMap.STATE_GAME_OVER, this holds the winning team (-1 = draw)

    self.round_info = round_info

    self.time_limit = play_setup.get_time_limit() * 1000   ##< time limit of the game in ms (0 = no limit), counted from the start of play

    self.earthquake_time_left = 0

    self.time_from_start = 0                       ##< time in ms from the start of the map, the time increases with each update (so time spent in game menu is excluded)

    block_tiles = []

    line = -1
    column = 0
    
    teleport_a_tile = None       # helper variables used to pair teleports
    teleport_b_tile = None
    self.number_of_blocks = 0    ##< says how many block tiles there are currently on the map

    for i in range(len(string_split[3])):
      tile_character = string_split[3][i]

      if i % GameMap.MAP_WIDTH == 0: # add new row
        line += 1
        column = 0
        self.tiles.append([])

      tile = MapTile((column,line))

      if tile_character == "x":
        tile.kind = MapTile.TILE_BLOCK
        block_tiles.append(tile)
      elif tile_character == "#":
        tile.kind = MapTile.TILE_WALL
      elif tile_character in ("u","r","d","l","U","R","D","L"):
        if tile_character.islower():
          tile.kind = MapTile.TILE_FLOOR
        else:
          tile.kind = MapTile.TILE_BLOCK
        
        tile_character = tile_character.lower()
        
        if tile_character == "u":
          tile.special_object = MapTile.SPECIAL_OBJECT_ARROW_UP
        elif tile_character == "r":
          tile.special_object = MapTile.SPECIAL_OBJECT_ARROW_RIGHT
        elif tile_character == "d":
          tile.special_object = MapTile.SPECIAL_OBJECT_ARROW_DOWN
        else:
          tile.special_object = MapTile.SPECIAL_OBJECT_ARROW_LEFT
      else:
        tile.kind = MapTile.TILE_FLOOR
        
        if tile_character == "A":
          tile.special_object = MapTile.SPECIAL_OBJECT_TELEPORT_A
          
          if teleport_a_tile == None:
            teleport_a_tile = tile
          else:
            tile.destination_teleport = teleport_a_tile.coordinates
            teleport_a_tile.destination_teleport = tile.coordinates
        elif tile_character == "B":
          tile.special_object = MapTile.SPECIAL_OBJECT_TELEPORT_A
          
          if teleport_b_tile == None:
            teleport_b_tile = tile
          else:
            tile.destination_teleport = teleport_b_tile.coordinates
            teleport_b_tile.destination_teleport = tile.coordinates
        elif tile_character == "T":
          tile.special_object = MapTile.SPECIAL_OBJECT_TRAMPOLINE
        elif tile_character == "V":
          tile.special_object = MapTile.SPECIAL_OBJECT_LAVA
        
      if tile.kind == MapTile.TILE_BLOCK:
        self.number_of_blocks += 1
        
      self.tiles[-1].append(tile)

      if tile_character.isdigit():
        self.starting_positions[int(tile_character)] = (float(column),float(line))

      column += 1

    # place items under the block tiles:
    
    for i in range(len(string_split[2])):
      random_tile = random.choice(block_tiles)
      random_tile.item = self.letter_to_item(string_split[2][i])
      block_tiles.remove(random_tile)

    # init danger map:
    
    self.danger_map = [[GameMap.SAFE_DANGER_VALUE for i in range(GameMap.MAP_WIDTH)] for j in range(GameMap.MAP_HEIGHT)]  ##< 2D array of times in ms for each square that
       
    # initialise players:

    self.players = []                      ##< list of players in the game
    self.players_by_numbers = {}           ##< mapping of numbers to players
    self.players_by_numbers[-1] = None

    player_slots = play_setup.get_slots()

    for i in range(len(player_slots)):
      if player_slots[i] != None:
        new_player = Player()
        new_player.set_number(i)
        new_player.set_team_number(player_slots[i][1])
        new_player.set_controller_number(player_slots[i][0])
        new_player.move_to_tile_center(self.starting_positions[i])
        self.players.append(new_player)
        self.players_by_numbers[i] = new_player
      else:
        self.players_by_numbers[i] = None
        
    # give players starting items:
    
    start_items_string = string_split[1] if not all_items_cheat else "bbbbbFkxtsssssmp"
    
    self.player_starting_items = []

    for i in range(len(start_items_string)):
      for player in self.players:
        item_to_give = self.letter_to_item(start_items_string[i])
        player.give_item(item_to_give)

      self.player_starting_items.append(item_to_give)

    self.bombs = []
    self.events = EventQueue()
    self.items_to_give_away = []

    self.create_disease_cloud_at = 0

  #----------------------------------------------------------------------------

  def get_starting_items(self):
    return self.player_starting_items

  #----------------------------------------------------------------------------

  def get_starting_positions(self):
    return self.starting_positions

  #----------------------------------------------------------------------------

  ## Returns a tuple (game number, max games).

  def get_game_number_info(self):
    return self.round_info.as_tuple()

  #----------------------------------------------------------------------------
  def start_earthquake(self):
    self.earthquake_time_left = GameMap.EARTHQUAKE_DURATION

  #----------------------------------------------------------------------------

  def earthquake_is_active(self):
    return self.earthquake_time_left > 0

  #----------------------------------------------------------------------------

  def get_earthquake_time_left(self):
    return self.earthquake_time_left

  #----------------------------------------------------------------------------

  def get_human_players(self):
    return [p for p in self.players if p.is_human_controlled()]

  #----------------------------------------------------------------------------

  def get_number_of_block_tiles(self):
    return self.number_of_blocks

  #----------------------------------------------------------------------------

  ## Efficiently (lazily) gets a danger value of given tile. Danger value says
  #  how much time in ms has will pass until there will be a fire at the tile.

  def get_danger_value(self, tile_coordinates):
    if not self.danger_map_is_up_to_date:
      self.update_danger_map()
      self.danger_map_is_up_to_date = True
    
    if not self.tile_is_withing_map(tile_coordinates):
      return 0       # never walk outside map
    
    return self.danger_map[tile_coordinates[1]][tile_coordinates[0]]

  #----------------------------------------------------------------------------
  
  def tile_has_lava(self, tile_coordinates):
    if not self.tile_is_withing_map(tile_coordinates):
      return False
    
    return self.tiles[tile_coordinates[1]][tile_coordinates[0]].special_object == MapTile.SPECIAL_OBJECT_LAVA

  #----------------------------------------------------------------------------
  
  ## Gives away a set of given items (typically after a player dies). The items
  #  are spread randomly on the map floor tiles after a while.
  
  def give_away_items(self, items):
    self.items_to_give_away.append((pygame.time.get_ticks() + GameMap.GIVE_AWAY_DELAY,items))

  #----------------------------------------------------------------------------
  
  def update_danger_map(self):
    # reset the map:
    self.danger_map = [list(map(lambda tile: 0 if tile.shouldnt_walk() else GameMap.SAFE_DANGER_VALUE, tile_row)) for tile_row in self.tiles]

    for bomb in self.bombs:
      bomb_tile = bomb.get_tile_position()
      
      time_until_explosion = bomb.time_until_explosion()
      
      if bomb.has_detonator():           # detonator = bad
        time_until_explosion = 100
      
      self.danger_map[bomb_tile[1]][bomb_tile[0]] = min(self.danger_map[bomb_tile[1]][bomb_tile[0]],time_until_explosion)

                         # up                              right                            down                             left
      position         = [[bomb_tile[0],bomb_tile[1] - 1], [bomb_tile[0] + 1,bomb_tile[1]], [bomb_tile[0],bomb_tile[1] + 1], [bomb_tile[0] - 1,bomb_tile[1]]]
      flame_stop       = [False,                           False,                           False,                           False]
      tile_increment   = [(0,-1),                          (1,0),                           (0,1),                           (-1,0)]
    
      for i in range(bomb.flame_length):
        for direction in (0,1,2,3):
          if flame_stop[direction]:
            continue
        
          if not self.tile_is_walkable(position[direction]) or not self.tile_is_withing_map(position[direction]):
            flame_stop[direction] = True
            continue
          
          current_tile = position[direction]
          
          self.danger_map[current_tile[1]][current_tile[0]] = min(self.danger_map[current_tile[1]][current_tile[0]],time_until_explosion)
          position[direction][0] += tile_increment[direction][0] 
          position[direction][1] += tile_increment[direction][1]

  #----------------------------------------------------------------------------
          
  def add_sound_event(self, sound_event):
    self.events.add_sound(sound_event)

  #----------------------------------------------------------------------------

  def add_animation_event(self, animation_event, coordinates):
    self.events.add_animation(animation_event, coordinates)

  #----------------------------------------------------------------------------

  def get_tile_at(self, tile_coordinates):
    if self.tile_is_withing_map(tile_coordinates):
      return self.tiles[tile_coordinates[1]][tile_coordinates[0]]

    return None

  #----------------------------------------------------------------------------

  def get_and_clear_sound_events(self):
    return self.events.pop_sounds()

  #----------------------------------------------------------------------------

  def get_and_clear_animation_events(self):
    return self.events.pop_animations()

  #----------------------------------------------------------------------------

  ## Converts given letter (as in map encoding string) to item code (see class constants).
  
  def letter_to_item(self, letter):
    mapping = {
      "f": GameMap.ITEM_FLAME,
      "F": GameMap.ITEM_SUPERFLAME,
      "b": GameMap.ITEM_BOMB,
      "k": GameMap.ITEM_SHOE,
      "s": GameMap.ITEM_SPEEDUP,
      "p": GameMap.ITEM_SPRING,
      "m": GameMap.ITEM_MULTIBOMB,
      "d": GameMap.ITEM_DISEASE,
      "r": GameMap.ITEM_RANDOM,
      "x": GameMap.ITEM_BOXING_GLOVE,
      "e": GameMap.ITEM_DETONATOR,
      "t": GameMap.ITEM_THROWING_GLOVE
      }

    return mapping[letter] if letter in mapping else -1

  #----------------------------------------------------------------------------

  def tile_has_flame(self, tile_coordinates):
    if not self.tile_is_withing_map(tile_coordinates):
      return False     # coordinates outside the map
    
    return len(self.tiles[tile_coordinates[1]][tile_coordinates[0]].flames) >= 1

  #----------------------------------------------------------------------------

  def tile_has_teleport(self, tile_coordinates):
    tile_coordinates = Positionable.position_to_tile(tile_coordinates)
    
    if not self.tile_is_withing_map(tile_coordinates):
      return False     # coordinates outside the map
    
    return self.tiles[tile_coordinates[1]][tile_coordinates[0]].special_object in (MapTile.SPECIAL_OBJECT_TELEPORT_A,MapTile.SPECIAL_OBJECT_TELEPORT_B)

  #----------------------------------------------------------------------------

  def bomb_on_tile(self, tile_coordinates):
    bombs = self.bombs_on_tile(tile_coordinates)
    
    if len(bombs) > 0:
      return bombs[0]
    
    return None

  #----------------------------------------------------------------------------

  ## Checks if there is a bomb at given tile (coordinates may be float or int).

  def tile_has_bomb(self, tile_coordinates):
    return self.bomb_on_tile(tile_coordinates) != None

  #----------------------------------------------------------------------------

  def get_players_at_tile(self, tile_coordinates):
    result = []
    
    for player in self.players:
      player_tile_position = player.get_tile_position()

      if not player.is_dead() and not player.is_in_air() and player_tile_position[0] == tile_coordinates[0] and player_tile_position[1] == tile_coordinates[1]:
        result.append(player)
    
    return result

  #----------------------------------------------------------------------------

  def tile_has_player(self, tile_coordinates):
    return len(self.get_players_at_tile(tile_coordinates))

  #----------------------------------------------------------------------------

  ## Checks if given tile coordinates are within the map boundaries.

  def tile_is_withing_map(self, tile_coordinates):
    return tile_coordinates[0] >= 0 and tile_coordinates[1] >= 0 and tile_coordinates[0] <= GameMap.MAP_WIDTH - 1 and tile_coordinates[1] <= GameMap.MAP_HEIGHT - 1

  #----------------------------------------------------------------------------

  def tile_is_walkable(self, tile_coordinates):
    if not self.tile_is_withing_map(tile_coordinates):
      return False
    
    tile = self.tiles[tile_coordinates[1]][tile_coordinates[0]]
    return self.tile_is_withing_map(tile_coordinates) and (self.tiles[tile_coordinates[1]][tile_coordinates[0]].kind == MapTile.TILE_FLOOR or tile.to_be_destroyed) and not self.tile_has_bomb(tile_coordinates)

  #----------------------------------------------------------------------------

  ## Gets a collision type (see class constants) for given float position.

  def get_position_collision_type(self, position):
    tile_coordinates = Positionable.position_to_tile(position)
    
    if not self.tile_is_walkable(tile_coordinates):
      return GameMap.COLLISION_TOTAL
    
    position_within_tile = (position[0] % 1,position[1] % 1)
    
    if position_within_tile[1] < GameMap.WALL_MARGIN_HORIZONTAL:
      if not self.tile_is_walkable((tile_coordinates[0],tile_coordinates[1] - 1)):
        return GameMap.COLLISION_BORDER_UP
    elif position_within_tile[1] > 1.0 - GameMap.WALL_MARGIN_HORIZONTAL:
      if not self.tile_is_walkable((tile_coordinates[0],tile_coordinates[1] + 1)):
        return GameMap.COLLISION_BORDER_DOWN
      
    if position_within_tile[0] < GameMap.WALL_MARGIN_VERTICAL:
      if not self.tile_is_walkable((tile_coordinates[0] - 1,tile_coordinates[1])):
        return GameMap.COLLISION_BORDER_LEFT
    elif position_within_tile[0] > 1.0 - GameMap.WALL_MARGIN_VERTICAL:
      if not self.tile_is_walkable((tile_coordinates[0] + 1,tile_coordinates[1])):
        return GameMap.COLLISION_BORDER_RIGHT
    
    return GameMap.COLLISION_NONE

  #----------------------------------------------------------------------------

  def bombs_on_tile(self, tile_coordinates):
    tile_coordinates = Positionable.position_to_tile(tile_coordinates)

    return [bomb for bomb in self.bombs
            if bomb.movement != Bomb.BOMB_FLYING
            and bomb.get_tile_position() == tile_coordinates]

  #----------------------------------------------------------------------------

  ## Gets time in ms spent in actual game from the start of the map.

  def get_map_time(self):
    return self.time_from_start

  #----------------------------------------------------------------------------

  ## Gets the time in ms left until the time limit runs out, or None if the
  #  game has no time limit.

  def get_time_left(self):
    if self.time_limit <= 0:
      return None

    return max(0,self.start_game_at + self.time_limit - self.time_from_start)

  #----------------------------------------------------------------------------

  def time_is_up(self):
    return self.get_time_left() == 0

  #----------------------------------------------------------------------------

  ## Tells the map that given bomb is exploding, the map then creates
  #  flames from the bomb, the bomb is destroyed and players are informed.

  def bomb_explodes(self, bomb):
    self.add_sound_event(SoundPlayer.SOUND_EVENT_EXPLOSION)
    
    bomb_position = bomb.get_tile_position()
    
    new_flame = Flame()
    new_flame.player = bomb.player
    new_flame.direction = "all"
    
    self.tiles[bomb_position[1]][bomb_position[0]].flames.append(new_flame)
    
    # information relevant to flame spreading in each direction:
    
                     # up                    right                down                 left
    axis_position    = [bomb_position[1] - 1,bomb_position[0] + 1,bomb_position[1] + 1,bomb_position[0] - 1]
    flame_stop       = [False,               False,               False,               False]
    map_limit        = [0,                   GameMap.MAP_WIDTH - 1,   GameMap.MAP_HEIGHT - 1,  0]
    increment        = [-1,                  1,                   1,                   -1]
    goes_horizontaly = [False,               True,                False,               True]
    previous_flame   = [None,                None,                None,                None]
    
    # spread the flame in all 4 directions:

    for i in range(bomb.flame_length + 1):
      if i >= bomb.flame_length:
        flame_stop = [True, True, True, True]

      for direction in (0,1,2,3): # for each direction
        if flame_stop[direction]:  
          if previous_flame[direction] != None:   # flame stopped in previous iteration
            previous_flame[direction].direction = {0: "up", 1: "right", 2: "down", 3: "left"}[direction]
            previous_flame[direction] = None
        else:
          if ((increment[direction] == -1 and axis_position[direction] >= map_limit[direction]) or
            (increment[direction] == 1 and axis_position[direction] <= map_limit[direction])):
            # flame is inside the map here          
        
            if goes_horizontaly[direction]:
              tile_for_flame = self.tiles[bomb_position[1]][axis_position[direction]]
            else:
              tile_for_flame = self.tiles[axis_position[direction]][bomb_position[0]]
        
            if tile_for_flame.kind == MapTile.TILE_WALL:
              flame_stop[direction] = True
            else:
              new_flame2 = copy.copy(new_flame)
              new_flame2.direction = "horizontal" if goes_horizontaly[direction] else "vertical"
              tile_for_flame.flames.append(new_flame2)
            
              previous_flame[direction] = new_flame2
            
              if tile_for_flame.kind == MapTile.TILE_BLOCK:
                flame_stop[direction] = True
          else:
            flame_stop[direction] = True
          
        axis_position[direction] += increment[direction]
    
    bomb.explodes()
   
    if bomb in self.bombs:
      self.bombs.remove(bomb)

  #----------------------------------------------------------------------------

  def spread_items(self, items):
    possible_tiles = []
    
    for y in range(GameMap.MAP_HEIGHT):
      for x in range(GameMap.MAP_WIDTH):
        tile = self.tiles[y][x]
        
        if tile.kind == MapTile.TILE_FLOOR and tile.special_object == None and tile.item == None and not self.tile_has_player((x,y)):
          possible_tiles.append(tile)
          
    for item in items:
      if len(possible_tiles) == 0:
        break                              # no more tiles to place items on => end
      
      tile = random.choice(possible_tiles)
      tile.item = item
      
      possible_tiles.remove(tile)

  #----------------------------------------------------------------------------

  def __update_bombs(self, dt):
    i = 0

    while i < len(self.bombs):    # update all bombs
      bomb = self.bombs[i]
      
      if bomb.has_exploded:       # just in case
        self.bombs.remove(bomb)
        continue
      
      bomb.time_of_existence += dt
            
      bomb_position = bomb.get_position()
      bomb_tile = bomb.get_tile_position()

      if bomb.movement != Bomb.BOMB_FLYING and bomb.time_of_existence > bomb.explodes_in + bomb.detonator_time: # bomb explodes
        self.bomb_explodes(bomb)
        continue
      elif bomb.movement != Bomb.BOMB_FLYING and self.tiles[bomb_tile[1]][bomb_tile[0]].special_object == MapTile.SPECIAL_OBJECT_LAVA and bomb.is_near_tile_center():
        self.bomb_explodes(bomb)
        continue
      else:
        i += 1
      
      if bomb.movement != Bomb.BOMB_NO_MOVEMENT:
        if bomb.movement == Bomb.BOMB_FLYING:
          distance_to_travel = dt / 1000.0 * Bomb.FLYING_SPEED
          bomb.flight_info.distance_travelled += distance_to_travel
          
          if bomb.flight_info.distance_travelled >= bomb.flight_info.total_distance_to_travel:
            bomb_tile = bomb.get_tile_position()
            self.add_sound_event(SoundPlayer.SOUND_EVENT_BOMB_PUT)

            if not self.tile_is_walkable(bomb_tile) or self.tile_has_player(bomb_tile) or self.tile_has_teleport(bomb_tile):
              destination_tile = (bomb_tile[0] + bomb.flight_info.direction[0],bomb_tile[1] + bomb.flight_info.direction[1])
              bomb.send_flying(destination_tile)
            else:        # bomb lands
              bomb.movement = Bomb.BOMB_NO_MOVEMENT
              self.get_tile_at(bomb_tile).item = None        
        else:            # bomb rolling          
          if bomb.is_near_tile_center():
            object_at_tile = self.tiles[bomb_tile[1]][bomb_tile[0]].special_object
          
            redirected = False
          
            if object_at_tile == MapTile.SPECIAL_OBJECT_ARROW_UP and bomb.movement != Bomb.BOMB_ROLLING_UP:
              bomb.movement = Bomb.BOMB_ROLLING_UP
              bomb.set_position((bomb_tile[0] + 0.5,bomb_tile[1]))  # aline with x axis
              redirected = True
            elif object_at_tile == MapTile.SPECIAL_OBJECT_ARROW_RIGHT and bomb.movement != Bomb.BOMB_ROLLING_RIGHT:
              bomb.movement = Bomb.BOMB_ROLLING_RIGHT
              bomb.set_position((bomb_position[0],bomb_tile[1] + 0.5))
              redirected = True
            elif object_at_tile == MapTile.SPECIAL_OBJECT_ARROW_DOWN and bomb.movement != Bomb.BOMB_ROLLING_DOWN:
              bomb.movement = Bomb.BOMB_ROLLING_DOWN
              bomb.set_position((bomb_tile[0] + 0.5,bomb_position[1]))
              redirected = True
            elif object_at_tile == MapTile.SPECIAL_OBJECT_ARROW_LEFT and bomb.movement != Bomb.BOMB_ROLLING_LEFT:
              bomb.movement = Bomb.BOMB_ROLLING_LEFT
              bomb.set_position((bomb_position[0],bomb_tile[1] + 0.5))
              redirected = True
        
            if redirected:
              bomb_position = bomb.get_position()
              
          if self.tiles[bomb_tile[1]][bomb_tile[0]].item != None:   # rolling bomb destroys items
            self.tiles[bomb_tile[1]][bomb_tile[0]].item = None
        
          bomb_position_within_tile = (bomb_position[0] % 1,bomb_position[1] % 1) 
          check_collision = False
          forward_tile = None
          distance_to_travel = dt / 1000.0 * Bomb.ROLLING_SPEED
          
          helper_boundaries = (0.5,0.9)
          helper_boundaries2 = (1 - helper_boundaries[1],1 - helper_boundaries[0])
        
          opposite_direction = Bomb.BOMB_NO_MOVEMENT
          
          if bomb.movement == Bomb.BOMB_ROLLING_UP:
            bomb.set_position((bomb_position[0],bomb_position[1] - distance_to_travel))
            opposite_direction = Bomb.BOMB_ROLLING_DOWN
        
            if helper_boundaries2[0] < bomb_position_within_tile[1] < helper_boundaries2[1]:
              check_collision = True
              forward_tile = (bomb_tile[0],bomb_tile[1] - 1)
        
          elif bomb.movement == Bomb.BOMB_ROLLING_RIGHT:
            bomb.set_position((bomb_position[0] + distance_to_travel,bomb_position[1]))
            opposite_direction = Bomb.BOMB_ROLLING_LEFT
          
            if helper_boundaries[0] < bomb_position_within_tile[0] < helper_boundaries[1]:
              check_collision = True
              forward_tile = (bomb_tile[0] + 1,bomb_tile[1])
          
          elif bomb.movement == Bomb.BOMB_ROLLING_DOWN:
            bomb.set_position((bomb_position[0],bomb_position[1] + distance_to_travel))
            opposite_direction = Bomb.BOMB_ROLLING_UP
          
            if helper_boundaries[0] < bomb_position_within_tile[1] < helper_boundaries[1]:
              check_collision = True
              forward_tile = (bomb_tile[0],bomb_tile[1] + 1)
          
          elif bomb.movement == Bomb.BOMB_ROLLING_LEFT:
            bomb.set_position((bomb_position[0] - distance_to_travel,bomb_position[1]))        
            opposite_direction = Bomb.BOMB_ROLLING_RIGHT

            if helper_boundaries2[0] < bomb_position_within_tile[0] < helper_boundaries2[1]:
              check_collision = True
              forward_tile = (bomb_tile[0] - 1,bomb_tile[1])

          if check_collision and (not self.tile_is_walkable(forward_tile) or self.tile_has_player(forward_tile) or self.tile_has_teleport(forward_tile)):
            bomb.move_to_tile_center()          
          
            if bomb.has_spring:
              bomb.movement = opposite_direction
              self.add_sound_event(SoundPlayer.SOUND_EVENT_SPRING)
            else:
              bomb.movement = Bomb.BOMB_NO_MOVEMENT
              self.add_sound_event(SoundPlayer.SOUND_EVENT_KICK)

  #----------------------------------------------------------------------------

  def __update_players(self, dt, immortal_player_numbers):
    time_now = pygame.time.get_ticks()
    release_disease_cloud = False
    
    if time_now > self.create_disease_cloud_at:
      self.create_disease_cloud_at = time_now + 200     # release the cloud every 200 ms
      release_disease_cloud = True
    
    for player in self.players:
      player.update_effect_timers(dt)

      if player.is_dead():
        continue
      
      if release_disease_cloud and player.get_disease() != Player.DISEASE_NONE:
        self.add_animation_event(Renderer.ANIMATION_EVENT_DISEASE_CLOUD,Renderer.map_position_to_pixel_position(player.get_position(),(0,0)))
      
      if self.winning_color == -1:
        self.winning_color = player.get_team_number()
      elif self.winning_color != player.get_team_number():
        self.game_is_over = False
        
      player_tile_position = player.get_tile_position()
      player_tile = self.tiles[player_tile_position[1]][player_tile_position[0]]
      
      if player.get_state() != Player.STATE_IN_AIR and player.get_state() != Player.STATE_TELEPORTING and (self.tile_has_flame(player_tile.coordinates) or self.tile_has_lava(player_tile.coordinates)):

        # if player immortality cheat isn't activated        
        if not (player.get_number() in immortal_player_numbers):
          flames = self.get_tile_at(player_tile.coordinates).flames
        
          # assign kill counts
        
          for flame in flames:
            increase_kills_by = 1 if flame.player != player else -1   # self kill decreases the kill count
            flame.player.set_kills(flame.player.get_kills() + increase_kills_by)
        
          player.kill(self)
          continue
      
      if player_tile.item != None:
        player.give_item(player_tile.item,self)
        player_tile.item = None
      
      if player.is_in_air():
        if player.get_state_time() > Player.JUMP_DURATION / 2:  # jump to destination tile in the middle of the flight
          player.move_to_tile_center(player.get_jump_destination())      
      elif player.is_teleporting():
        if player.get_state_time() > Player.TELEPORT_DURATION / 2:
          player.move_to_tile_center(player.get_teleport_destination())
      elif player_tile.special_object == MapTile.SPECIAL_OBJECT_TRAMPOLINE and player.is_near_tile_center():
        player.send_to_air(self)
      elif (player_tile.special_object == MapTile.SPECIAL_OBJECT_TELEPORT_A or player_tile.special_object == MapTile.SPECIAL_OBJECT_TELEPORT_B) and player.is_near_tile_center():
        player.teleport(self)
      elif player.get_disease() != Player.DISEASE_NONE:
        players_at_tile = self.get_players_at_tile(player_tile_position)

        transmitted = False

        for player_at_tile in players_at_tile:
          if player_at_tile.get_disease() == Player.DISEASE_NONE:
            transmitted = True
            player_at_tile.set_disease(player.get_disease(),player.get_disease_time())  # transmit disease
          
        #if transmitted and random.randint(0,2) == 0:
        #  self.add_sound_event(SoundPlayer.SOUND_EVENT_GO_AWAY)

  #----------------------------------------------------------------------------

  ## Updates some things on the map that change with time.

  def update(self, dt, immortal_player_numbers=[]):
    self.time_from_start += dt
    
    self.danger_map_is_up_to_date = False    # reset this each frame
    
    i = 0
    
    self.earthquake_time_left = max(0,self.earthquake_time_left - dt)
    
    while i < len(self.items_to_give_away):  # giving away items of dead players
      item = self.items_to_give_away[i]
      
      if self.time_from_start >= item[0]:
        self.spread_items(item[1])
        self.items_to_give_away.remove(item)
        
        debug_log("giving away items")
          
      i += 1

    self.__update_bombs(dt)

    for line in self.tiles:
      for tile in line:
        if tile.to_be_destroyed and tile.kind == MapTile.TILE_BLOCK and not self.tile_has_flame(tile.coordinates):
          tile.kind = MapTile.TILE_FLOOR
          self.number_of_blocks -= 1
          tile.to_be_destroyed = False
        
        i = 0
        
        while True:
          if i >= len(tile.flames):
            break
          
          if tile.kind == MapTile.TILE_BLOCK:  # flame on a block tile -> destroy the block
            tile.to_be_destroyed = True
          elif tile.kind == MapTile.TILE_FLOOR and tile.item != None:
            tile.item = None                   # flame destroys the item
          
          bombs_inside_flame = self.bombs_on_tile(tile.coordinates)
          
          for bomb in bombs_inside_flame:      # bomb inside flame -> detonate it
            self.bomb_explodes(bomb)
          
          flame = tile.flames[i]
          
          flame.time_to_burnout -= dt
          
          if flame.time_to_burnout < 0:
            tile.flames.remove(flame)
      
          i += 1
    
    self.game_is_over = True
    self.winning_color = -1

    self.__update_players(dt,immortal_player_numbers)
          
    if self.state == GameMap.STATE_WAITING_TO_PLAY:  
      if self.time_from_start >= self.start_game_at:
        self.state = GameMap.STATE_PLAYING
        self.add_sound_event(SoundPlayer.SOUND_EVENT_GO)
    if self.state == GameMap.STATE_FINISHING:
      if self.time_from_start >= self.end_game_at:
        self.state = GameMap.STATE_GAME_OVER
      elif not self.win_announced:
        if self.time_from_start >= self.announce_win_at:
          self.add_sound_event(SoundPlayer.SOUND_EVENT_WIN_0 + self.winner_team)
          self.win_announced = True
    elif self.state != GameMap.STATE_GAME_OVER and (self.game_is_over or self.time_is_up()):
      self.end_game_at = self.time_from_start + 5000
      self.state = GameMap.STATE_FINISHING
      self.winner_team = self.winning_color if self.game_is_over else -1   # time up = draw
      self.announce_win_at = self.time_from_start + 2000
    
  #----------------------------------------------------------------------------

  def get_winner_team(self):
    return self.winner_team

  #----------------------------------------------------------------------------
    
  def get_state(self):
    return self.state

  #----------------------------------------------------------------------------
    
  def add_bomb(self, bomb):
    self.bombs.append(bomb)

  #----------------------------------------------------------------------------

  ## Returns a snapshot of the bombs currently on the map.

  def get_bombs(self):
    return tuple(self.bombs)

  #----------------------------------------------------------------------------

  def get_environment_name(self):
    return self.environment_name

  #----------------------------------------------------------------------------
  
  ## Returns a snapshot of the players currently on the map.

  def get_players(self):
    return tuple(self.players)

  #----------------------------------------------------------------------------

  ## Gets a dict that maps numbers to players (with Nones if player with given number doesn't exist).

  def get_players_by_numbers(self):
    return self.players_by_numbers

  #----------------------------------------------------------------------------

  def get_tiles(self):
    return self.tiles

  #----------------------------------------------------------------------------

  def __str__(self):
    result = ""

    for line in self.tiles:
      for tile in line:
        if tile.kind == MapTile.TILE_FLOOR:
          result += " "
        elif tile.kind == MapTile.TILE_BLOCK:
          result += "x"
        else:
          result += "#"
  
      result += "\n"

    return result

#==============================================================================

## Defines how a game is set up, i.e. how many players
#  there are, what are the teams etc. Setup does not include
#  the selected map.

class PlaySetup(object):
  MAX_GAMES = 20
  TIME_LIMIT_OPTIONS = [0,60,90,120,180,240,300]   ##< possible time limits per game in seconds, 0 = no limit

  #----------------------------------------------------------------------------
  
  def __init__(self):
    self.player_slots = [None for i in range(10)]    ##< player slots: (player_number, team_color),
                                                     #   negative player_number = AI, slot index ~ player color index
    self.number_of_games = 10
    self.time_limit = 0                              ##< time limit of each game in seconds, 0 = no limit
    
    # default setup, player 0 vs 3 AI players:
    self.player_slots[0] = (0,0)
    self.player_slots[1] = (-1,1)
    self.player_slots[2] = (-1,2)
    self.player_slots[3] = (-1,3)

  #----------------------------------------------------------------------------

  def get_slots(self):
    return self.player_slots

  #----------------------------------------------------------------------------

  def get_number_of_games(self):
    return self.number_of_games

  #----------------------------------------------------------------------------

  def set_number_of_games(self, number_of_games):
    self.number_of_games = number_of_games

  #----------------------------------------------------------------------------
  
  def increase_number_of_games(self):
    self.number_of_games = self.number_of_games % PlaySetup.MAX_GAMES + 1

  #----------------------------------------------------------------------------
  
  def decrease_number_of_games(self):
    self.number_of_games = (self.number_of_games - 2) % PlaySetup.MAX_GAMES + 1

  #----------------------------------------------------------------------------

  ## Gets the time limit of each game in seconds (0 = no limit).

  def get_time_limit(self):
    return self.time_limit

  #----------------------------------------------------------------------------

  def set_time_limit(self, time_limit):
    self.time_limit = time_limit

  #----------------------------------------------------------------------------

  ## Moves the time limit to the next option in TIME_LIMIT_OPTIONS (wrapping around).

  def increase_time_limit(self):
    self.__shift_time_limit(1)

  #----------------------------------------------------------------------------

  def decrease_time_limit(self):
    self.__shift_time_limit(-1)

  #----------------------------------------------------------------------------

  def __shift_time_limit(self, step):
    options = PlaySetup.TIME_LIMIT_OPTIONS

    try:
      index = options.index(self.time_limit)
    except ValueError:   # custom value, restart from no limit
      index = 0

    self.time_limit = options[(index + step) % len(options)]
   
#==============================================================================

## Something that can be saved/loaded to/from string.
  
class StringSerializable(object):

  #----------------------------------------------------------------------------

  def save_to_string(self):
    return ""

  #----------------------------------------------------------------------------
  
  def load_from_string(self, input_string):
    return

  #----------------------------------------------------------------------------
  
  def save_to_file(self, filename):
    text_file = open(filename,"w")
    text_file.write(self.save_to_string())
    text_file.close()

  #----------------------------------------------------------------------------
  
  def load_from_file(self, filename):
    with open(filename,"r") as text_file:
      self.load_from_string(text_file.read())
    
#==============================================================================

## Handles conversion of keyboard events to actions of players, plus general
#  actions (such as menu, ...). Also managed some more complex input processing.

class PlayerKeyMaps(StringSerializable):
  ACTION_UP = 0
  ACTION_RIGHT = 1
  ACTION_DOWN = 2
  ACTION_LEFT = 3
  ACTION_BOMB = 4
  ACTION_SPECIAL = 5
  ACTION_MENU = 6                ##< brings up the main menu 
  ACTION_BOMB_DOUBLE = 7
  
  MOUSE_CONTROL_UP = -1
  MOUSE_CONTROL_RIGHT = -2
  MOUSE_CONTROL_DOWN = -3
  MOUSE_CONTROL_LEFT = -4
  MOUSE_CONTROL_BUTTON_L = -5
  MOUSE_CONTROL_BUTTON_M = -6
  MOUSE_CONTROL_BUTTON_R = -7
  
  MOUSE_CONTROL_BIAS = 2         ##< mouse movement bias in pixels
  
  TYPED_STRING_BUFFER_LENGTH = 15
  
  ACTION_NAMES = {
    ACTION_UP : "up",
    ACTION_RIGHT : "right",
    ACTION_DOWN : "down",
    ACTION_LEFT : "left",
    ACTION_BOMB : "bomb",
    ACTION_SPECIAL : "special",
    ACTION_MENU : "menu",
    ACTION_BOMB_DOUBLE : "bomb double" 
    }
  
  MOUSE_ACTION_NAMES = {
    MOUSE_CONTROL_UP : "m up",
    MOUSE_CONTROL_RIGHT : "m right",
    MOUSE_CONTROL_DOWN : "m down",
    MOUSE_CONTROL_LEFT : "m left",
    MOUSE_CONTROL_BUTTON_L : "m L",
    MOUSE_CONTROL_BUTTON_M : "m M",
    MOUSE_CONTROL_BUTTON_R : "m R"
    }
  
  MOUSE_CONTROL_SMOOTH_OUT_TIME = 50

  #----------------------------------------------------------------------------

  def __init__(self):
    self.key_maps = {}  ##< maps keys to tuples of a format: (player_number, action), for general actions player_number will be -1
    
    self.bomb_key_last_pressed_time = [0 for i in range(10)]  ##< for bomb double press detection
    self.bomb_key_previous_state = [False for i in range(10)] ##< for bomb double press detection

    self.allow_mouse_control = False    ##< if true, player movement by mouse is allowed, otherwise not

    mouse_control_constants = [
      PlayerKeyMaps.MOUSE_CONTROL_UP,
      PlayerKeyMaps.MOUSE_CONTROL_RIGHT,
      PlayerKeyMaps.MOUSE_CONTROL_DOWN,
      PlayerKeyMaps.MOUSE_CONTROL_LEFT,
      PlayerKeyMaps.MOUSE_CONTROL_BUTTON_L,
      PlayerKeyMaps.MOUSE_CONTROL_BUTTON_M,
      PlayerKeyMaps.MOUSE_CONTROL_BUTTON_R]

    self.mouse_control_states = {}
    self.mouse_control_keep_until = {}  ##< time in which specified control was activated,
                                        #   helps keeping them active for a certain amount of time to smooth them out 
    mouse_control_states = {
      PlayerKeyMaps.MOUSE_CONTROL_UP : False,
      PlayerKeyMaps.MOUSE_CONTROL_RIGHT : False,
      PlayerKeyMaps.MOUSE_CONTROL_DOWN : False,
      PlayerKeyMaps.MOUSE_CONTROL_LEFT : False,
      PlayerKeyMaps.MOUSE_CONTROL_BUTTON_L : False,
      PlayerKeyMaps.MOUSE_CONTROL_BUTTON_M : False,
      PlayerKeyMaps.MOUSE_CONTROL_BUTTON_R : False
      }

    for item in mouse_control_constants:
      self.mouse_control_states[item] = False
      self.mouse_control_keep_until[item] = 0
      
    self.mouse_button_states = [False,False,False,False,False] ##< (left, right, middle, wheel up, wheel down)
    self.previous_mouse_button_states = [False,False,False,False,False]  
    self.last_mouse_update_frame = -1
    
    
    self.name_code_mapping = {}     # holds a mapping of key names to pygame key codes
    
    for key_code in all_pygame_key_codes():
      self.name_code_mapping[pygame.key.name(key_code)] = key_code
     
    self.typed_string_buffer = [" " for i in range(PlayerKeyMaps.TYPED_STRING_BUFFER_LENGTH)]
     
    self.reset()

  #----------------------------------------------------------------------------

  def pygame_name_to_key_code(self, pygame_name):
    try:
      return self.name_code_mapping[pygame_name]
    except KeyError:
      return -1

  #----------------------------------------------------------------------------

  ## Returns a state of mouse buttons including mouse wheel (unlike pygame.mouse.get_pressed) as
  #  a tuple (left, right, middle, wheel up, wheel down).

  def get_mouse_button_states(self):
    return self.mouse_button_states

  #----------------------------------------------------------------------------
    
  ## Returns a tuple corresponding to mouse buttons (same as get_mouse_button_states) where each
  #  item says if the button has been pressed since the last frame.
    
  def get_mouse_button_events(self):
    result = []
    
    for i in range(5):
      result.append(self.mouse_button_states[i] and not self.previous_mouse_button_states[i])
    
    return result

  #----------------------------------------------------------------------------
    
  ## This informs the object abour pygame events so it can keep track of some input states.
    
  def process_pygame_events(self, pygame_events, frame_number):
    if frame_number != self.last_mouse_update_frame:
      # first time calling this function this frame => reset states
    
      for i in range(5):      # for each of 5 buttons
        self.previous_mouse_button_states[i] = self.mouse_button_states[i]
    
      button_states = pygame.mouse.get_pressed()
    
      self.mouse_button_states[0] = button_states[0]
      self.mouse_button_states[1] = button_states[2]
      self.mouse_button_states[2] = button_states[1]
      self.mouse_button_states[3] = False
      self.mouse_button_states[4] = False     
      self.last_mouse_update_frame = frame_number

    for pygame_event in pygame_events:
      if pygame_event.type == pygame.MOUSEWHEEL:   # since pygame 2 the wheel is its own event, not mouse buttons 4 and 5
        if pygame_event.y > 0:
          self.mouse_button_states[3] = True
        elif pygame_event.y < 0:
          self.mouse_button_states[4] = True
      elif pygame_event.type == pygame.KEYDOWN:
        typed_character = pygame_event.unicode   # key codes are no longer character codes, the event carries the character
        
        if len(typed_character) > 0:
          self.typed_string_buffer = self.typed_string_buffer[1:]
          self.typed_string_buffer.append(typed_character)

  #----------------------------------------------------------------------------
        
  def clear_typing_buffer(self):
    self.typed_string_buffer = [" " for i in range(PlayerKeyMaps.TYPED_STRING_BUFFER_LENGTH)]

  #----------------------------------------------------------------------------
        
  def string_was_typed(self, string):
    return str.find("".join(self.typed_string_buffer),string) >= 0

  #----------------------------------------------------------------------------
        
  def reset(self):
    self.allow_control_by_mouse(False)
    self.set_player_key_map(0,pygame.K_w,pygame.K_d,pygame.K_s,pygame.K_a,pygame.K_c,pygame.K_v)
    self.set_player_key_map(1,pygame.K_UP,pygame.K_RIGHT,pygame.K_DOWN,pygame.K_LEFT,pygame.K_RETURN,pygame.K_RSHIFT)
    self.set_player_key_map(2,pygame.K_u,pygame.K_k,pygame.K_j,pygame.K_h,pygame.K_o,pygame.K_p)
    self.set_player_key_map(3,PlayerKeyMaps.MOUSE_CONTROL_UP,PlayerKeyMaps.MOUSE_CONTROL_RIGHT,PlayerKeyMaps.MOUSE_CONTROL_DOWN,PlayerKeyMaps.MOUSE_CONTROL_LEFT,PlayerKeyMaps.MOUSE_CONTROL_BUTTON_L,PlayerKeyMaps.MOUSE_CONTROL_BUTTON_R)
    self.set_special_key_map(pygame.K_ESCAPE)

  #----------------------------------------------------------------------------

  ##< Gets a direction of given action (0 - up, 1 - right, 2 - down, 3 - left).

  @staticmethod
  def get_action_direction_number(action):
    if action == PlayerKeyMaps.ACTION_UP:
      return 0
    elif action == PlayerKeyMaps.ACTION_RIGHT:
      return 1
    elif action == PlayerKeyMaps.ACTION_DOWN:
      return 2
    elif action == PlayerKeyMaps.ACTION_LEFT:
      return 3
    
    return 0

  #----------------------------------------------------------------------------

  @staticmethod
  def get_opposite_action(action):
    if action == PlayerKeyMaps.ACTION_UP:
      return PlayerKeyMaps.ACTION_DOWN
    elif action == PlayerKeyMaps.ACTION_RIGHT:
      return PlayerKeyMaps.ACTION_LEFT
    elif action == PlayerKeyMaps.ACTION_DOWN:
      return PlayerKeyMaps.ACTION_UP
    elif action == PlayerKeyMaps.ACTION_LEFT:
      return PlayerKeyMaps.ACTION_RIGHT
    
    return action

  #----------------------------------------------------------------------------

  @staticmethod
  def key_to_string(key):
    if key == None:
      return "none"
    
    if key in PlayerKeyMaps.MOUSE_ACTION_NAMES:
      result = PlayerKeyMaps.MOUSE_ACTION_NAMES[key]
    else:
      result = pygame.key.name(key)
    
      if result in ("","unknown key"):   # pygame 2 returns an empty string for unnamed keys, pygame 1.9 returned "unknown key"
        result = str(key)
    
    return result   

  #----------------------------------------------------------------------------

  def set_one_key_map(self, key, player_number, action):
    if key != None:
      self.key_maps[key] = (player_number,action)
      
      to_be_deleted = []
      
      for item in self.key_maps:     # get rid of possible collissions
        if item != key and self.key_maps[item] == (player_number,action):
          to_be_deleted.append(item)
          
      for item in to_be_deleted:
        del self.key_maps[item]

  #----------------------------------------------------------------------------

  ## Sets a key mapping for a player of specified (non-negative) number.

  def set_player_key_map(self, player_number, key_up, key_right, key_down, key_left, key_bomb, key_special):
    self.set_one_key_map(key_up,player_number,PlayerKeyMaps.ACTION_UP)
    self.set_one_key_map(key_right,player_number,PlayerKeyMaps.ACTION_RIGHT)
    self.set_one_key_map(key_down,player_number,PlayerKeyMaps.ACTION_DOWN)
    self.set_one_key_map(key_left,player_number,PlayerKeyMaps.ACTION_LEFT)
    self.set_one_key_map(key_bomb,player_number,PlayerKeyMaps.ACTION_BOMB)
    self.set_one_key_map(key_special,player_number,PlayerKeyMaps.ACTION_SPECIAL)

  #----------------------------------------------------------------------------

  ## Gets a dict that says how keys are mapped for a specific player. Format: {action_code : key_code, ...}, the
  #  dict will contain all actions and possibly None values for unmapped actions.

  def get_players_key_mapping(self, player_number):
    result = {action : None for action in (
      PlayerKeyMaps.ACTION_UP,
      PlayerKeyMaps.ACTION_RIGHT,
      PlayerKeyMaps.ACTION_DOWN,
      PlayerKeyMaps.ACTION_LEFT,
      PlayerKeyMaps.ACTION_BOMB,
      PlayerKeyMaps.ACTION_SPECIAL)}
    
    for key in self.key_maps:
      if self.key_maps[key][0] == player_number:
        result[self.key_maps[key][1]] = key
    
    return result

  #----------------------------------------------------------------------------

  def allow_control_by_mouse(self, allow=True):
   self.allow_mouse_control = allow

  #----------------------------------------------------------------------------

  def set_special_key_map(self, key_menu):
    self.set_one_key_map(key_menu,-1,PlayerKeyMaps.ACTION_MENU)

  #----------------------------------------------------------------------------

  ## Makes a human-readable string that represents the current key-mapping.

  def save_to_string(self):
    result = ""

    for i in range(Game.NUMBER_OF_CONTROLLED_PLAYERS):  # 4 players
      mapping = self.get_players_key_mapping(i)
      
      for action in mapping:
        result += str(i + 1) + " " + PlayerKeyMaps.ACTION_NAMES[action] + ": " + str(mapping[action]) + "\n"

    result += PlayerKeyMaps.ACTION_NAMES[PlayerKeyMaps.ACTION_MENU] + ": " + str(self.get_menu_key_map())
    
    return result

  #----------------------------------------------------------------------------
    
  ## Loads the mapping from string produced by save_to_string(...).
    
  def load_from_string(self, input_string):
    self.key_maps = {}
    
    lines = input_string.split("\n")
    
    for line in lines:
      line = line.lstrip().rstrip()
      
      try:
        key = int(line[line.find(":") + 1:])
      except Exception as e:
        key = None
      
      if line.find(PlayerKeyMaps.ACTION_NAMES[PlayerKeyMaps.ACTION_MENU]) == 0:
        self.set_one_key_map(key,-1,PlayerKeyMaps.ACTION_MENU)
      else:
        player_number = int(line[0]) - 1
        action_name = line[2:line.find(":")]
        
        action = None
        
        for helper_action in PlayerKeyMaps.ACTION_NAMES:
          if PlayerKeyMaps.ACTION_NAMES[helper_action] == action_name:
            action = helper_action
            break
      
        self.set_one_key_map(key,player_number,action)

  #----------------------------------------------------------------------------
    
  def get_menu_key_map(self):
    for key in self.key_maps:
      if self.key_maps[key][0] == -1:
        return key
      
    return None

  #----------------------------------------------------------------------------

  ## Returns a list of mouse control actions currently being performed (if mouse
  #  control is not allowed, the list will always be empty)

  def get_current_mouse_control_states(self):
    result = []
    
    if not self.allow_mouse_control:
      return result
    
    for mouse_action in self.mouse_control_states:
      if self.mouse_control_states[mouse_action]:
        result.append(mouse_action)
      
    return result

  #----------------------------------------------------------------------------

  ## From currently pressed keys makes a list of actions being currently performed and
  #  returns it, format: (player_number, action).

  def get_current_actions(self):
    keys_pressed = pygame.key.get_pressed()

    result = []

    reset_bomb_key_previous_state = [True for i in range(10)]

    # check mouse control:

    if self.allow_mouse_control:
      screen_center = (Renderer.get_screen_size()[0] // 2,Renderer.get_screen_size()[1] // 2)
      mouse_position = pygame.mouse.get_pos(screen_center)
      pressed = pygame.mouse.get_pressed()
      
      current_time = pygame.time.get_ticks()
      
      for item in self.mouse_control_states:    # reset
        if current_time > self.mouse_control_keep_until[item]:
          self.mouse_control_states[item] = False
      
      dx = abs(mouse_position[0] - screen_center[0])
      dy = abs(mouse_position[1] - screen_center[1])

      if dx > dy:            # choose the prevelant axis
        d_value = dx
        axis = 0
        axis_forward = PlayerKeyMaps.MOUSE_CONTROL_RIGHT
        axis_back = PlayerKeyMaps.MOUSE_CONTROL_LEFT
      else:
        axis = 1
        axis_forward = PlayerKeyMaps.MOUSE_CONTROL_DOWN
        axis_back = PlayerKeyMaps.MOUSE_CONTROL_UP
        d_value = dy

      if d_value > PlayerKeyMaps.MOUSE_CONTROL_BIAS:
        forward = mouse_position[axis] > screen_center[axis]
          
        self.mouse_control_states[axis_forward] = forward
        self.mouse_control_states[axis_back] = not forward          
        self.mouse_control_keep_until[axis_forward if forward else axis_back] = current_time + PlayerKeyMaps.MOUSE_CONTROL_SMOOTH_OUT_TIME  
        
      helper_buttons = (PlayerKeyMaps.MOUSE_CONTROL_BUTTON_L, PlayerKeyMaps.MOUSE_CONTROL_BUTTON_M, PlayerKeyMaps.MOUSE_CONTROL_BUTTON_R)

      for i in range(3):
        if pressed[i]:
          self.mouse_control_states[helper_buttons[i]] = True  
          self.mouse_control_keep_until[helper_buttons[i]] = current_time

      pygame.mouse.set_pos(screen_center)

    for key_code in self.key_maps:
      try:
        key_is_active = self.mouse_control_states[key_code] if key_code < 0 else keys_pressed[key_code]
      except IndexError as e:
        key_is_active = False
      
      if key_is_active:
        action_tuple = self.key_maps[key_code]  
        result.append(action_tuple)
        
        if action_tuple[1] == PlayerKeyMaps.ACTION_BOMB:
          player_number = action_tuple[0]
          
          if self.bomb_key_previous_state[player_number] == False and pygame.time.get_ticks() - self.bomb_key_last_pressed_time[player_number] < 200:
            result.append((player_number,PlayerKeyMaps.ACTION_BOMB_DOUBLE))
          
          self.bomb_key_last_pressed_time[player_number] = pygame.time.get_ticks()
          
          self.bomb_key_previous_state[player_number] = True
          reset_bomb_key_previous_state[player_number] = False

    for i in range(10):
      if reset_bomb_key_previous_state[i]:
        self.bomb_key_previous_state[i] = False

    return result

#==============================================================================

class SoundPlayer(object):
  # sound events used by other classes to tell soundplayer what to play
  
  SOUND_EVENT_EXPLOSION = 0
  SOUND_EVENT_BOMB_PUT = 1
  SOUND_EVENT_WALK = 2
  SOUND_EVENT_KICK = 3
  SOUND_EVENT_DIARRHEA = 4
  SOUND_EVENT_SPRING = 5
  SOUND_EVENT_SLOW = 6
  SOUND_EVENT_DISEASE = 7
  SOUND_EVENT_CLICK = 8
  SOUND_EVENT_THROW = 9
  SOUND_EVENT_TRAMPOLINE = 10
  SOUND_EVENT_TELEPORT = 11
  SOUND_EVENT_DEATH = 12
  SOUND_EVENT_WIN_0 = 13
  SOUND_EVENT_WIN_1 = 14
  SOUND_EVENT_WIN_2 = 15
  SOUND_EVENT_WIN_3 = 16
  SOUND_EVENT_WIN_4 = 17
  SOUND_EVENT_WIN_5 = 18
  SOUND_EVENT_WIN_6 = 19
  SOUND_EVENT_WIN_7 = 20
  SOUND_EVENT_WIN_8 = 21
  SOUND_EVENT_WIN_9 = 22
  SOUND_EVENT_GO_AWAY = 23
  SOUND_EVENT_GO = 24
  SOUND_EVENT_EARTHQUAKE = 25
  SOUND_EVENT_CONFIRM = 26

  #----------------------------------------------------------------------------
  
  def __init__(self):
    self.sound_volume = 0.5
    self.music_volume = 0.5
   
    self.sounds = {}
    self.sounds[SoundPlayer.SOUND_EVENT_EXPLOSION] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"explosion.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_BOMB_PUT] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"bomb.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_WALK] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"footsteps.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_KICK] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"kick.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_SPRING] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"spring.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_DIARRHEA] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"fart.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_SLOW] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"slow.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_DISEASE] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"disease.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_CLICK] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"click.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_THROW] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"throw.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_TRAMPOLINE] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"trampoline.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_TELEPORT] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"teleport.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_DEATH] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"death.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_GO] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"go.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_EARTHQUAKE] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"earthquake.wav"))
    self.sounds[SoundPlayer.SOUND_EVENT_CONFIRM] = pygame.mixer.Sound(os.path.join(Game.RESOURCE_PATH,"confirm.wav"))

    self.music_filenames = [
      "music_loyalty_freak_slow_pogo.wav",
      "music_anonymous420_start_to_play.wav",
      "music_anonymous420_first_step_for_your_tech.wav",
      "music_anonymous420_echo_blues_effect.wav",
      "music_loyalty_freak_music_enby.wav"
      ]
 
    self.current_music_index = -1
    
    self.playing_walk = False
    self.kick_last_played_time = 0

  #----------------------------------------------------------------------------
     
  def play_once(self, filename):
    sound = pygame.mixer.Sound(filename)
    sound.set_volume(self.sound_volume)
    sound.play()

  #----------------------------------------------------------------------------
   
  def set_music_volume(self, new_volume):
    self.music_volume = new_volume if new_volume > Settings.SOUND_VOLUME_THRESHOLD else 0
    
    debug_log("changing music volume to " + str(self.music_volume))
    
    if new_volume > Settings.SOUND_VOLUME_THRESHOLD:
      if not pygame.mixer.music.get_busy():
        pygame.mixer.music.play()
      
      pygame.mixer.music.set_volume(new_volume)
    else:
      pygame.mixer.music.stop()

  #----------------------------------------------------------------------------
      
  def set_sound_volume(self, new_volume):
    self.sound_volume = new_volume if new_volume > Settings.SOUND_VOLUME_THRESHOLD else 0
    
    debug_log("changing sound volume to " + str(self.sound_volume))
    
    for sound in self.sounds:
      self.sounds[sound].set_volume(self.sound_volume)

  #----------------------------------------------------------------------------
   
  def change_music(self):
    while True:
      new_music_index = random.randint(0,len(self.music_filenames) - 1)
      
      if new_music_index == self.current_music_index:
        continue
      
      break
    
    self.current_music_index = new_music_index
    
    music_name = self.music_filenames[self.current_music_index]
    
    debug_log("changing music to \"" + music_name + "\"")
    
    pygame.mixer.music.stop()
    pygame.mixer.music.load(os.path.join(Game.RESOURCE_PATH,music_name))
    pygame.mixer.music.set_volume(self.music_volume)
    pygame.mixer.music.play(-1)

  #----------------------------------------------------------------------------
   
  def play_sound_event(self,sound_event):
    self.process_events([sound_event])

  #----------------------------------------------------------------------------
   
  ## Processes a list of sound events (see class constants) by playing
  #  appropriate sounds.
    
  def process_events(self, sound_event_list): 
    stop_playing_walk = True
    
    for sound_event in sound_event_list: 
      if sound_event in (                        # simple sound play
        SoundPlayer.SOUND_EVENT_EXPLOSION,
        SoundPlayer.SOUND_EVENT_CLICK,
        SoundPlayer.SOUND_EVENT_BOMB_PUT,
        SoundPlayer.SOUND_EVENT_SPRING,
        SoundPlayer.SOUND_EVENT_DIARRHEA,
        SoundPlayer.SOUND_EVENT_SLOW,
        SoundPlayer.SOUND_EVENT_DISEASE,
        SoundPlayer.SOUND_EVENT_THROW,
        SoundPlayer.SOUND_EVENT_TRAMPOLINE,
        SoundPlayer.SOUND_EVENT_TELEPORT,
        SoundPlayer.SOUND_EVENT_DEATH,
        SoundPlayer.SOUND_EVENT_GO,
        SoundPlayer.SOUND_EVENT_EARTHQUAKE,
        SoundPlayer.SOUND_EVENT_CONFIRM
        ):
        self.sounds[sound_event].play()
    
      elif sound_event == SoundPlayer.SOUND_EVENT_WALK:
        if not self.playing_walk:
          self.sounds[SoundPlayer.SOUND_EVENT_WALK].play(loops=-1)
          self.playing_walk = True
        
        stop_playing_walk = False
      elif sound_event == SoundPlayer.SOUND_EVENT_KICK:
        time_now = pygame.time.get_ticks()
        
        if time_now > self.kick_last_played_time + 200:    # wait 200 ms before playing kick sound again        
          self.sounds[SoundPlayer.SOUND_EVENT_KICK].play()
          self.kick_last_played_time = time_now
      elif SoundPlayer.SOUND_EVENT_WIN_0 <= sound_event <= SoundPlayer.SOUND_EVENT_WIN_9:
        self.play_once(os.path.join(Game.RESOURCE_PATH,"win" + str(sound_event - SoundPlayer.SOUND_EVENT_WIN_0) + ".wav"))
      
    if self.playing_walk and stop_playing_walk:
      self.sounds[SoundPlayer.SOUND_EVENT_WALK].stop()
      self.playing_walk = False
    
  #  if not self.playing_walk = False
    
#==============================================================================

class Animation(object):

  #----------------------------------------------------------------------------

  def __init__(self, filename_prefix, start_number, end_number, filename_postfix, framerate = 10):
    self.framerate = framerate
    self.frame_time = 1000 / self.framerate
    
    self.frame_images = []
    
    for i in range(start_number,end_number + 1):
      self.frame_images.append(pygame.image.load(filename_prefix + str(i) + filename_postfix))
      
    self.playing_instances = []   ##< A set of playing animations, it is a list of tuples in
                                  #  a format: (pixel_coordinates, started_playing).     

  #----------------------------------------------------------------------------

  def play(self, coordinates):
    # convert center coordinates to top left coordinates:
    
    top_left = (coordinates[0] - self.frame_images[0].get_size()[0] // 2,coordinates[1] - self.frame_images[0].get_size()[1] // 2)
    self.playing_instances.append((top_left,pygame.time.get_ticks()))

  #----------------------------------------------------------------------------
    
  def draw(self, surface):
    i = 0
    
    time_now = pygame.time.get_ticks()
    
    while True:
      if i >= len(self.playing_instances):
        break
      
      playing_instance = self.playing_instances[i]
      
      frame = int((time_now - playing_instance[1]) / self.frame_time)
      
      if frame >= len(self.frame_images):
        self.playing_instances.remove(playing_instance)
        continue
        
      surface.blit(self.frame_images[frame],playing_instance[0])
      
      i += 1

#==============================================================================

## Menu text colors for boolean settings, in the format described below.

MENU_COLOR_ON = "^#1DF53A"
MENU_COLOR_OFF = "^#F51111"

## Formats a boolean as the colored on/off label shown in menus.

def bool_to_on_off(bool_value):
  return MENU_COLOR_ON + "on" if bool_value else MENU_COLOR_OFF + "off"

## Abstract class representing a game menu. Menu item strings can contain formatting characters:
#
#  ^htmlcolorcode - sets the text color (HTML #rrggbb format,e.g. ^#2E44BF) from here to end of line or another formatting character
    
class Menu(object):
  MENU_STATE_SELECTING = 0                ##< still selecting an item
  MENU_STATE_CONFIRM = 1                  ##< menu has been confirmed
  MENU_STATE_CANCEL = 2                   ##< menu has been cancelled
  MENU_STATE_CONFIRM_PROMPT = 3           ##< prompting an action
  
  MENU_MAX_ITEMS_VISIBLE = 11

  #----------------------------------------------------------------------------
  
  def __init__(self,sound_player):
    self.text = ""
    self.text_as_table = False            ##< whether the text is a tabulator separated table
    self.selected_item = (0,0)            ##< row, column
    self.items = []                       ##< list (rows) of lists (column)
    self.menu_left = False
    self.confirm_prompt_result = None     ##< True, False or None
    self.scroll_position = 0              ##< index of the first visible row
    self.sound_player = sound_player
    self.action_keys_previous_state = {
      PlayerKeyMaps.ACTION_UP : True,
      PlayerKeyMaps.ACTION_RIGHT : True,
      PlayerKeyMaps.ACTION_DOWN : True,
      PlayerKeyMaps.ACTION_LEFT : True,
      PlayerKeyMaps.ACTION_BOMB : True,
      PlayerKeyMaps.ACTION_SPECIAL : True,
      PlayerKeyMaps.ACTION_BOMB_DOUBLE: True,
      PlayerKeyMaps.ACTION_MENU : True}        ##< to detect single key presses, the values have to be True in order not to rect immediatelly upon entering the menu
    self.state = Menu.MENU_STATE_SELECTING
    pass

  #----------------------------------------------------------------------------

  def get_scroll_position(self):
    return self.scroll_position

  #----------------------------------------------------------------------------

  def get_state(self):
    return self.state

  #----------------------------------------------------------------------------
    
  def prompt_action_confirm(self):
    self.confirm_prompt_result = None
    self.state = Menu.MENU_STATE_CONFIRM_PROMPT

  #----------------------------------------------------------------------------
    
  def get_text(self):
    return self.text

  #----------------------------------------------------------------------------

  ## Says whether the menu text should be laid out as a table.

  def text_is_table(self):
    return self.text_as_table

  #----------------------------------------------------------------------------
  
  ## Returns menu items in format: ( (column 1 row 1 text), (column 1 row 2 text), ...), ((column 2 row 1 text), ...) ).
  
  def get_items(self):
    return self.items

  #----------------------------------------------------------------------------
  
  ## Returns a selected menu item in format (row, column).
  
  def get_selected_item(self):
    return self.selected_item

  #----------------------------------------------------------------------------
  
  def process_inputs(self, input_list):
    if self.menu_left:
      self.menu_left = False
      self.state = Menu.MENU_STATE_SELECTING
      
      for action_code in self.action_keys_previous_state:
        self.action_keys_previous_state[action_code] = True
        
      return
    
    actions_processed = []
    actions_pressed = []
    
    for action in input_list:
      action_code = action[1]
      
      if not self.action_keys_previous_state[action_code]:
        # the following condition disallows ACTION_BOMB and ACTION_BOMB_DOUBLE to be in the list at the same time => causes trouble
        if (not (action_code in actions_pressed) and not(
          (action_code == PlayerKeyMaps.ACTION_BOMB and PlayerKeyMaps.ACTION_BOMB_DOUBLE in actions_pressed) or
          (action_code == PlayerKeyMaps.ACTION_BOMB_DOUBLE and PlayerKeyMaps.ACTION_BOMB in actions_pressed) )):
          actions_pressed.append(action_code)
    
      actions_processed.append(action_code)
    
    for action_code in self.action_keys_previous_state:
      self.action_keys_previous_state[action_code] = False
      
    for action_code in actions_processed:
      self.action_keys_previous_state[action_code] = True
    
    for action in actions_pressed:
      self.action_pressed(action)
  
  #----------------------------------------------------------------------------
   
  def mouse_went_over_item(self, item_coordinates):
    self.selected_item = item_coordinates

  #----------------------------------------------------------------------------
     
  ## Handles mouse button events in the menu.
     
  def mouse_button_pressed(self, button_number):
    if button_number == 0:       # left
      self.action_pressed(PlayerKeyMaps.ACTION_BOMB)
    elif button_number == 1:     # right
      self.action_pressed(PlayerKeyMaps.ACTION_SPECIAL)
    elif button_number == 3:     # up
      self.scroll(True)
    elif button_number == 4:     # down
      self.scroll(False)

  #----------------------------------------------------------------------------
    
  def scroll(self, up):
    if up:
      if self.scroll_position > 0:
        self.scroll_position -= 1
        self.action_pressed(PlayerKeyMaps.ACTION_UP)
    else:   # down
      rows = len(self.items[self.selected_item[1]])  
      maximum_row = rows - Menu.MENU_MAX_ITEMS_VISIBLE
      
      if self.scroll_position < maximum_row:
        self.scroll_position += 1
        self.action_pressed(PlayerKeyMaps.ACTION_DOWN)

  #----------------------------------------------------------------------------
    
  ## Should be called when the menu is being left.
     
  def leaving(self):
    self.menu_left = True
    self.confirm_prompt_result = None
    self.sound_player.play_sound_event(SoundPlayer.SOUND_EVENT_CONFIRM)

  #----------------------------------------------------------------------------
     
  ## Prompts confirmation of given menu item if it has been selected.
     
  def prompt_if_needed(self, menu_item_coordinates):
    if self.state == Menu.MENU_STATE_CONFIRM and (self.confirm_prompt_result == None or self.confirm_prompt_result == False) and self.selected_item == menu_item_coordinates:
      self.prompt_action_confirm()

  #----------------------------------------------------------------------------
     
  ## Is called once for every action key press (not each frame, which is
  #  not good for menus). This can be overridden.
  
  def action_pressed(self, action):
    old_selected_item = self.selected_item
    
    if self.state == Menu.MENU_STATE_CONFIRM_PROMPT:
      if action == PlayerKeyMaps.ACTION_BOMB or action == PlayerKeyMaps.ACTION_BOMB_DOUBLE:
        self.confirm_prompt_result = True
        self.state = Menu.MENU_STATE_CONFIRM
      else:
        self.confirm_prompt_result = False
        self.state = Menu.MENU_STATE_SELECTING
    else:
      if action == PlayerKeyMaps.ACTION_UP:
        self.selected_item = (max(0,self.selected_item[0] - 1),self.selected_item[1])
      elif action == PlayerKeyMaps.ACTION_DOWN:
        self.selected_item = (min(len(self.items[self.selected_item[1]]) - 1,self.selected_item[0] + 1),self.selected_item[1])
      elif action == PlayerKeyMaps.ACTION_LEFT:
        new_column = max(0,self.selected_item[1] - 1)
        self.selected_item = (min(len(self.items[new_column]) - 1,self.selected_item[0]),new_column)
      elif action == PlayerKeyMaps.ACTION_RIGHT:
        new_column = min(len(self.items) - 1,self.selected_item[1] + 1)
        self.selected_item = (min(len(self.items[new_column]) - 1,self.selected_item[0]),new_column)
      elif action == PlayerKeyMaps.ACTION_BOMB or action == PlayerKeyMaps.ACTION_BOMB_DOUBLE:
        self.state = Menu.MENU_STATE_CONFIRM
      elif action == PlayerKeyMaps.ACTION_SPECIAL:
        self.state = Menu.MENU_STATE_CANCEL
      
    if self.selected_item[0] >= self.scroll_position + Menu.MENU_MAX_ITEMS_VISIBLE:
      self.scroll_position += 1
    elif self.selected_item[0] < self.scroll_position:
      self.scroll_position -= 1
      
    if self.selected_item != old_selected_item:
      self.sound_player.play_sound_event(SoundPlayer.SOUND_EVENT_CLICK)
    
#==============================================================================

class MainMenu(Menu):

  #----------------------------------------------------------------------------

  def __init__(self, sound_player):
    super(MainMenu,self).__init__(sound_player)
    
    self.items = [(
      "let's play!",
      "tweak some stuff",
      "how to play",
      "what's this about",
      "run away!")]

  #----------------------------------------------------------------------------
    
  def action_pressed(self, action):
    super(MainMenu,self).action_pressed(action)
    self.prompt_if_needed((4,0))

#==============================================================================

class ResultMenu(Menu):

  #----------------------------------------------------------------------------

  def __init__(self, sound_player):
    super(ResultMenu,self).__init__(sound_player)
    
    self.items = [["I get it"]]

  #----------------------------------------------------------------------------
    
  def set_results(self, players):
    win_maximum = 0
    winner_team_numbers = []
    
    for player in players:
      if player.get_wins() > win_maximum:
        winner_team_numbers = [player.get_team_number()]
        win_maximum = player.get_wins()        
      elif player.get_wins() == win_maximum and player.get_team_number() not in winner_team_numbers:
        winner_team_numbers.append(player.get_team_number())
    
    separator = "__________________________________________________"
    
    if len(winner_team_numbers) == 1:
      announcement_text = "Winner team is " + Renderer.colored_color_name(winner_team_numbers[0]) + "!"
    else:
      announcement_text = "Winners teams are: "
      
      first = True
      
      for winner_number in winner_team_numbers:
        if first:
          first = False
        else:
          announcement_text += ", "
          
        announcement_text += Renderer.colored_color_name(winner_number)
    
      announcement_text += "!"
    
    self.text = announcement_text + "\n" + separator + "\n"
    
    player_number = 0
    row = 0
    column = 0
    
    # decide how many columns for different numbers of players will the table have
    columns_by_player_count = (1,2,3,2,3,3,4,4,3,5)
    table_columns = columns_by_player_count[len(players) - 1]
    
    while player_number < len(players):
      player = players[player_number]
      
      self.text += (
        Renderer.colored_color_name(player.get_number()) + " (" +
        Renderer.colored_text(player.get_team_number(),str(player.get_team_number() + 1)) + "): " +
        str(player.get_kills()) + "/" + str(player.get_wins())
        )
      
      column += 1
      
      if column >= table_columns:
        column = 0
        row += 1
        self.text += "\n"
      else:
        self.text += "     "
      
      player_number += 1
    
    self.text += "\n" + separator

#==============================================================================
    
class PlayMenu(Menu):

  #----------------------------------------------------------------------------

  def __init__(self,sound_player):
    super(PlayMenu,self).__init__(sound_player)
    self.items = [("resume","restart game","to main menu")]

  #----------------------------------------------------------------------------

  def action_pressed(self, action):
    super(PlayMenu,self).action_pressed(action)
    self.prompt_if_needed((1,0))
    self.prompt_if_needed((2,0))

#==============================================================================
      
class SettingsMenu(Menu):
  #----------------------------------------------------------------------------
  
  def __init__(self, sound_player, settings, game):
    super(SettingsMenu,self).__init__(sound_player)
    self.settings = settings
    self.game = game
    self.update_items()  

  #----------------------------------------------------------------------------
    
  def update_items(self):
    self.items = [(
      "sound volume: " + (MENU_COLOR_ON if self.settings.sound_is_on() else MENU_COLOR_OFF) + str(int(self.settings.sound_volume * 10) * 10) + " %",
      "music volume: " + (MENU_COLOR_ON if self.settings.music_is_on() > 0.0 else MENU_COLOR_OFF) + str(int(self.settings.music_volume * 10) * 10) + " %",
      "screen resolution: " + str(self.settings.screen_resolution[0]) + " x " + str(self.settings.screen_resolution[1]),
      "fullscreen: " + bool_to_on_off(self.settings.fullscreen),
      "allow control by mouse: " + bool_to_on_off(self.settings.control_by_mouse),
      "configure controls",
      "complete reset",
      "back"
      )]    

  #----------------------------------------------------------------------------

  ## Changes one of the volume settings by delta, clamped to the 0.0 - 1.0 range.

  def __change_volume(self, setting_name, delta):
    new_volume = getattr(self.settings,setting_name) + delta
    setattr(self.settings,setting_name,min(1.0,max(0.0,new_volume)))

  #----------------------------------------------------------------------------

  ## Moves the screen resolution selection by step positions, wrapping around.

  def __cycle_resolution(self, step):
    resolutions = Settings.POSSIBLE_SCREEN_RESOLUTIONS
    self.settings.screen_resolution = resolutions[(self.settings.current_resolution_index() + step) % len(resolutions)]

  #----------------------------------------------------------------------------
    
  def action_pressed(self, action):
    super(SettingsMenu,self).action_pressed(action)

    self.prompt_if_needed((6,0))
    
    mouse_control_selected = False
    fullscreen_selected = False
    apply_changed_settings = None      ##< apply_* method matching the changed setting, None if nothing changed
    
    if self.state == Menu.MENU_STATE_SELECTING:
      if action in (PlayerKeyMaps.ACTION_RIGHT,PlayerKeyMaps.ACTION_LEFT):
        direction = 1 if action == PlayerKeyMaps.ACTION_RIGHT else -1

        if self.selected_item == (0,0):
          self.__change_volume("sound_volume",direction * 0.1)
          apply_changed_settings = self.game.apply_sound_settings
        elif self.selected_item == (1,0):
          self.__change_volume("music_volume",direction * 0.1)
          apply_changed_settings = self.game.apply_sound_settings
        elif self.selected_item == (2,0):
          self.__cycle_resolution(direction)
          apply_changed_settings = self.game.apply_screen_settings
    elif self.state == Menu.MENU_STATE_CONFIRM:
      if self.selected_item == (6,0):
        
        debug_log("resetting settings")
        
        self.settings.reset()
        self.game.save_settings()
        self.game.apply_sound_settings()
        self.game.apply_screen_settings()
        self.game.apply_other_settings()
        self.confirm_prompt_result = None
        self.state = Menu.MENU_STATE_SELECTING    
      elif self.selected_item == (3,0):
        fullscreen_selected = True
        self.state = Menu.MENU_STATE_SELECTING  
      elif self.selected_item == (4,0):
        mouse_control_selected = True
        self.state = Menu.MENU_STATE_SELECTING  
      elif self.selected_item != (7,0) and self.selected_item != (5,0):
        self.state = Menu.MENU_STATE_SELECTING  
      
    if mouse_control_selected:
      self.settings.control_by_mouse = not self.settings.control_by_mouse
      apply_changed_settings = self.game.apply_other_settings
      self.state = Menu.MENU_STATE_SELECTING
      
    if fullscreen_selected:
      self.settings.fullscreen = not self.settings.fullscreen
      apply_changed_settings = self.game.apply_screen_settings
      self.state = Menu.MENU_STATE_SELECTING

    if apply_changed_settings != None:
      apply_changed_settings()
      self.game.save_settings()

    self.update_items()

#==============================================================================
          
class ControlsMenu(Menu):

  #----------------------------------------------------------------------------

  ## Keys that only toggle a state and must not be captured as a key mapping.
  
  NON_BINDABLE_KEYS = (pygame.K_NUMLOCKCLEAR,pygame.K_CAPSLOCK,pygame.K_SCROLLLOCK,pygame.K_MODE)

  #----------------------------------------------------------------------------

  def __init__(self, sound_player, player_key_maps, game):
    super(ControlsMenu,self).__init__(sound_player)
    self.player_key_maps = player_key_maps
    self.game = game
    self.waiting_for_key = None     # if not None, this contains a tuple (player number, action) of action that is currently being remapped
    self.wait_for_release = False   # used to wait for keys release before new key map is captured

    self.update_items()

  #----------------------------------------------------------------------------

  def color_key_string(self, key_string):
    return "^#38A8F2" + key_string if key_string != "none" else "^#E83535" + key_string

  #----------------------------------------------------------------------------
    
  def update_items(self):
    self.items = [["go back"]]
    
    prompt_string = "press some key"
    
    for i in range(Game.NUMBER_OF_CONTROLLED_PLAYERS):
      player_string = "p " + str(i + 1)
      
      player_maps = self.player_key_maps.get_players_key_mapping(i)

      for action in player_maps:
        item_string = player_string + " " + PlayerKeyMaps.ACTION_NAMES[action] + ": "
        
        if self.waiting_for_key == (i,action):
          item_string += prompt_string
        else:
          item_string += self.color_key_string(PlayerKeyMaps.key_to_string(player_maps[action]))
        
        self.items[0] += [item_string]
      
    # add menu item
    item_string = "open menu: "
    
    if self.waiting_for_key != None and self.waiting_for_key[1] == PlayerKeyMaps.ACTION_MENU:
      item_string += prompt_string
    else:
      item_string += self.color_key_string(PlayerKeyMaps.key_to_string(self.player_key_maps.get_menu_key_map()))
      
    self.items[0] += [item_string]

  #----------------------------------------------------------------------------

  ## This should be called periodically when the menu is active. It will
  #  take care of catching pressed keys if waiting for key remap.

  def update(self, player_key_maps):
    if self.waiting_for_key != None:
      keys_pressed = pygame.key.get_pressed()   # must not be turned into a plain list, it is indexed by scancode underneath
      
      key_pressed = None
      
      mouse_actions = player_key_maps.get_current_mouse_control_states()     
      
      if len(mouse_actions) > 0:
        key_pressed = mouse_actions[0]
        
      for key_code in all_pygame_key_codes():      # find pressed key
        if not (key_code in ControlsMenu.NON_BINDABLE_KEYS) and keys_pressed[key_code]:
          key_pressed = key_code
          break
        
      if self.wait_for_release:
        if key_pressed == None:
          self.wait_for_release = False
      else:
         if key_pressed != None:
           
           debug_log("new key mapping")
           
           self.player_key_maps.set_one_key_map(key_pressed,self.waiting_for_key[0],self.waiting_for_key[1])
           self.waiting_for_key = None
           self.state = Menu.MENU_STATE_SELECTING
           self.game.save_settings()
           
           for item in self.action_keys_previous_state:
             self.action_keys_previous_state[item] = True
    
    self.update_items()

  #----------------------------------------------------------------------------

  def action_pressed(self, action):
    super(ControlsMenu,self).action_pressed(action)
    
    if self.waiting_for_key != None:
      self.waiting_for_key = None
      self.state = Menu.MENU_STATE_SELECTING
    elif action == PlayerKeyMaps.ACTION_BOMB and self.selected_item[0] > 0:
      # new key map will be captured
      helper_index = self.selected_item[0] - 1
      
      if helper_index == Game.NUMBER_OF_CONTROLLED_PLAYERS * 6:   # 6 controls for each player, then menu item follows
        self.waiting_for_key = (-1,PlayerKeyMaps.ACTION_MENU)
      else:
        action_index = helper_index % 6
        
        helper_array = (PlayerKeyMaps.ACTION_UP,PlayerKeyMaps.ACTION_RIGHT,PlayerKeyMaps.ACTION_DOWN,PlayerKeyMaps.ACTION_LEFT,PlayerKeyMaps.ACTION_BOMB,PlayerKeyMaps.ACTION_SPECIAL)
        helper_action = helper_array[action_index]
        
        self.waiting_for_key = (helper_index // 6,helper_action)
      
      self.wait_for_release = True
      
      self.state = Menu.MENU_STATE_SELECTING
      
    self.update_items()

#==============================================================================
        
class TutorialMenu(Menu):

  #----------------------------------------------------------------------------

  PAGE_CONTROLS = 0
  PAGE_POWERUPS = 1
  PAGE_CURSES = 2

  ## Player actions listed in the tutorial, in the order they are shown, along
  #  with the description of what each of them does.

  TUTORIAL_ACTIONS = (
    (PlayerKeyMaps.ACTION_UP,"move up"),
    (PlayerKeyMaps.ACTION_LEFT,"move left"),
    (PlayerKeyMaps.ACTION_DOWN,"move down"),
    (PlayerKeyMaps.ACTION_RIGHT,"move right"),
    (PlayerKeyMaps.ACTION_BOMB,"put a bomb"),
    (PlayerKeyMaps.ACTION_SPECIAL,"special action"))

  ## Detailed reference for all collectible power-ups: (item_code, name, duration_badge, detailed_description).
  POWERUP_GUIDE = (
    (
      GameMap.ITEM_BOMB,
      "Extra Bomb",
      "Round Stat (Stacks)",
      "Increases how many bombs you can have placed at the same time by +1 (starts at 1). Capacity returns as each bomb explodes."
    ),
    (
      GameMap.ITEM_FLAME,
      "Flame Up",
      "Round Stat (Stacks)",
      "Extends your bomb explosion range by +1 tile in all 4 directions. Flames stop at solid walls and destroy the first block hit."
    ),
    (
      GameMap.ITEM_SUPERFLAME,
      "Super Flame",
      "Round Stat (Max)",
      "Maximizes explosion range across the entire arena (15 tiles) in all 4 directions, overriding normal Flame Up stacks."
    ),
    (
      GameMap.ITEM_SPEEDUP,
      "Speed Up",
      "Round Stat (Max 10)",
      "Increases walking speed by +1 tile/s per pickup (from 3 up to 10 tiles/s) to outrun blasts and dodge rolling bombs."
    ),
    (
      GameMap.ITEM_SHOE,
      "Kicking Shoe",
      "Round Ability (Passive)",
      "Walk directly into a stationary bomb to kick it sliding across the floor until it hits a wall, block, teleport, or player."
    ),
    (
      GameMap.ITEM_BOXING_GLOVE,
      "Boxing Glove",
      "Round Ability ([Special])",
      "Hold [Special] while walking into a bomb in front of you to punch it flying 3 tiles through the air over obstacles."
    ),
    (
      GameMap.ITEM_THROWING_GLOVE,
      "Throwing Glove",
      "Round Ability ([2x Bomb])",
      "Double-tap [Bomb] while standing on a bomb to throw it 3 tiles ahead (wraps across map borders and skips blocked tiles)."
    ),
    (
      GameMap.ITEM_MULTIBOMB,
      "Multibomb",
      "Round Ability ([2x Bomb])",
      "Double-tap [Bomb] to lay a line of your remaining bombs straight ahead. (Throwing Glove takes priority if both are held.)"
    ),
    (
      GameMap.ITEM_SPRING,
      "Bomb Spring",
      "Round Ability (Passive)",
      "Equips all your bombs with springs so kicked/rolling bombs bounce back in the opposite direction when hitting obstacles."
    ),
    (
      GameMap.ITEM_DETONATOR,
      "Remote Detonator",
      "Temporary (3 Bombs / 20s)",
      "Arms your next 3 bombs with a 20s remote receiver. Press [Special] anytime to detonate armed bombs (auto-explodes after 20s)."
    ),
    (
      GameMap.ITEM_RANDOM,
      "Random Item (?)",
      "Instant Mystery",
      "Immediately grants one random pickup when collected - can award any positive power-up above or trigger a Skull Curse!"
    )
  )

  ## Ordered list of all 8 temporary skull curses shown on the Curses guide tab.
  CURSE_ORDER = (
    Player.DISEASE_DIARRHEA,
    Player.DISEASE_SLOW,
    Player.DISEASE_REVERSE_CONTROLS,
    Player.DISEASE_SHORT_FLAME,
    Player.DISEASE_FAST_BOMB,
    Player.DISEASE_NO_BOMB,
    Player.DISEASE_EARTHQUAKE,
    Player.DISEASE_SWITCH_PLAYERS
  )

  ## One color per player column, so that the columns can be told apart.

  PLAYER_COLORS = ("^#38A8F2","^#4EF259","^#F2E34E","^#F25E9C")

  LABEL_COLOR = "^#FFFFFF"

  #----------------------------------------------------------------------------

  def __init__(self,sound_player,player_key_maps):
    super(TutorialMenu,self).__init__(sound_player)
    self.player_key_maps = player_key_maps
    self.text_as_table = True
    self.current_page = TutorialMenu.PAGE_CONTROLS
    self.items = [["controls"],["power-ups"],["skull curses"],["back to menu"]]
    self.selected_item = (0,0)
    self.update_text()

  #----------------------------------------------------------------------------

  def get_current_page(self):
    return self.current_page

  #----------------------------------------------------------------------------

  def set_current_page(self, page_index):
    self.current_page = max(0,min(2,page_index))
    self.update_text()

  #----------------------------------------------------------------------------

  def mouse_went_over_item(self, item_coordinates):
    super(TutorialMenu,self).mouse_went_over_item(item_coordinates)
    if self.selected_item[1] in (TutorialMenu.PAGE_CONTROLS,TutorialMenu.PAGE_POWERUPS,TutorialMenu.PAGE_CURSES):
      self.current_page = self.selected_item[1]

  #----------------------------------------------------------------------------

  def action_pressed(self, action):
    super(TutorialMenu,self).action_pressed(action)

    if self.selected_item[1] in (TutorialMenu.PAGE_CONTROLS,TutorialMenu.PAGE_POWERUPS,TutorialMenu.PAGE_CURSES):
      self.current_page = self.selected_item[1]

    # Confirming one of the 3 guide tabs keeps the tutorial open on that tab;
    # confirming "back to menu" (column 3) or pressing Special exits to main menu.
    if self.state == Menu.MENU_STATE_CONFIRM and self.selected_item[1] != 3:
      self.state = Menu.MENU_STATE_SELECTING

  #----------------------------------------------------------------------------

  def leaving(self):
    super(TutorialMenu,self).leaving()
    self.selected_item = (0,0)
    self.current_page = TutorialMenu.PAGE_CONTROLS

  #----------------------------------------------------------------------------

  ## Draws a key as a key cap, e.g. "[ W ]". Mouse controls, which are named
  #  "m up", "m L" and so on, get spelled out so that they can be told apart.

  @staticmethod
  def key_symbol(key):
    key_string = PlayerKeyMaps.key_to_string(key)

    if key_string.startswith("m "):
      key_string = "mouse " + key_string[2:]

    return "[ " + key_string.upper() + " ]"

  #----------------------------------------------------------------------------

  ## Builds the table header, one column per player.

  def header_line(self):
    result = TutorialMenu.LABEL_COLOR + "what it does"

    for i in range(Game.NUMBER_OF_CONTROLLED_PLAYERS):
      result += "\t" + TutorialMenu.PLAYER_COLORS[i] + "player " + str(i + 1)

    return result

  #----------------------------------------------------------------------------

  ## Builds one table row: an action and the key each player presses for it.

  def action_line(self, action, action_description):
    result = TutorialMenu.LABEL_COLOR + action_description

    for i in range(Game.NUMBER_OF_CONTROLLED_PLAYERS):
      player_maps = self.player_key_maps.get_players_key_mapping(i)
      result += "\t" + TutorialMenu.PLAYER_COLORS[i] + TutorialMenu.key_symbol(player_maps[action])

    return result

  #----------------------------------------------------------------------------

  ## Refreshes the text so that it always shows the current key mapping and full effects reference.

  def update_text(self):
    lines = [TutorialMenu.LABEL_COLOR + "up to 4 players on the same keyboard, each one with its own keys",
             self.header_line()]

    for action, action_description in TutorialMenu.TUTORIAL_ACTIONS:
      lines.append(self.action_line(action,action_description))

    lines.append("")
    lines.append(TutorialMenu.LABEL_COLOR + "special = detonate or punch a bomb   |   2x bomb = throw or multibomb" +
                 "   |   menu " + TutorialMenu.key_symbol(self.player_key_maps.get_menu_key_map()))
    lines.append("")
    lines.append("POWER-UPS:")
    for item_code, name, badge, desc in TutorialMenu.POWERUP_GUIDE:
      lines.append(name + " [" + badge + "]: " + desc)

    lines.append("")
    lines.append("SKULL CURSES (TEMPORARY EFFECTS):")
    for disease_code in TutorialMenu.CURSE_ORDER:
      info = Player.DISEASE_INFO[disease_code]
      lines.append(info[0] + " [" + info[3] + "]: " + info[4])

    self.text = "\n".join(lines)

#==============================================================================
        
class AboutMenu(Menu):

  #----------------------------------------------------------------------------

  def __init__(self,sound_player):
    super(AboutMenu,self).__init__(sound_player) 
    self.text = ("^#2E44BFBombman^#FFFFFF - free Bomberman clone, ^#4EF259version " + Game.VERSION_STR + "\n"
                 "Miloslav \"tastyfish\" Ciz, 2016\n\n"
                 "This game is free software, published under CC0 1.0.\n")
    self.items = [["ok, nice, back"]]

#==============================================================================
    
class MapSelectMenu(Menu):

  #----------------------------------------------------------------------------

  def __init__(self,sound_player):
    super(MapSelectMenu,self).__init__(sound_player)
    self.text = "Now select a map."
    self.map_filenames = []
    self.random_map_bag = []
    self.update_items()

  #----------------------------------------------------------------------------
    
  def update_items(self):
    self.map_filenames = sorted([filename for filename in os.listdir(Game.MAP_PATH) if os.path.isfile(os.path.join(Game.MAP_PATH,filename))])
    self.random_map_bag = []

    special_color = (100,100,255)

    self.items = [["^" + Renderer.rgb_to_html_notation(special_color) + "pick random","^" + Renderer.rgb_to_html_notation(special_color) + "each game random"]]

    for filename in self.map_filenames:
      self.items[0].append(filename)

  #----------------------------------------------------------------------------
    
  def random_was_selected(self):
    return self.selected_item[0] == 1

  #----------------------------------------------------------------------------
    
  def show_map_preview(self):
    return self.selected_item[0] != 0 and self.selected_item[0] != 1

  #----------------------------------------------------------------------------
    
  def get_random_map_name(self, previous_map_name=None):
    if not self.map_filenames:
      return None

    refill = max(1, len(self.map_filenames) // 2)

    if len(self.random_map_bag) <= refill:
      self.random_map_bag = list(self.map_filenames)
      random.shuffle(self.random_map_bag)

      if len(self.random_map_bag) > 1 and self.random_map_bag[-1] == previous_map_name:
        self.random_map_bag[-1], self.random_map_bag[0] = self.random_map_bag[0], self.random_map_bag[-1]

    if not self.random_map_bag:
      return None

    return self.random_map_bag.pop()

  #----------------------------------------------------------------------------
    
  def get_selected_map_name(self):
    if self.selected_item[0] == 0:  # pick random
      return self.get_random_map_name()

    try:
      index = self.selected_item[0] - 2

      if index < 0:
        return ""

      return self.map_filenames[index]
    except IndexError:
      return ""

#==============================================================================
    
class PlaySetupMenu(Menu):

  #----------------------------------------------------------------------------

  def __init__(self, sound_player, play_setup):
    super(PlaySetupMenu,self).__init__(sound_player)
    self.selected_item = (0,1)
    self.play_setup = play_setup
    self.update_items()

  #----------------------------------------------------------------------------
    
  def update_items(self):
    time_limit = self.play_setup.get_time_limit()
    time_limit_text = "%d:%02d" % (time_limit // 60,time_limit % 60) if time_limit > 0 else "off"

    self.items = [[],[],["games: " + str(self.play_setup.get_number_of_games())],["time: " + time_limit_text]]
    
    dark_grey = (50,50,50)
      
    self.items[0].append("back")
    self.items[1].append("next")
         
    for i in range(10):
      slot_color = Renderer.COLOR_RGB_VALUES[i] if i != Game.COLOR_BLACK else dark_grey  # black with black border not visible, use dark grey
      
      self.items[0].append(Renderer.colored_text(i,str(i + 1)) + ": ")
      
      slot = self.play_setup.get_slots()[i]
      
      if slot == None:
        self.items[0][-1] += "-"
        self.items[1].append("-")
      else:
        team_color = Renderer.COLOR_RGB_VALUES[slot[1]] if slot[1] != Game.COLOR_BLACK else dark_grey
        self.items[0][-1] += ("player " + str(slot[0] + 1)) if slot[0] >= 0 else "AI"
        self.items[1].append(Renderer.colored_text(slot[1],str(slot[1] + 1)))    # team number

  #----------------------------------------------------------------------------
 
  def action_pressed(self, action):
    super(PlaySetupMenu,self).action_pressed(action)
    
    if action == PlayerKeyMaps.ACTION_UP:
      if self.selected_item == (0,2):
        self.play_setup.increase_number_of_games()  
        self.state = Menu.MENU_STATE_SELECTING
      elif self.selected_item == (0,3):
        self.play_setup.increase_time_limit()
        self.state = Menu.MENU_STATE_SELECTING
    elif action == PlayerKeyMaps.ACTION_DOWN:
      if self.selected_item == (0,2):
        self.play_setup.decrease_number_of_games()
        self.state = Menu.MENU_STATE_SELECTING
      elif self.selected_item == (0,3):
        self.play_setup.decrease_time_limit()
        self.state = Menu.MENU_STATE_SELECTING
    elif self.state == Menu.MENU_STATE_CONFIRM:  
      if self.selected_item == (0,2):
        self.play_setup.increase_number_of_games()
        self.state = Menu.MENU_STATE_SELECTING
      elif self.selected_item == (0,3):
        self.play_setup.increase_time_limit()
        self.state = Menu.MENU_STATE_SELECTING
    
      if self.selected_item[0] > 0:  # override behaviour for confirm button
        slots = self.play_setup.get_slots()
        slot = slots[self.selected_item[0] - 1]
      
        if self.selected_item[1] == 0:
          # changing players
        
          if slot == None:
            new_value = -1
          else:
            new_value = slot[0] + 1
          
          slots[self.selected_item[0] - 1] = (new_value,slot[1] if slot != None else self.selected_item[0] - 1) if new_value <= 3 else None  
        else:
          # changing teams
        
          if slot != None:
            slots[self.selected_item[0] - 1] = (slot[0],(slot[1] + 1) % 10)
      
        self.state = Menu.MENU_STATE_SELECTING
      
    self.update_items()
 
#==============================================================================
      
class Renderer(object):
  COLOR_RGB_VALUES = [
    (210,210,210),           # white
    (10,10,10),              # black
    (255,0,0),               # red
    (0,0,255),               # blue
    (0,255,0),               # green
    (52,237,250),            # cyan
    (255,255,69),            # yellow
    (255,192,74),            # orange
    (168,127,56),            # brown
    (209,117,206)            # purple
    ]
    
  MAP_TILE_WIDTH = 50              ##< tile width in pixels
  MAP_TILE_HEIGHT = 45             ##< tile height in pixels
  MAP_TILE_HALF_WIDTH = MAP_TILE_WIDTH // 2
  MAP_TILE_HALF_HEIGHT = MAP_TILE_HEIGHT // 2

  PLAYER_SPRITE_CENTER = (30,80)   ##< player's feet (not geometrical) center of the sprite in pixels
  BOMB_SPRITE_CENTER = (22,33)
  SHADOW_SPRITE_CENTER = (25,22)

  MAP_BORDER_WIDTH = 37
  
  ANIMATION_EVENT_EXPLOSION = 0
  ANIMATION_EVENT_RIP = 1
  ANIMATION_EVENT_SKELETION = 2
  ANIMATION_EVENT_DISEASE_CLOUD = 3
  ANIMATION_EVENT_DIE = 4
  
  FONT_SMALL_SIZE = 12
  FONT_NORMAL_SIZE = 25
  FONT_HUD_HEADER_SIZE = 14
  FONT_HUD_TITLE_SIZE = 13
  FONT_HUD_DESC_SIZE = 11
  FONT_GUIDE_HEADER_SIZE = 18
  FONT_GUIDE_CARD_TITLE_SIZE = 15
  FONT_GUIDE_BODY_SIZE = 12
  MENU_LINE_SPACING = 10
  MENU_COLUMN_SPACING = 20                ##< horizontal gap between the columns of a table text
  MENU_FONT_COLOR = (255,255,255)

  HUD_SIDEBAR_MIN_SCREEN_WIDTH = 1120
  HUD_SIDEBAR_WIDTH = 276
  HUD_SIDEBAR_GAP = 12
  HUD_TOPBAR_HEIGHT_COMPACT = 70
  HUD_TOPBAR_HEIGHT_TALL = 82
  
  SCROLLBAR_RELATIVE_POSITION = (-200,-50)
  SCROLLBAR_HEIGHT = 300
  
  MENU_DESCRIPTION_Y_OFFSET = -80

  #----------------------------------------------------------------------------

  def __init__(self):
    self.update_screen_info()

    self.environment_images = {}
    
    self.preview_map_name = ""
    self.preview_map_image = None

    font_path = os.path.join(Game.RESOURCE_PATH,"LibertySans.ttf")
    self.font_small = pygame.font.Font(font_path,Renderer.FONT_SMALL_SIZE)
    self.font_normal = pygame.font.Font(font_path,Renderer.FONT_NORMAL_SIZE)
    self.font_hud_header = pygame.font.Font(font_path,Renderer.FONT_HUD_HEADER_SIZE)
    self.font_hud_title = pygame.font.Font(font_path,Renderer.FONT_HUD_TITLE_SIZE)
    self.font_hud_desc = pygame.font.Font(font_path,Renderer.FONT_HUD_DESC_SIZE)
    self.font_guide_header = pygame.font.Font(font_path,Renderer.FONT_GUIDE_HEADER_SIZE)
    self.font_guide_card_title = pygame.font.Font(font_path,Renderer.FONT_GUIDE_CARD_TITLE_SIZE)
    self.font_guide_body = pygame.font.Font(font_path,Renderer.FONT_GUIDE_BODY_SIZE)
    self.hud_text_cache = {}

    self.previous_mouse_coordinates = (-1,-1)

    pygame.mouse.set_visible(False)    # hide mouse cursor

    environment_names = ["env1","env2","env3","env4","env5","env6","env7"]

    for environment_name in environment_names:
      filename_floor = os.path.join(Game.RESOURCE_PATH,"tile_" + environment_name + "_floor.png")
      filename_block = os.path.join(Game.RESOURCE_PATH,"tile_" + environment_name + "_block.png")
      filename_wall = os.path.join(Game.RESOURCE_PATH,"tile_" + environment_name + "_wall.png")

      self.environment_images[environment_name] = (pygame.image.load(filename_floor),pygame.image.load(filename_block),pygame.image.load(filename_wall))

    self.prerendered_map = None     # keeps a reference to a map for which some parts have been prerendered
    self.prerendered_map_background = pygame.Surface((GameMap.MAP_WIDTH * Renderer.MAP_TILE_WIDTH + 2 * Renderer.MAP_BORDER_WIDTH,GameMap.MAP_HEIGHT * Renderer.MAP_TILE_HEIGHT + 2 * Renderer.MAP_BORDER_WIDTH))

    self.player_images = []         ##< player images in format [color index]["sprite name"] and [color index]["sprite name"][frame]

    for i in range(10):
      self.player_images.append({})
      
      for helper_string in ["up","right","down","left"]:
        self.player_images[-1][helper_string] =  self.color_surface(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"player_" + helper_string + ".png")),i)
        
        string_index = "walk " + helper_string
      
        self.player_images[-1][string_index] = []
        self.player_images[-1][string_index].append(self.color_surface(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"player_" + helper_string + "_walk1.png")),i))
        
        if helper_string == "up" or helper_string == "down":
          self.player_images[-1][string_index].append(self.color_surface(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"player_" + helper_string + "_walk2.png")),i))
        else:
          self.player_images[-1][string_index].append(self.player_images[-1][helper_string])
        
        self.player_images[-1][string_index].append(self.color_surface(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"player_" + helper_string + "_walk3.png")),i))
        self.player_images[-1][string_index].append(self.player_images[-1][string_index][0])
        
        string_index = "box " + helper_string
        self.player_images[-1][string_index] = self.color_surface(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"player_" + helper_string + "_box.png")),i)
     
    self.bomb_images = []
    self.bomb_images.append(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"bomb1.png")))
    self.bomb_images.append(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"bomb2.png")))
    self.bomb_images.append(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"bomb3.png")))
    self.bomb_images.append(self.bomb_images[0])
     
    # load flame images
    
    self.flame_images = []
    
    for i in [1,2]:
      helper_string = "flame" + str(i)
      
      self.flame_images.append({})
      self.flame_images[-1]["all"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,helper_string + ".png"))
      self.flame_images[-1]["horizontal"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,helper_string + "_horizontal.png"))
      self.flame_images[-1]["vertical"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,helper_string + "_vertical.png"))
      self.flame_images[-1]["left"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,helper_string + "_left.png"))
      self.flame_images[-1]["right"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,helper_string + "_right.png"))
      self.flame_images[-1]["up"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,helper_string + "_up.png"))
      self.flame_images[-1]["down"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,helper_string + "_down.png"))
      
    # load item images
    
    self.item_images = {}
    
    self.item_images[GameMap.ITEM_BOMB] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_bomb.png"))
    self.item_images[GameMap.ITEM_FLAME] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_flame.png"))
    self.item_images[GameMap.ITEM_SUPERFLAME] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_superflame.png"))
    self.item_images[GameMap.ITEM_SPEEDUP] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_speedup.png"))
    self.item_images[GameMap.ITEM_DISEASE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_disease.png"))
    self.item_images[GameMap.ITEM_RANDOM] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_random.png"))
    self.item_images[GameMap.ITEM_SPRING] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_spring.png"))
    self.item_images[GameMap.ITEM_SHOE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_shoe.png"))
    self.item_images[GameMap.ITEM_MULTIBOMB] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_multibomb.png"))
    self.item_images[GameMap.ITEM_RANDOM] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_random.png"))
    self.item_images[GameMap.ITEM_BOXING_GLOVE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_boxing_glove.png"))
    self.item_images[GameMap.ITEM_DETONATOR] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_detonator.png"))
    self.item_images[GameMap.ITEM_THROWING_GLOVE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"item_throwing_glove.png"))

    self.hud_item_icons_large = {}
    self.hud_item_icons_compact = {}
    self.guide_item_icons = {}
    for item_code in self.item_images:
      raw_item_surface = self.item_images[item_code].convert_alpha() if pygame.display.get_surface() != None else self.item_images[item_code]
      self.hud_item_icons_large[item_code] = pygame.transform.smoothscale(raw_item_surface,(26,24))
      self.hud_item_icons_compact[item_code] = pygame.transform.smoothscale(raw_item_surface,(20,18))
      self.guide_item_icons[item_code] = pygame.transform.smoothscale(raw_item_surface,(38,34))
      
    # load/make gui images
    
    self.gui_images = {}
    self.gui_images["info board"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_info_board.png"))   
    self.gui_images["arrow up"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_arrow_up.png"))   
    self.gui_images["arrow down"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_arrow_down.png"))   
    self.gui_images["seeker"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_seeker.png"))
    self.gui_images["cursor"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_cursor.png"))   
    self.gui_images["prompt"] = self.render_text(self.font_normal,"You sure?",(255,255,255))
    self.gui_images["version"] = self.render_text(self.font_small,"v " + Game.VERSION_STR,(0,100,0))
    
    self.player_info_board_images = [None for i in range(10)]  # up to date infoboard image for each player

    self.gui_images["out"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_out.png"))   
     
    self.gui_images["countdown"] = {}
    
    self.gui_images["countdown"][1] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_countdown_1.png"))
    self.gui_images["countdown"][2] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_countdown_2.png"))
    self.gui_images["countdown"][3] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_countdown_3.png"))
    
    self.menu_background_image = None  ##< only loaded when in menu
    self.menu_item_images = None       ##< images of menu items, only loaded when in menu
 
    # load other images
    
    self.other_images = {}
    
    self.other_images["shadow"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_shadow.png"))
    self.other_images["spring"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_spring.png"))
    self.other_images["antena"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_antena.png"))
     
    self.other_images["disease"] = []
    self.other_images["disease"].append(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_disease1.png")))
    self.other_images["disease"].append(pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_disease2.png")))    
          
    # load icon images
    
    self.icon_images = {}
    self.icon_images[GameMap.ITEM_BOMB] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_bomb.png"))
    self.icon_images[GameMap.ITEM_FLAME] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_flame.png"))
    self.icon_images[GameMap.ITEM_SPEEDUP] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_speedup.png"))
    self.icon_images[GameMap.ITEM_SHOE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_kicking_shoe.png"))
    self.icon_images[GameMap.ITEM_BOXING_GLOVE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_boxing_glove.png"))
    self.icon_images[GameMap.ITEM_THROWING_GLOVE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_throwing_glove.png"))
    self.icon_images[GameMap.ITEM_SPRING] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_spring.png"))
    self.icon_images[GameMap.ITEM_MULTIBOMB] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_multibomb.png"))
    self.icon_images[GameMap.ITEM_DISEASE] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_disease.png"))
    self.icon_images[GameMap.ITEM_DETONATOR] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_detonator.png"))
    self.icon_images["etc"] = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"icon_etc.png"))
    
    # load animations
    
    self.animations = {}
    self.animations[Renderer.ANIMATION_EVENT_EXPLOSION] = Animation(os.path.join(Game.RESOURCE_PATH,"animation_explosion"),1,10,".png",7)
    self.animations[Renderer.ANIMATION_EVENT_RIP] = Animation(os.path.join(Game.RESOURCE_PATH,"animation_rip"),1,1,".png",0.3)
    self.animations[Renderer.ANIMATION_EVENT_SKELETION] = Animation(os.path.join(Game.RESOURCE_PATH,"animation_skeleton"),1,10,".png",7)
    self.animations[Renderer.ANIMATION_EVENT_DISEASE_CLOUD] = Animation(os.path.join(Game.RESOURCE_PATH,"animation_disease"),1,6,".png",5)
    self.animations[Renderer.ANIMATION_EVENT_DIE] = Animation(os.path.join(Game.RESOURCE_PATH,"animation_die"),1,7,".png",7)

    self.party_circles = []     ##< holds info about party cheat circles, list of tuples in format (coords,radius,color,phase,speed)
    self.party_circles.append(((-180,110),40,(255,100,50),0.0,1.0))
    self.party_circles.append(((160,70),32,(100,200,150),1.4,1.5))
    self.party_circles.append(((40,-150),65,(150,100,170),2.0,0.7))
    self.party_circles.append(((-170,-92),80,(200,200,32),3.2,1.3))
    self.party_circles.append(((50,110),63,(10,180,230),0.1,1.8))
    self.party_circles.append(((205,-130),72,(180,150,190),0.5,2.0))
    
    self.party_players = []     ##< holds info about party cheat players, list of tuples in format (coords,color index,millisecond delay, rotate right)
    self.party_players.append(((-230,80),0,0,True))
    self.party_players.append(((180,10),2,220,False))
    self.party_players.append(((90,-150),4,880,True))
    self.party_players.append(((-190,-95),6,320,False))
    self.party_players.append(((-40,110),8,50,True))
    
    self.party_bombs = []       ##< holds info about party bombs, list of lists in format [x,y,increment x,increment y]
    self.party_bombs.append([10,30,1,1])
    self.party_bombs.append([700,200,1,-1])
    self.party_bombs.append([512,512,-1,1])
    self.party_bombs.append([1024,20,-1,-1])
    self.party_bombs.append([900,300,1,1])
    self.party_bombs.append([30,700,1,1])
    self.party_bombs.append([405,530,1,-1])
    self.party_bombs.append([250,130,-1,-1])

  #----------------------------------------------------------------------------

  def update_screen_info(self):
    self.screen_resolution = Renderer.get_screen_size()
    self.screen_center = (self.screen_resolution[0] // 2,self.screen_resolution[1] // 2)
    self.map_render_location = Renderer.get_map_render_position()

  #----------------------------------------------------------------------------
  
  ## Converts (r,g,b) tuple to html #rrggbb notation.

  @staticmethod
  def rgb_to_html_notation(rgb_color):
    return "#" + hex(rgb_color[0])[2:].zfill(2) + hex(rgb_color[1])[2:].zfill(2) + hex(rgb_color[2])[2:].zfill(2)

  #----------------------------------------------------------------------------
     
  @staticmethod
  def colored_text(color_index, text, end_with_white=True):
    return "^" + Renderer.rgb_to_html_notation(Renderer.lighten_color(Renderer.COLOR_RGB_VALUES[color_index],75)) + text + "^#FFFFFF"

  #----------------------------------------------------------------------------
    
  @staticmethod
  def colored_color_name(color_index, end_with_white=True):
    return Renderer.colored_text(color_index,Game.COLOR_NAMES[color_index])

  #----------------------------------------------------------------------------
  
  ## Returns colored image from another image (replaces red color with given color). This method is slow. Color is (r,g,b) tuple of 0 - 1 floats.

  def color_surface(self, surface, color_number):
    result = surface.copy()
    
    # change all red pixels to specified color
    for j in range(result.get_size()[1]):
      for i in range(result.get_size()[0]):
        pixel_color = result.get_at((i,j))
        
        if pixel_color.r == 255 and pixel_color.g == 0 and pixel_color.b == 0:
          pixel_color.r = Renderer.COLOR_RGB_VALUES[color_number][0]
          pixel_color.g = Renderer.COLOR_RGB_VALUES[color_number][1]
          pixel_color.b = Renderer.COLOR_RGB_VALUES[color_number][2]
          result.set_at((i,j),pixel_color)

    return result

  #----------------------------------------------------------------------------

  def tile_position_to_pixel_position(self, tile_position,center=(0,0)):
    return (int(float(tile_position[0]) * Renderer.MAP_TILE_WIDTH) - center[0],int(float(tile_position[1]) * Renderer.MAP_TILE_HEIGHT) - center[1])

  #----------------------------------------------------------------------------

  @staticmethod
  def get_screen_size():
    display = pygame.display.get_surface()
    
    return display.get_size() if display != None else (0,0)

  #----------------------------------------------------------------------------

  @staticmethod
  def uses_sidebar_hud(screen_size=None):
    if screen_size == None:
      screen_size = Renderer.get_screen_size()
    return screen_size[0] >= Renderer.HUD_SIDEBAR_MIN_SCREEN_WIDTH

  #----------------------------------------------------------------------------

  @staticmethod  
  def get_map_render_position(): 
    screen_size = Renderer.get_screen_size()
    if screen_size[0] <= 0 or screen_size[1] <= 0:
      return (0,0)

    map_width_px = Renderer.MAP_BORDER_WIDTH * 2 + Renderer.MAP_TILE_WIDTH * GameMap.MAP_WIDTH
    map_height_px = Renderer.MAP_BORDER_WIDTH * 2 + Renderer.MAP_TILE_HEIGHT * GameMap.MAP_HEIGHT

    if Renderer.uses_sidebar_hud(screen_size):
      total_width = map_width_px + Renderer.HUD_SIDEBAR_GAP + Renderer.HUD_SIDEBAR_WIDTH
      map_x = max(4,(screen_size[0] - total_width) // 2)
      map_y = max(8,(screen_size[1] - map_height_px - 68) // 2)
      return (map_x,map_y)

    map_x = (screen_size[0] - map_width_px) // 2
    if screen_size[1] <= 720:
      map_y = Renderer.HUD_TOPBAR_HEIGHT_COMPACT + 11
    else:
      topbar_bottom = Renderer.HUD_TOPBAR_HEIGHT_TALL + 10
      remaining_h = screen_size[1] - topbar_bottom - 80
      map_y = topbar_bottom + max(0,(remaining_h - map_height_px) // 2)

    return (map_x,map_y)  

  #----------------------------------------------------------------------------
    
  @staticmethod
  def map_position_to_pixel_position(map_position, offset = (0,0)):
    map_render_location = Renderer.get_map_render_position()
    return (map_render_location[0] + int(map_position[0] * Renderer.MAP_TILE_WIDTH) + Renderer.MAP_BORDER_WIDTH + offset[0],map_render_location[1] + int(map_position[1] * Renderer.MAP_TILE_HEIGHT) + Renderer.MAP_BORDER_WIDTH + offset[1])
    
  def set_resolution(self, new_resolution):
    self.screen_resolution = new_resolution

  #----------------------------------------------------------------------------

  @staticmethod
  def darken_color(color, by_how_may):
    r = max(color[0] - by_how_may,0)
    g = max(color[1] - by_how_may,0)
    b = max(color[2] - by_how_may,0)
    return (r,g,b)

  #----------------------------------------------------------------------------

  @staticmethod
  def lighten_color(color, by_how_may):
    r = min(color[0] + by_how_may,255)
    g = min(color[1] + by_how_may,255)
    b = min(color[2] + by_how_may,255)
    return (r,g,b)

  #----------------------------------------------------------------------------

  def __render_info_board_item_row(self, x, y, limit, item_type, player, board_image):   
    item_count = 20 if item_type == GameMap.ITEM_FLAME and player.get_item_count(GameMap.ITEM_SUPERFLAME) >= 1 else player.get_item_count(item_type)
   
    for i in range(item_count):
      if i > limit:
        break
        
      image_to_draw = self.icon_images[item_type]
        
      if i == limit and player.get_item_count(item_type) > limit + 1:
        image_to_draw = self.icon_images["etc"]
        
      board_image.blit(image_to_draw,(x,y))
      x += self.icon_images[item_type].get_size()[0]    

  #----------------------------------------------------------------------------

  ## Updates info board images in self.player_info_board_images. This should be called each frame, as
  #  rerendering is done only when needed.

  def update_info_boards(self, players):
    for i in range(10):      # for each player number
      update_needed = False
      
      if self.player_info_board_images[i] == None:
        self.player_info_board_images[i] = self.gui_images["info board"].copy()
        update_needed = True
      
      player = None
      
      for one_player in players:
        if one_player.get_number() == i:
          player = one_player
          break
      
      if player == None:
        continue
      
      if player.info_board_needs_update():
        update_needed = True
      
      if not update_needed or player == None:
        continue
      
      # rerendering needed here
      
      debug_log("updating info board " + str(i))
      
      board_image = self.player_info_board_images[i]
      
      board_image.blit(self.gui_images["info board"],(0,0))
      board_image.blit(self.font_small.render(str(player.get_kills()),True,(0,0,0)),(45,0))
      board_image.blit(self.font_small.render(str(player.get_wins()),True,(0,0,0)),(65,0))
      board_image.blit(self.font_small.render(Game.COLOR_NAMES[i],True,Renderer.darken_color(Renderer.COLOR_RGB_VALUES[i],100)),(4,2))
      
      if player.is_dead():
        board_image.blit(self.gui_images["out"],(15,34))
        continue
      
      # render items

      x = 5
      dy = 12

      self.__render_info_board_item_row(x,20,5,GameMap.ITEM_BOMB,player,board_image)
      self.__render_info_board_item_row(x,20 + dy,5,GameMap.ITEM_FLAME,player,board_image)
      self.__render_info_board_item_row(x,20 + 2 * dy,9,GameMap.ITEM_SPEEDUP,player,board_image)

      y = 20 + 3 * dy

      items_to_check = [
        GameMap.ITEM_SHOE,
        GameMap.ITEM_BOXING_GLOVE,
        GameMap.ITEM_THROWING_GLOVE,
        GameMap.ITEM_SPRING,
        GameMap.ITEM_MULTIBOMB,
        GameMap.ITEM_DETONATOR,
        GameMap.ITEM_DISEASE]
      
      for item in items_to_check:
        if item == GameMap.ITEM_DISEASE:
          should_draw_icon = player.get_disease() != Player.DISEASE_NONE
        elif item == GameMap.ITEM_DETONATOR:
          should_draw_icon = player.has_active_detonator()
        else:
          should_draw_icon = player.get_item_count(item) > 0

        if should_draw_icon:
          board_image.blit(self.icon_images[item],(x,y))
          x += self.icon_images[item].get_size()[0] + 1
 
  #----------------------------------------------------------------------------

  def process_animation_events(self, animation_event_list):
    for animation_event in animation_event_list:
      self.animations[animation_event[0]].play(animation_event[1])

  #----------------------------------------------------------------------------

  ## Renders text with outline, line breaks, formatting, etc.

  ## Renders one line of text, including the ^#rrggbb markup, into a surface.

  def render_line(self, font, line, color, outline_color):
    line_without_format = re.sub(r"\^.......","",line)     # remove all the markup in format ^#dddddd

    result = pygame.Surface(font.size(line_without_format),flags=pygame.SRCALPHA)

    x = 0
    first = True
    starts_with_format = len(line) > 0 and line[0] == "^"

    for subline in line.split("^"):
      if len(subline) == 0:
        continue

      has_format = starts_with_format if first else True
      first = False

      text_color = color

      if has_format:
        text_color = pygame.Color(subline[:7])
        subline = subline[7:]

      new_rendered_subline = font.render(subline,True,outline_color)   # create text with outline
      new_rendered_subline.blit(new_rendered_subline,(0,2))
      new_rendered_subline.blit(new_rendered_subline,(1,0))
      new_rendered_subline.blit(new_rendered_subline,(-1,0))
      new_rendered_subline.blit(font.render(subline,True,text_color),(0,1))

      result.blit(new_rendered_subline,(x,0))

      x += new_rendered_subline.get_size()[0]

    return result

  #----------------------------------------------------------------------------

  ## Splits a text into lines of cells, dropping the empty lines that surround
  #  it. Cells are separated by tabulators, a line without any tabulator is a
  #  single cell line (and is centered over the whole text when rendered).

  @staticmethod
  def split_text_cells(text_to_render, table):
    lines = [line.strip() for line in text_to_render.split("\n")]

    while len(lines) > 0 and len(lines[0]) == 0:
      lines.pop(0)

    while len(lines) > 0 and len(lines[-1]) == 0:
      lines.pop()

    return [[cell.strip() for cell in line.split("\t")] if table else [line] for line in lines]

  #----------------------------------------------------------------------------

  ## Widths of the table columns, each including the spacing that follows it.
  #  Single cell lines are not part of the column layout.

  @staticmethod
  def compute_column_widths(rendered_lines):
    result = []

    for rendered_cells in rendered_lines:
      if len(rendered_cells) < 2:
        continue

      for i in range(len(rendered_cells)):
        cell_width = rendered_cells[i].get_size()[0] + Renderer.MENU_COLUMN_SPACING

        if i < len(result):
          result[i] = max(result[i],cell_width)
        else:
          result.append(cell_width)

    return result

  #----------------------------------------------------------------------------

  ## Renders a multiline text into a surface. Empty lines are kept as vertical
  #  spacing. With table set to True the lines are split into columns by the
  #  tabulator character and the columns are aligned with each other.

  def render_text(self, font, text_to_render, color, outline_color = (0,0,0), center = False, table = False):
    rendered_lines = [[self.render_line(font,cell,color,outline_color) for cell in line_cells]
                      for line_cells in Renderer.split_text_cells(text_to_render,table)]

    column_widths = Renderer.compute_column_widths(rendered_lines)
    table_width = max(0,sum(column_widths) - Renderer.MENU_COLUMN_SPACING)

    width = table_width

    for rendered_cells in rendered_lines:
      if len(rendered_cells) < 2:
        width = max(width,rendered_cells[0].get_size()[0])

    y_step = font.get_height() + Renderer.MENU_LINE_SPACING
    height = max(0,len(rendered_lines) * y_step - Renderer.MENU_LINE_SPACING)

    result = pygame.Surface((width,height),flags=pygame.SRCALPHA)

    for i in range(len(rendered_lines)):
      rendered_cells = rendered_lines[i]
      y = i * y_step

      if len(rendered_cells) < 2:                  # a whole line instead of a table row
        center_line = center or table
        result.blit(rendered_cells[0],((width - rendered_cells[0].get_size()[0]) // 2 if center_line else 0,y))
        continue

      x = (width - table_width) // 2

      for j in range(len(rendered_cells)):
        result.blit(rendered_cells[j],(x,y))
        x += column_widths[j]

    return result

  #----------------------------------------------------------------------------

  ## Updates images in self.menu_item_images (only if needed).

  def update_menu_item_images(self, menu):
    if self.menu_item_images == None:
      self.menu_item_images = {}       # format: (row, column) : (item text, image)
    
    items = menu.get_items()

    item_coordinates = []
    
    for j in range(len(items)):
      for i in range(len(items[j])):
        item_coordinates.append((j,i))
    
    if len(menu.get_text()) != 0 and not isinstance(menu,TutorialMenu):
      item_coordinates.append(0)       # this is the menu description text

    for menu_coordinates in item_coordinates:
      update_needed = False
        
      if not (menu_coordinates in self.menu_item_images):
        update_needed = True
    
      if menu_coordinates == 0:
        item_text = menu.get_text()
        center_text = True
        table_text = menu.text_is_table()
      else:
        item_text = items[menu_coordinates[0]][menu_coordinates[1]]
        center_text = False
        table_text = False
      
      if not update_needed and item_text != self.menu_item_images[menu_coordinates][0]:
        update_needed = True        
          
      if update_needed:
        debug_log("updating menu item " + str(menu_coordinates))
          
        new_image = self.render_text(self.font_normal,item_text,Renderer.MENU_FONT_COLOR,center = center_text,table = table_text)
          
        # text itself
        new_image.blit(new_image,(0,1))
          
        self.menu_item_images[menu_coordinates] = (item_text,new_image)

  #----------------------------------------------------------------------------
    
  def __wrap_hud_text(self, font, text, max_width, max_lines=3):
    words = text.split(" ")
    lines = []
    current = ""

    for word in words:
      candidate = word if len(current) == 0 else (current + " " + word)
      if font.size(candidate)[0] <= max_width or len(current) == 0:
        current = candidate
      else:
        lines.append(current)
        current = word

    if len(current) > 0:
      lines.append(current)

    if len(lines) <= max_lines:
      return lines

    truncated = lines[:max_lines]
    truncated[-1] = self.__fit_hud_text(font,truncated[-1] + " " + " ".join(lines[max_lines:]),max_width)
    return truncated

  #----------------------------------------------------------------------------

  def __draw_guide_entry_card(self, surface, rect, icon_item, title, badge, description, is_curse=False):
    x, y, w, h = rect
    if is_curse:
      bg_col = (56,22,30)
      border_col = (196,74,88)
      title_col = (255,204,208)
      badge_bg = (38,12,18)
      badge_fg = (255,140,140)
      desc_col = (238,212,216)
    else:
      bg_col = (36,43,54)
      border_col = (84,132,188)
      title_col = (236,244,255)
      badge_bg = (22,28,38)
      badge_fg = (112,222,255)
      desc_col = (198,208,224)

    pygame.draw.rect(surface,bg_col,pygame.Rect(x,y,w,h),border_radius=5)
    pygame.draw.rect(surface,border_col,pygame.Rect(x,y,w,h),1,border_radius=5)

    text_x = x + 10
    icon_surf = self.guide_item_icons.get(icon_item,None) if icon_item != None else None
    if icon_surf != None:
      iw, ih = icon_surf.get_size()
      iy = y + (h - ih) // 2
      pygame.draw.rect(surface,(20,24,30),pygame.Rect(x + 7,iy - 3,iw + 6,ih + 6),border_radius=4)
      pygame.draw.rect(surface,(68,78,96),pygame.Rect(x + 7,iy - 3,iw + 6,ih + 6),1,border_radius=4)
      surface.blit(icon_surf,(x + 10,iy))
      text_x = x + iw + 20

    content_w = max(20,(x + w - 8) - text_x)

    badge_surf = self.__get_cached_hud_text(self.font_hud_desc,badge,badge_fg)
    bw, bh = badge_surf.get_size()
    b_total_w = bw + 10
    bx = x + w - 7 - b_total_w
    by = y + 5
    pygame.draw.rect(surface,badge_bg,pygame.Rect(bx,by,b_total_w,bh + 3),border_radius=3)
    surface.blit(badge_surf,(bx + 5,by + 1))

    title_max_w = max(30,content_w - b_total_w - 6)
    t_str = self.__fit_hud_text(self.font_guide_card_title,title,title_max_w)
    t_surf = self.__get_cached_hud_text(self.font_guide_card_title,t_str,title_col)
    surface.blit(t_surf,(text_x,y + 4))

    max_lines = 4 if h >= 98 else 3
    line_step = 15 if h >= 98 else 14
    wrapped = self.__wrap_hud_text(self.font_guide_body,description,content_w,max_lines=max_lines)
    dy = y + 25
    for line_str in wrapped:
      if dy + 13 > y + h - 3:
        break
      l_surf = self.__get_cached_hud_text(self.font_guide_body,line_str,desc_col)
      surface.blit(l_surf,(text_x,dy))
      dy += line_step

  #----------------------------------------------------------------------------

  def __render_tutorial_guide(self, surface, tutorial_menu):
    sw, sh = self.screen_resolution
    panel_w = min(920,sw - 20)
    panel_h = min(592,sh - 118)
    px = (sw - panel_w) // 2
    py = max(12,(sh - panel_h - 68) // 2)

    panel = pygame.Surface((panel_w,panel_h),flags=pygame.SRCALPHA)
    pygame.draw.rect(panel,(20,24,32,238),pygame.Rect(0,0,panel_w,panel_h),border_radius=8)
    pygame.draw.rect(panel,(104,118,142,255),pygame.Rect(0,0,panel_w,panel_h),1,border_radius=8)

    # Top title bar inside tutorial panel
    pygame.draw.rect(panel,(32,38,50,255),pygame.Rect(2,2,panel_w - 4,34),border_radius=6)
    page = tutorial_menu.get_current_page()
    page_titles = (
      "HOW TO PLAY  -  1 / 3 : CONTROLS & RULES",
      "HOW TO PLAY  -  2 / 3 : POWER-UPS & ITEMS",
      "HOW TO PLAY  -  3 / 3 : SKULL CURSES (TEMPORARY EFFECTS)"
    )
    hdr_surf = self.__get_cached_hud_text(self.font_guide_header,page_titles[page],(238,245,255))
    panel.blit(hdr_surf,(14,8))

    nav_hint = self.__get_cached_hud_text(self.font_hud_desc,"Use LEFT / RIGHT or Mouse to switch tabs",(156,174,200))
    panel.blit(nav_hint,(panel_w - nav_hint.get_size()[0] - 14,12))

    inner_x = 12
    inner_w = panel_w - 24

    if page == TutorialMenu.PAGE_CONTROLS:
      sub = self.__get_cached_hud_text(self.font_hud_title,"Up to 4 players can share the same PC (keyboard / mouse). Customize bindings anytime in Settings -> Configure Controls.",(192,206,226))
      panel.blit(sub,((panel_w - sub.get_size()[0]) // 2,44))

      table_y = 70
      row_h = 38
      col_w = inner_w // 5
      p_rgb = ((85,180,250),(95,242,110),(245,228,88),(245,110,168))

      # Header row
      pygame.draw.rect(panel,(36,44,58,255),pygame.Rect(inner_x,table_y,inner_w,32),border_radius=4)
      act_hdr = self.__get_cached_hud_text(self.font_guide_card_title,"ACTION",(235,242,255))
      panel.blit(act_hdr,(inner_x + 14,table_y + 7))
      for p_i in range(Game.NUMBER_OF_CONTROLLED_PLAYERS):
        p_hdr = self.__get_cached_hud_text(self.font_guide_card_title,"PLAYER " + str(p_i + 1),p_rgb[p_i])
        cx = inner_x + (p_i + 1) * col_w + (col_w - p_hdr.get_size()[0]) // 2
        panel.blit(p_hdr,(cx,table_y + 7))

      ry = table_y + 36
      rows_data = list(TutorialMenu.TUTORIAL_ACTIONS) + [("double_bomb","double-tap bomb")]
      for r_idx, (act_code, act_label) in enumerate(rows_data):
        row_bg = (28,33,44,255) if r_idx % 2 == 0 else (33,39,52,255)
        pygame.draw.rect(panel,row_bg,pygame.Rect(inner_x,ry,inner_w,row_h - 3),border_radius=3)
        lbl_surf = self.__get_cached_hud_text(self.font_hud_header,act_label.upper(),(228,236,248))
        panel.blit(lbl_surf,(inner_x + 14,ry + 9))

        for p_i in range(Game.NUMBER_OF_CONTROLLED_PLAYERS):
          p_map = tutorial_menu.player_key_maps.get_players_key_mapping(p_i)
          if act_code == "double_bomb":
            k_str = "2x " + TutorialMenu.key_symbol(p_map[PlayerKeyMaps.ACTION_BOMB])
          else:
            k_str = TutorialMenu.key_symbol(p_map[act_code])
          k_surf = self.__get_cached_hud_text(self.font_hud_header,k_str,p_rgb[p_i])
          cx = inner_x + (p_i + 1) * col_w + (col_w - k_surf.get_size()[0]) // 2
          panel.blit(k_surf,(cx,ry + 9))
        ry += row_h

      # Bottom info cards on Controls tab
      box_y = ry + 10
      box_h = max(84,panel_h - box_y - 12)
      half_w = (inner_w - 10) // 2
      menu_key_str = TutorialMenu.key_symbol(tutorial_menu.player_key_maps.get_menu_key_map())

      self.__draw_guide_entry_card(
        panel,
        (inner_x,box_y,half_w,box_h),
        GameMap.ITEM_BOMB,
        "Core Rules & Arena Hazards",
        "Pause: " + menu_key_str,
        "Blast breakable blocks to uncover items and eliminate enemy teams. Watch out for special tiles: Lava kills on contact, Teleports warp you across the map, Trampolines launch you 3 tiles away, and Arrows redirect rolling bombs!"
      )
      self.__draw_guide_entry_card(
        panel,
        (inner_x + half_w + 10,box_y,half_w,box_h),
        GameMap.ITEM_DETONATOR,
        "On-Screen Active Effects HUD",
        "Always Visible",
        "Every power-up and temporary curse you collect stays visible on your HUD with a description, key hint, and live countdown bar. Switch to the POWER-UPS and SKULL CURSES tabs below to inspect every effect in detail!"
      )

    elif page == TutorialMenu.PAGE_POWERUPS:
      banner_rect = pygame.Rect(inner_x,42,inner_w,26)
      pygame.draw.rect(panel,(30,44,62,255),banner_rect,border_radius=4)
      b_txt = self.__get_cached_hud_text(self.font_hud_title,"Destroy blocks to find Power-Ups. Upgrades last for the current round; eliminated players drop their items back onto the map after 3s.",(186,220,255))
      panel.blit(b_txt,((panel_w - b_txt.get_size()[0]) // 2,47))

      grid_y = 74
      avail_h = panel_h - grid_y - 10
      cols = 2
      rows = 6
      gap_x = 10
      gap_y = 6
      card_w = (inner_w - gap_x) // cols
      card_h = (avail_h - gap_y * (rows - 1)) // rows

      entries = list(TutorialMenu.POWERUP_GUIDE) + [(
        None,
        "Death Drop & Item Destruction",
        "Arena Rule",
        "Flames and rolling/landing bombs destroy exposed items on the floor! When a player dies, all items they carried scatter randomly across empty floor tiles 3 seconds later."
      )]

      for idx, (item_code, name, badge, desc) in enumerate(entries[:12]):
        col = idx % cols
        row = idx // cols
        cx = inner_x + col * (card_w + gap_x)
        cy = grid_y + row * (card_h + gap_y)
        self.__draw_guide_entry_card(panel,(cx,cy,card_w,card_h),item_code,name,badge,desc,is_curse=False)

    else:
      # PAGE_CURSES
      banner_rect = pygame.Rect(inner_x,42,inner_w,38)
      pygame.draw.rect(panel,(64,22,30,255),banner_rect,border_radius=4)
      pygame.draw.rect(panel,(190,70,82,255),banner_rect,1,border_radius=4)
      b1 = self.__get_cached_hud_text(self.font_hud_title,"Picking up a Skull (Disease) inflicts 1 of 8 random negative effects below!",(255,205,210))
      b2 = self.__get_cached_hud_text(self.font_hud_desc,"CONTAGION RULE: All 20-second personal curses spread on contact - touch a healthy player to infect them with your remaining curse timer!",(245,180,186))
      panel.blit(b1,((panel_w - b1.get_size()[0]) // 2,45))
      panel.blit(b2,((panel_w - b2.get_size()[0]) // 2,62))

      grid_y = 88
      avail_h = panel_h - grid_y - 10
      cols = 2
      rows = 4
      gap_x = 10
      gap_y = 8
      card_w = (inner_w - gap_x) // cols
      card_h = (avail_h - gap_y * (rows - 1)) // rows

      for idx, disease_code in enumerate(TutorialMenu.CURSE_ORDER):
        info = Player.DISEASE_INFO[disease_code]
        col = idx % cols
        row = idx // cols
        cx = inner_x + col * (card_w + gap_x)
        cy = grid_y + row * (card_h + gap_y)
        detail = info[4] + " (Map tag: " + info[1] + ")"
        self.__draw_guide_entry_card(panel,(cx,cy,card_w,card_h),GameMap.ITEM_DISEASE,info[0],info[3],detail,is_curse=True)

    surface.blit(panel,(px,py))
    return py + panel_h + 14

  #----------------------------------------------------------------------------
    
  def render_menu(self, menu_to_render, game):
    result = pygame.Surface(self.screen_resolution)
    
    if self.menu_background_image == None:
      self.menu_background_image = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"gui_menu_background.png"))

    background_position = (self.screen_center[0] - self.menu_background_image.get_size()[0] // 2,self.screen_center[1] - self.menu_background_image.get_size()[1] // 2)
      
    profiler.measure_start("menu rend. backg.")
    result.blit(self.menu_background_image,background_position)
    profiler.measure_stop("menu rend. backg.")

    profiler.measure_start("menu rend. party")
    if game.cheat_is_active(Game.CHEAT_PARTY):
      for circle_info in self.party_circles:           # draw circles
        circle_coords = (self.screen_center[0] + circle_info[0][0],self.screen_center[1] + circle_info[0][1])     
        radius_coefficient = (math.sin(pygame.time.get_ticks() * circle_info[4] / 100.0 + circle_info[3]) + 1) / 2.0
        circle_radius = int(circle_info[1] * radius_coefficient)
        pygame.draw.circle(result,circle_info[2],circle_coords,circle_radius)
    
      for player_info in self.party_players:           # draw players
        player_coords = (self.screen_center[0] + player_info[0][0],self.screen_center[1] + player_info[0][1])     
        
        player_direction = ((pygame.time.get_ticks() + player_info[2]) // 150) % 4
        
        if not player_info[3]:
          player_direction = 3 - player_direction
        
        direction_string = ("up","right","down","left")[player_direction]
        
        if (pygame.time.get_ticks() // 500) % 2 == 0:
          direction_string = "box " + direction_string
        
        result.blit(self.player_images[player_info[1]][direction_string],player_coords)
    
      for bomb_info in self.party_bombs:
        result.blit(self.bomb_images[0],(bomb_info[0],bomb_info[1]))
        bomb_info[0] += bomb_info[2]
        bomb_info[1] += bomb_info[3]
        
        if bomb_info[0] < 0:     # border collision, change direction
          bomb_info[2] = 1
        elif bomb_info[0] > self.screen_resolution[0] - 50:
          bomb_info[2] = -1
    
        if bomb_info[1] < 0:     # border collision, change direction
          bomb_info[3] = 1
        elif bomb_info[1] > self.screen_resolution[1] - 50:
          bomb_info[3] = -1
    
    profiler.measure_stop("menu rend. party")
    
    version_position = (3,1)
    
    result.blit(self.gui_images["version"],version_position)
    
    profiler.measure_start("menu rend. item update")
    self.update_menu_item_images(menu_to_render)
    
    # render menu description text
    
    is_tutorial_menu = isinstance(menu_to_render,TutorialMenu)

    if is_tutorial_menu:
      y = self.__render_tutorial_guide(result,menu_to_render)
    else:
      y = self.screen_center[1] + Renderer.MENU_DESCRIPTION_Y_OFFSET
      
      if len(menu_to_render.get_text()) != 0:
        result.blit(self.menu_item_images[0][1],(self.screen_center[0] - self.menu_item_images[0][1].get_size()[0] // 2,y))    # menu description text image is at index 0      
        y += self.menu_item_images[0][1].get_size()[1] + Renderer.MENU_LINE_SPACING * 2
    
    menu_items = menu_to_render.get_items()
    
    columns = len(menu_items)   # how many columns there are
    
    column_x_space = 220 if is_tutorial_menu else 150
    
    if columns % 2 == 0:
      xs = [self.screen_center[0] + i * column_x_space - ((columns - 1) * column_x_space // 2) for i in range(columns)] # even number of columns
    else:
      xs = [self.screen_center[0] + (i - columns // 2) * column_x_space for i in range(columns)]
    
    selected_coordinates = menu_to_render.get_selected_item()
    
    items_y = y
    
    profiler.measure_stop("menu rend. item update")
    
    # render scrollbar if needed
    
    rows = 0
    
    for column in menu_items:
      rows = max(rows,len(column))

    if rows > Menu.MENU_MAX_ITEMS_VISIBLE:
      x = xs[0] + Renderer.SCROLLBAR_RELATIVE_POSITION[0]
      
      result.blit(self.gui_images["arrow up"],(x,items_y))
      result.blit(self.gui_images["arrow down"],(x,items_y + Renderer.SCROLLBAR_HEIGHT))
      
      scrollbar_position = int(items_y + selected_coordinates[0] / float(rows) * Renderer.SCROLLBAR_HEIGHT)
      result.blit(self.gui_images["seeker"],(x,scrollbar_position))
    
    mouse_coordinates = pygame.mouse.get_pos()
    
    # render items
    
    profiler.measure_start("menu rend. items")
    
    for j in range(len(menu_items)):
      y = items_y
      
      for i in range(min(Menu.MENU_MAX_ITEMS_VISIBLE,len(menu_items[j]) - menu_to_render.get_scroll_position())):
        item_image = self.menu_item_images[(j,i + menu_to_render.get_scroll_position())][1]

        x = xs[j] - item_image.get_size()[0] // 2
                
        if (i + menu_to_render.get_scroll_position(),j) == selected_coordinates:
          # item is selected
          scale = (8 + math.sin(pygame.time.get_ticks() / 40.0)) / 7.0    # make the pulsating effect
          item_image = pygame.transform.scale(item_image,(int(scale * item_image.get_size()[0]),int(scale * item_image.get_size()[1])))
          x = xs[j] - item_image.get_size()[0] // 2
          pygame.draw.rect(result,(255,0,0),pygame.Rect(x - 4,y - 2,item_image.get_size()[0] + 8,item_image.get_size()[1] + 4))
        elif is_tutorial_menu and j == menu_to_render.get_current_page():
          pygame.draw.rect(result,(55,95,155),pygame.Rect(x - 4,y - 2,item_image.get_size()[0] + 8,item_image.get_size()[1] + 4),border_radius=4)
          pygame.draw.rect(result,(120,185,255),pygame.Rect(x - 4,y - 2,item_image.get_size()[0] + 8,item_image.get_size()[1] + 4),1,border_radius=4)
        
        result.blit(item_image,(x,y))
        
        # did mouse go over the item?
        
        if (not game.get_settings().control_by_mouse) and (self.previous_mouse_coordinates != mouse_coordinates) and (x <= mouse_coordinates[0] <= x + item_image.get_size()[0]) and (y <= mouse_coordinates[1] <= y + item_image.get_size()[1]):
          item_coordinates = (i + menu_to_render.get_scroll_position(),j)
          menu_to_render.mouse_went_over_item(item_coordinates)
       
        y += Renderer.FONT_NORMAL_SIZE + Renderer.MENU_LINE_SPACING
    
    profiler.measure_stop("menu rend. items")
    
    mouse_events = game.get_player_key_maps().get_mouse_button_events()
    
    for i in range(len(mouse_events)):
      if mouse_events[i]:
        menu_to_render.mouse_button_pressed(i)
    
    self.previous_mouse_coordinates = mouse_coordinates
    
    # render confirm dialog if prompting
    
    if menu_to_render.get_state() == Menu.MENU_STATE_CONFIRM_PROMPT:
      width = 120
      height = 80
      x = self.screen_center[0] - width // 2
      y = self.screen_center[1] - height // 2
      
      pygame.draw.rect(result,(0,0,0),pygame.Rect(x,y,width,height))
      pygame.draw.rect(result,(255,255,255),pygame.Rect(x,y,width,height),1)
      
      text_image = pygame.transform.rotate(self.gui_images["prompt"],math.sin(pygame.time.get_ticks() / 100.0) * 5)
      
      x = self.screen_center[0] - text_image.get_size()[0] // 2
      y = self.screen_center[1] - text_image.get_size()[1] // 2
      
      result.blit(text_image,(x,y))
    
    # map preview
    
    profiler.measure_start("menu rend. preview")
    
    if isinstance(menu_to_render,MapSelectMenu):       # also not too nice    
      if menu_to_render.show_map_preview():
        self.update_map_preview_image(menu_to_render.get_selected_map_name())
        result.blit(self.preview_map_image,(self.screen_center[0] + 180,items_y))
    
    profiler.measure_stop("menu rend. preview")
    
    # draw cursor only if control by mouse is not allowed - wouldn't make sense
    
    if not game.get_settings().control_by_mouse:
      result.blit(self.gui_images["cursor"],pygame.mouse.get_pos())
    
    return result

  #----------------------------------------------------------------------------

  def update_map_preview_image(self, map_filename):
    if map_filename == "":
      self.preview_map_name = ""
      self.preview_map_image = None
      return
    
    if self.preview_map_name != map_filename:
      debug_log("updating map preview of " + map_filename)
      
      self.preview_map_name = map_filename
      
      tile_size = 7
      tile_half_size = tile_size // 2
    
      map_info_border_size = 5
    
      self.preview_map_image = pygame.Surface((tile_size * GameMap.MAP_WIDTH,tile_size * GameMap.MAP_HEIGHT + map_info_border_size + Renderer.MAP_TILE_HEIGHT))
    
      with open(os.path.join(Game.MAP_PATH,map_filename)) as map_file:
        map_data = map_file.read()
        temp_map = GameMap(map_data, PlaySetup(), RoundInfo(0, 0))
        
        for y in range(GameMap.MAP_HEIGHT):
          for x in range(GameMap.MAP_WIDTH):
            tile = temp_map.get_tile_at((x,y))
            tile_kind = tile.kind
            
            pos_x = x * tile_size
            pos_y = y * tile_size
            
            tile_special_object = tile.special_object
            
            if tile_special_object == None: 
              if tile_kind == MapTile.TILE_BLOCK:
                tile_color = (120,120,120)
              elif tile_kind == MapTile.TILE_WALL:
                tile_color = (60,60,60)
              else:                                            # floor
                tile_color = (230,230,230)
            else:
              if tile_special_object == MapTile.SPECIAL_OBJECT_LAVA:
                tile_color = (200,0,0)
              elif tile_special_object == MapTile.SPECIAL_OBJECT_TELEPORT_A or tile_special_object == MapTile.SPECIAL_OBJECT_TELEPORT_B:
                tile_color = (0,0,200)
              elif tile_special_object == MapTile.SPECIAL_OBJECT_TRAMPOLINE:
                tile_color = (0,200,0)
              elif tile_kind == MapTile.TILE_FLOOR:           # arrow
                tile_color = (200,200,0)
              else:
                tile_color = (230,230,230)
            
            pygame.draw.rect(self.preview_map_image,tile_color,pygame.Rect(pos_x,pos_y,tile_size,tile_size))

        starting_positions = temp_map.get_starting_positions()

        for player_index in range(len(starting_positions)):
          draw_position = (int(starting_positions[player_index][0]) * tile_size + tile_half_size,int(starting_positions[player_index][1]) * tile_size + tile_half_size)
           
          pygame.draw.rect(self.preview_map_image,tile_color,pygame.Rect(pos_x,pos_y,tile_size,tile_size))
          pygame.draw.circle(self.preview_map_image,Renderer.COLOR_RGB_VALUES[player_index],draw_position,tile_half_size)

        y = tile_size * GameMap.MAP_HEIGHT + map_info_border_size
        column = 0

        self.preview_map_image.blit(self.environment_images[temp_map.get_environment_name()][0],(0,y))

        # draw starting item icons

        starting_x = Renderer.MAP_TILE_WIDTH + 5

        x = starting_x
        
        pygame.draw.rect(self.preview_map_image,(255,255,255),pygame.Rect(x,y,Renderer.MAP_TILE_WIDTH,Renderer.MAP_TILE_HEIGHT))

        starting_items = temp_map.get_starting_items()
        
        for i in range(len(starting_items)):
          item = starting_items[i]
          
          if item in self.icon_images:
            item_image = self.icon_images[item]
            
            self.preview_map_image.blit(item_image,(x + 1,y + 1))
            
            x += item_image.get_size()[0] + 1
            column += 1
            
            if column > 2:
              column = 0
              x = starting_x
              y += 12

  #----------------------------------------------------------------------------

  def __prerender_map(self, map_to_render):
    self.animation_events = []                  # clear previous animation

    debug_log("prerendering map...")

    # following images are only needed here, so we dont store them to self
    image_trampoline = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_trampoline.png"))
    image_teleport = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_teleport.png"))
    image_arrow_up = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_arrow_up.png"))
    image_arrow_right = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_arrow_right.png"))
    image_arrow_down = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_arrow_down.png"))
    image_arrow_left = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_arrow_left.png"))
    image_lava = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_lava.png"))
    image_background = pygame.image.load(os.path.join(Game.RESOURCE_PATH,"other_map_background.png"))

    self.prerendered_map_background.blit(image_background,(0,0))

    for j in range(GameMap.MAP_HEIGHT):
      for i in range(GameMap.MAP_WIDTH):
        render_position = (i * Renderer.MAP_TILE_WIDTH + Renderer.MAP_BORDER_WIDTH,j * Renderer.MAP_TILE_HEIGHT + + Renderer.MAP_BORDER_WIDTH)          
        self.prerendered_map_background.blit(self.environment_images[map_to_render.get_environment_name()][0],render_position)
       
        tile = map_to_render.get_tile_at((i,j))
          
        helper_mapping = {
            MapTile.SPECIAL_OBJECT_TELEPORT_A: image_teleport,
            MapTile.SPECIAL_OBJECT_TELEPORT_B: image_teleport,
            MapTile.SPECIAL_OBJECT_TRAMPOLINE: image_trampoline,
            MapTile.SPECIAL_OBJECT_ARROW_UP: image_arrow_up,
            MapTile.SPECIAL_OBJECT_ARROW_RIGHT: image_arrow_right,
            MapTile.SPECIAL_OBJECT_ARROW_DOWN: image_arrow_down,
            MapTile.SPECIAL_OBJECT_ARROW_LEFT: image_arrow_left,
            MapTile.SPECIAL_OBJECT_LAVA: image_lava
          }

        if tile.special_object in helper_mapping:
          self.prerendered_map_background.blit(helper_mapping[tile.special_object],render_position)
    
    game_info = map_to_render.get_game_number_info()    
      
    game_info_text = self.render_text(self.font_small,"game " + str(game_info[0]) + " of " + str(game_info[1]),(255,255,255))

    self.prerendered_map_background.blit(game_info_text,((self.prerendered_map_background.get_size()[0] - game_info_text.get_size()[0]) // 2,self.prerendered_map_background.get_size()[1] - game_info_text.get_size()[1]))

    self.prerendered_map = map_to_render

  #----------------------------------------------------------------------------

  ##< Gets an info about how given player whould be rendered in format (image to render, sprite center, relative pixel offset, draw_shadow, overlay images).

  def __get_player_render_info(self, player, game_map):
    profiler.measure_start("map rend. player")

    draw_shadow = True
    relative_offset = [0,0]
    overlay_images = []

    if player.is_dead():
      profiler.measure_stop("map rend. player")
      return (None, (0,0), (0,0), False, [])
        
    sprite_center = Renderer.PLAYER_SPRITE_CENTER
    animation_frame = (player.get_state_time() // 100) % 4
    color_index = player.get_number() if game_map.get_state() == GameMap.STATE_WAITING_TO_PLAY else player.get_team_number()

    if player.is_in_air():
      if player.get_state_time() < Player.JUMP_DURATION / 2:
        quotient = abs(player.get_state_time() / float(Player.JUMP_DURATION / 2))
      else:
        quotient = 2.0 - abs(player.get_state_time() / float(Player.JUMP_DURATION / 2))
              
      scale = (1 + 0.5 * quotient)
              
      player_image = self.player_images[color_index]["down"]
      image_to_render = pygame.transform.scale(player_image,(int(scale * player_image.get_size()[0]),int(scale * player_image.get_size()[1])))
      draw_shadow = False
              
      relative_offset[0] = -1 * (image_to_render.get_size()[0] // 2 - Renderer.PLAYER_SPRITE_CENTER[0])                   # offset caused by scale  
      relative_offset[1] = -1 * int(math.sin(quotient * math.pi / 2.0) * Renderer.MAP_TILE_HEIGHT * GameMap.MAP_HEIGHT)  # height offset

    elif player.is_teleporting():
      image_to_render = self.player_images[color_index][("up","right","down","left")[animation_frame]]

    elif player.is_boxing() or player.is_throwing():
      if not player.is_throwing() and animation_frame == 0:
        helper_string = ""
      else:
        helper_string = "box "

      helper_string += ("up","right","down","left")[player.get_direction_number()]

      image_to_render = self.player_images[color_index][helper_string]
    else:
      helper_string = ("up","right","down","left")[player.get_direction_number()]

      if player.is_walking():
        image_to_render = self.player_images[color_index]["walk " + helper_string][animation_frame]
      else:
        image_to_render = self.player_images[color_index][helper_string]

    if player.get_disease() != Player.DISEASE_NONE:
      overlay_images.append(self.other_images["disease"][animation_frame % 2]) 

    profiler.measure_stop("map rend. player") 

    return (image_to_render,sprite_center,relative_offset,draw_shadow,overlay_images)

  #----------------------------------------------------------------------------

  ##< Same as __get_player_render_info, but for bombs.

  def __get_bomb_render_info(self, bomb, game_map):
    profiler.measure_start("map rend. bomb")
    sprite_center = Renderer.BOMB_SPRITE_CENTER
    animation_frame = (bomb.time_of_existence // 100) % 4
    relative_offset = [0,0]   
    overlay_images = []      

    if bomb.has_detonator():
      overlay_images.append(self.other_images["antena"])
            
      if bomb.time_of_existence < Bomb.DETONATOR_EXPIRATION_TIME:
        animation_frame = 0                 # bomb won't pulse if within detonator expiration time

    if bomb.movement == Bomb.BOMB_FLYING:
      normalised_distance_travelled = bomb.flight_info.distance_travelled / float(bomb.flight_info.total_distance_to_travel)
            
      helper_offset = -1 * bomb.flight_info.total_distance_to_travel + bomb.flight_info.distance_travelled
            
      relative_offset = [
        int(bomb.flight_info.direction[0] * helper_offset * Renderer.MAP_TILE_WIDTH),
        int(bomb.flight_info.direction[1] * helper_offset * Renderer.MAP_TILE_HALF_HEIGHT)]

      relative_offset[1] -= int(math.sin(normalised_distance_travelled * math.pi) * bomb.flight_info.total_distance_to_travel * Renderer.MAP_TILE_HEIGHT / 2)  # height in air
          
    image_to_render = self.bomb_images[animation_frame]
          
    if bomb.has_spring:
      overlay_images.append(self.other_images["spring"])
        
    profiler.measure_stop("map rend. bomb")

    return (image_to_render,sprite_center,relative_offset,True,overlay_images)

  #----------------------------------------------------------------------------

  def __get_cached_hud_text(self, font, text, color):
    cache_key = (id(font),text,color)
    if cache_key in self.hud_text_cache:
      return self.hud_text_cache[cache_key]

    if len(self.hud_text_cache) > 768:
      self.hud_text_cache.clear()

    rendered = font.render(text,True,color)
    self.hud_text_cache[cache_key] = rendered
    return rendered

  #----------------------------------------------------------------------------

  def __fit_hud_text(self, font, text, max_width):
    if max_width <= 8:
      return ""
    if font.size(text)[0] <= max_width:
      return text

    trimmed = text
    while len(trimmed) > 1 and font.size(trimmed + "..")[0] > max_width:
      trimmed = trimmed[:-1]
    return trimmed + ".."

  #----------------------------------------------------------------------------

  def __get_readable_player_color(self, color_index):
    if color_index == Game.COLOR_BLACK:
      return (165,172,184)
    return Renderer.lighten_color(Renderer.COLOR_RGB_VALUES[color_index],45)

  #----------------------------------------------------------------------------

  def __draw_effect_card(self, surface, rect, effect, compact=False):
    x, y, w, h = rect
    ticks = pygame.time.get_ticks()
    pulse = (math.sin(ticks / 140.0) + 1.0) / 2.0
    is_neg = effect["is_negative"]
    highlight = effect["highlight"]

    if is_neg:
      bg_color = (int(64 + 22 * pulse),24,32)
      border_color = (int(215 + 40 * pulse),int(70 + 35 * pulse),80)
      title_color = (255,200,200)
      desc_color = (242,214,218)
      badge_bg = (42,14,20)
      badge_fg = (255,125,125)
    else:
      glow = int(38 * highlight * (0.6 + 0.4 * pulse))
      bg_color = (min(255,40 + glow // 2),min(255,47 + glow // 2),min(255,58 + glow))
      if highlight > 0.05:
        border_color = (min(255,int(130 + 125 * pulse)),min(255,int(195 + 50 * pulse)),255)
      else:
        border_color = (82,136,192)
      title_color = (240,246,255)
      desc_color = (186,198,214)
      badge_bg = (24,31,42)
      badge_fg = (255,220,95) if effect["is_timed"] else (112,224,255)

    card_rect = pygame.Rect(x,y,w,h)
    pygame.draw.rect(surface,bg_color,card_rect,border_radius=4)
    pygame.draw.rect(surface,border_color,card_rect,1,border_radius=4)

    icon_map = self.hud_item_icons_compact if (compact or h < 31) else self.hud_item_icons_large
    icon_surf = icon_map.get(effect["icon_item"],None)
    text_x = x + 5

    if icon_surf != None:
      iw, ih = icon_surf.get_size()
      icon_y = y + (h - (3 if effect["is_timed"] else 0) - ih) // 2
      icon_slot = pygame.Rect(x + 4,max(y + 2,icon_y - 1),iw + 2,ih + 2)
      pygame.draw.rect(surface,(24,27,34),icon_slot,border_radius=3)
      surface.blit(icon_surf,(x + 5,max(y + 3,icon_y)))
      text_x = x + iw + 10

    content_w = max(10,(x + w - 4) - text_x)

    badge_text = effect["badge"]
    badge_surf = self.__get_cached_hud_text(self.font_hud_desc,badge_text,badge_fg)
    bw, bh = badge_surf.get_size()
    badge_pad_x = 4
    badge_total_w = bw + badge_pad_x * 2

    if badge_total_w < content_w - 28:
      bx = x + w - 4 - badge_total_w
      by = y + 2
      pygame.draw.rect(surface,badge_bg,pygame.Rect(bx,by,badge_total_w,bh + 2),border_radius=3)
      surface.blit(badge_surf,(bx + badge_pad_x,by + 1))
      title_max_w = content_w - badge_total_w - 4
    else:
      title_max_w = content_w

    fitted_title = self.__fit_hud_text(self.font_hud_title,effect["name"],title_max_w)
    if len(fitted_title) > 0:
      title_surf = self.__get_cached_hud_text(self.font_hud_title,fitted_title,title_color)
      surface.blit(title_surf,(text_x,y + 2))

    if h >= 28:
      desc_y = y + (14 if (h < 34 and effect["is_timed"]) else (16 if h < 36 else 18))
      fitted_desc = self.__fit_hud_text(self.font_hud_desc,effect["description"],content_w)
      if len(fitted_desc) > 0:
        desc_surf = self.__get_cached_hud_text(self.font_hud_desc,fitted_desc,desc_color)
        surface.blit(desc_surf,(text_x,desc_y))

    if effect["is_timed"]:
      bar_x = x + 3
      bar_y = y + h - 3
      bar_w = max(4,w - 6)
      pygame.draw.rect(surface,(20,22,28),pygame.Rect(bar_x,bar_y,bar_w,2))
      fill_w = int(round(bar_w * max(0.0,min(1.0,effect["progress"]))))
      if fill_w > 0:
        if is_neg:
          bar_color = (255,80,80) if effect["progress"] < 0.3 else (255,140,70)
        else:
          bar_color = (255,90,80) if effect["progress"] < 0.25 else ((255,205,75) if effect["progress"] < 0.55 else (80,225,155))
        pygame.draw.rect(surface,bar_color,pygame.Rect(bar_x,bar_y,fill_w,2))

  #----------------------------------------------------------------------------

  def __get_hud_target_players(self, map_to_render):
    human_players = map_to_render.get_human_players()
    if len(human_players) > 0:
      return human_players
    all_players = map_to_render.get_players()
    return [all_players[0]] if len(all_players) > 0 else []

  #----------------------------------------------------------------------------

  def __get_player_hud_label(self, player):
    color_name = Game.COLOR_NAMES[player.get_number()].upper()
    if player.is_human_controlled():
      return "P" + str(player.get_controller_number() + 1) + " " + color_name
    return "AI " + color_name

  #----------------------------------------------------------------------------

  def __render_powerup_hud_sidebar(self, surface, map_to_render, key_maps, target_players):
    sx = self.map_render_location[0] + self.prerendered_map_background.get_size()[0] + Renderer.HUD_SIDEBAR_GAP
    sy = self.map_render_location[1] + 6
    sw = Renderer.HUD_SIDEBAR_WIDTH
    sh = min(self.screen_resolution[1] - sy - 10,max(556,self.prerendered_map_background.get_size()[1] - 12))

    panel_surf = pygame.Surface((sw,sh),flags=pygame.SRCALPHA)
    pygame.draw.rect(panel_surf,(26,29,36,235),pygame.Rect(0,0,sw,sh),border_radius=6)
    pygame.draw.rect(panel_surf,(98,106,122,255),pygame.Rect(0,0,sw,sh),1,border_radius=6)

    header_rect = pygame.Rect(1,1,sw - 2,22)
    pygame.draw.rect(panel_surf,(38,43,54,255),header_rect,border_radius=5)
    header_surf = self.__get_cached_hud_text(self.font_hud_header,"POWER-UPS & ACTIVE EFFECTS",(235,242,255))
    panel_surf.blit(header_surf,((sw - header_surf.get_size()[0]) // 2,4))

    section_top = 27
    available_h = sh - section_top - 6
    num_players = max(1,len(target_players))
    section_h = available_h // num_players
    compact_cards = num_players > 1

    for idx in range(len(target_players)):
      player = target_players[idx]
      py = section_top + idx * section_h
      player_color = self.__get_readable_player_color(player.get_number())

      if idx > 0:
        pygame.draw.line(panel_surf,(68,74,88),(8,py - 2),(sw - 8,py - 2),1)

      pygame.draw.circle(panel_surf,player_color,(13,py + 8),4)
      label_surf = self.__get_cached_hud_text(self.font_hud_title,self.__get_player_hud_label(player),player_color)
      panel_surf.blit(label_surf,(22,py + 1))

      effects = [] if player.is_dead() else player.get_active_effects(map_to_render,key_maps)
      status_str = "OUT" if player.is_dead() else (str(len(effects)) + " active")
      status_color = (235,95,95) if player.is_dead() else (150,162,180)
      status_surf = self.__get_cached_hud_text(self.font_hud_desc,status_str,status_color)
      panel_surf.blit(status_surf,(sw - status_surf.get_size()[0] - 8,py + 2))

      cards_y = py + 18
      cards_max_y = py + section_h - 4

      if player.is_dead():
        msg = self.__get_cached_hud_text(self.font_hud_desc,"Eliminated - power-ups dropped",(180,120,125))
        panel_surf.blit(msg,(10,cards_y + 4))
        continue

      if len(effects) == 0:
        msg1 = self.__get_cached_hud_text(self.font_hud_desc,"No active power-ups or curses.",(150,160,176))
        panel_surf.blit(msg1,(10,cards_y + 4))
        if not compact_cards:
          msg2 = self.__get_cached_hud_text(self.font_hud_desc,"Break blocks to collect items!",(125,136,154))
          panel_surf.blit(msg2,(10,cards_y + 18))
        continue

      card_h = 33 if compact_cards else 40
      card_gap = 4
      if cards_y + len(effects) * (card_h + card_gap) > cards_max_y and card_h > 31:
        card_h = 32
        card_gap = 3

      for eff in effects:
        if cards_y + card_h > cards_max_y:
          more_surf = self.__get_cached_hud_text(self.font_hud_desc,"+ more active effects...",(170,185,205))
          panel_surf.blit(more_surf,(10,max(py + 18,cards_max_y - 13)))
          break
        self.__draw_effect_card(panel_surf,(6,cards_y,sw - 12,card_h),eff,compact=compact_cards)
        cards_y += card_h + card_gap

    surface.blit(panel_surf,(sx,sy))

  #----------------------------------------------------------------------------

  def __render_powerup_hud_topbar(self, surface, map_to_render, key_maps, target_players):
    tx = 8
    ty = 3
    tw = self.screen_resolution[0] - 16
    th = Renderer.HUD_TOPBAR_HEIGHT_COMPACT if self.screen_resolution[1] <= 720 else Renderer.HUD_TOPBAR_HEIGHT_TALL

    panel_surf = pygame.Surface((tw,th),flags=pygame.SRCALPHA)
    pygame.draw.rect(panel_surf,(26,29,36,236),pygame.Rect(0,0,tw,th),border_radius=6)
    pygame.draw.rect(panel_surf,(98,106,122,255),pygame.Rect(0,0,tw,th),1,border_radius=6)

    if len(target_players) == 1:
      player = target_players[0]
      player_color = self.__get_readable_player_color(player.get_number())
      effects = [] if player.is_dead() else player.get_active_effects(map_to_render,key_maps)

      left_w = 88
      pygame.draw.rect(panel_surf,(36,41,52,255),pygame.Rect(3,3,left_w,th - 6),border_radius=4)
      pygame.draw.line(panel_surf,(76,84,100),(left_w + 5,5),(left_w + 5,th - 5),1)

      h1 = self.__get_cached_hud_text(self.font_hud_title,"ACTIVE",(228,236,250))
      h2 = self.__get_cached_hud_text(self.font_hud_title,"EFFECTS",(228,236,250))
      panel_surf.blit(h1,((left_w + 6 - h1.get_size()[0]) // 2,5))
      panel_surf.blit(h2,((left_w + 6 - h2.get_size()[0]) // 2,18))

      p_label = self.__fit_hud_text(self.font_hud_desc,self.__get_player_hud_label(player),left_w - 8)
      p_surf = self.__get_cached_hud_text(self.font_hud_desc,p_label,player_color)
      panel_surf.blit(p_surf,((left_w + 6 - p_surf.get_size()[0]) // 2,35))

      count_text = "ELIMINATED" if player.is_dead() else (str(len(effects)) + " active")
      count_col = (240,95,95) if player.is_dead() else (145,160,180)
      c_surf = self.__get_cached_hud_text(self.font_hud_desc,count_text,count_col)
      panel_surf.blit(c_surf,((left_w + 6 - c_surf.get_size()[0]) // 2,50))

      grid_x = left_w + 10
      grid_w = tw - grid_x - 5

      if player.is_dead():
        msg = self.__get_cached_hud_text(self.font_hud_title,"Player eliminated - collected power-ups were dropped on the map.",(215,135,140))
        panel_surf.blit(msg,(grid_x + 12,(th - msg.get_size()[1]) // 2))
      elif len(effects) == 0:
        fitted = self.__fit_hud_text(self.font_hud_title,"No active power-ups or curses yet - destroy blocks to collect items and see what they do!",grid_w - 16)
        msg = self.__get_cached_hud_text(self.font_hud_title,fitted,(165,176,194))
        panel_surf.blit(msg,(grid_x + 10,(th - msg.get_size()[1]) // 2))
      else:
        cols = 5 if len(effects) > 8 else 4
        rows = 2
        gap_x = 4
        gap_y = 4
        card_w = (grid_w - gap_x * (cols - 1)) // cols
        card_h = (th - 8 - gap_y) // rows

        for idx in range(min(len(effects),cols * rows)):
          col = idx % cols
          row = idx // cols
          cx = grid_x + col * (card_w + gap_x)
          cy = 4 + row * (card_h + gap_y)
          self.__draw_effect_card(panel_surf,(cx,cy,card_w,card_h),effects[idx],compact=(cols >= 5))
    else:
      # Multiple local human players sharing the top HUD bar
      num_p = len(target_players)
      zone_w = (tw - 6) // num_p
      for p_idx in range(num_p):
        player = target_players[p_idx]
        zx = 3 + p_idx * zone_w
        zw = zone_w - 3
        if p_idx > 0:
          pygame.draw.line(panel_surf,(72,80,96),(zx - 2,4),(zx - 2,th - 4),1)

        p_color = self.__get_readable_player_color(player.get_number())
        effects = [] if player.is_dead() else player.get_active_effects(map_to_render,key_maps)
        hdr = self.__get_player_hud_label(player) + (" [OUT]" if player.is_dead() else "")
        hdr_surf = self.__get_cached_hud_text(self.font_hud_desc,self.__fit_hud_text(self.font_hud_desc,hdr,zw - 8),p_color)
        panel_surf.blit(hdr_surf,(zx + 4,2))

        if player.is_dead() or len(effects) == 0:
          empty_str = "Eliminated" if player.is_dead() else "No active effects"
          e_surf = self.__get_cached_hud_text(self.font_hud_desc,empty_str,(140,150,166))
          panel_surf.blit(e_surf,(zx + 4,22))
          continue

        cols = 2 if num_p == 2 else 1
        rows = 2
        card_w = (zw - 4 - (cols - 1) * 3) // cols
        card_h = (th - 19 - 3) // rows
        for idx in range(min(len(effects),cols * rows)):
          col = idx % cols
          row = idx // cols
          cx = zx + 2 + col * (card_w + 3)
          cy = 16 + row * (card_h + 3)
          self.__draw_effect_card(panel_surf,(cx,cy,card_w,card_h),effects[idx],compact=True)

    surface.blit(panel_surf,(tx,ty))

  #----------------------------------------------------------------------------

  def __render_powerup_hud(self, surface, map_to_render, key_maps=None):
    if self.screen_resolution[0] <= 0 or self.screen_resolution[1] <= 0:
      return

    target_players = self.__get_hud_target_players(map_to_render)
    if len(target_players) == 0:
      return

    if Renderer.uses_sidebar_hud(self.screen_resolution):
      self.__render_powerup_hud_sidebar(surface,map_to_render,key_maps,target_players)
    else:
      self.__render_powerup_hud_topbar(surface,map_to_render,key_maps,target_players)

  #----------------------------------------------------------------------------

  def __render_overhead_curse_labels(self, surface, overhead_labels):
    ticks = pygame.time.get_ticks()
    pulse = (math.sin(ticks / 120.0) + 1.0) / 2.0
    min_top_y = 2
    if not Renderer.uses_sidebar_hud(self.screen_resolution):
      topbar_h = Renderer.HUD_TOPBAR_HEIGHT_COMPACT if self.screen_resolution[1] <= 720 else Renderer.HUD_TOPBAR_HEIGHT_TALL
      min_top_y = topbar_h + 5

    for item in overhead_labels:
      label_text, center_x, top_y, bottom_y = item
      text_surf = self.__get_cached_hud_text(self.font_hud_desc,label_text,(255,220,220))
      tw, th = text_surf.get_size()
      pill_w = tw + 8
      pill_h = th + 2
      px = max(2,min(self.screen_resolution[0] - pill_w - 2,center_x - pill_w // 2))
      py = top_y - pill_h - 1
      if py < min_top_y:
        py = bottom_y + 2

      pill_rect = pygame.Rect(px,py,pill_w,pill_h)
      pygame.draw.rect(surface,(55,14,22),pill_rect,border_radius=3)
      pygame.draw.rect(surface,(int(210 + 45 * pulse),75,85),pill_rect,1,border_radius=3)
      surface.blit(text_surf,(px + 4,py + 1))

  #----------------------------------------------------------------------------

  def render_map(self, map_to_render, key_maps=None):
    result = pygame.Surface(self.screen_resolution)
    
    self.menu_background_image = None             # unload unneccessarry images
    self.menu_item_images = None
    self.preview_map_name = ""
    self.preview_map_image = None
    
    self.update_info_boards(map_to_render.get_players())
  
    if map_to_render != self.prerendered_map:     # first time rendering this map, prerender some stuff
      self.__prerender_map(map_to_render)

    profiler.measure_start("map rend. backg.")
    result.blit(self.prerendered_map_background,self.map_render_location)
    profiler.measure_stop("map rend. backg.")
    
    # order the players and bombs by their y position so that they are drawn correctly

    profiler.measure_start("map rend. sort")
    ordered_objects_to_render = []
    ordered_objects_to_render.extend(map_to_render.get_players())
    ordered_objects_to_render.extend(map_to_render.get_bombs())
    ordered_objects_to_render.sort(key = lambda what: 1000 if (isinstance(what,Bomb) and what.movement == Bomb.BOMB_FLYING) else what.get_position()[1])   # flying bombs are rendered above everything else
    profiler.measure_stop("map rend. sort")
    
    # render the map by lines:

    tiles = map_to_render.get_tiles()
    environment_images = self.environment_images[map_to_render.get_environment_name()]
    
    y = Renderer.MAP_BORDER_WIDTH + self.map_render_location[1]
    y_offset_block = Renderer.MAP_TILE_HEIGHT - environment_images[1].get_size()[1]
    y_offset_wall = Renderer.MAP_TILE_HEIGHT - environment_images[2].get_size()[1]
    
    line_number = 0
    object_to_render_index = 0
    overhead_curse_labels = []
    
    flame_animation_frame = (pygame.time.get_ticks() // 100) % 2
    
    for line in tiles:
      x = (GameMap.MAP_WIDTH - 1) * Renderer.MAP_TILE_WIDTH + Renderer.MAP_BORDER_WIDTH + self.map_render_location[0]
      
      while True:                  # render players and bombs in the current line 
        if object_to_render_index >= len(ordered_objects_to_render):
          break
        
        object_to_render = ordered_objects_to_render[object_to_render_index]
        
        if object_to_render.get_position()[1] > line_number + 1:
          break
        
        if isinstance(object_to_render,Player):
          image_to_render, sprite_center, relative_offset, draw_shadow, overlay_images = self.__get_player_render_info(object_to_render, map_to_render)
        else:                                      # bomb
          image_to_render, sprite_center, relative_offset, draw_shadow, overlay_images = self.__get_bomb_render_info(object_to_render, map_to_render)
        
        if image_to_render == None:
          object_to_render_index += 1
          continue

        if draw_shadow:
          render_position = self.tile_position_to_pixel_position(object_to_render.get_position(),Renderer.SHADOW_SPRITE_CENTER)
          render_position = (
            (render_position[0] + Renderer.MAP_BORDER_WIDTH + relative_offset[0]) % self.prerendered_map_background.get_size()[0] + self.map_render_location[0],
            render_position[1] + Renderer.MAP_BORDER_WIDTH + self.map_render_location[1])

          result.blit(self.other_images["shadow"],render_position)
        
        render_position = self.tile_position_to_pixel_position(object_to_render.get_position(),sprite_center)
        render_position = ((render_position[0] + Renderer.MAP_BORDER_WIDTH + relative_offset[0]) % self.prerendered_map_background.get_size()[0] + self.map_render_location[0],render_position[1] + Renderer.MAP_BORDER_WIDTH + relative_offset[1] + self.map_render_location[1])
        
        result.blit(image_to_render,render_position)
        
        for additional_image in overlay_images:
          result.blit(additional_image,render_position)

        if isinstance(object_to_render,Player):
          overhead_status = object_to_render.get_overhead_status()
          if overhead_status != None:
            overhead_curse_labels.append((overhead_status[0],render_position[0] + image_to_render.get_size()[0] // 2,render_position[1] + 4,render_position[1] + image_to_render.get_size()[1] - 4))
      
        object_to_render_index += 1
            
      for tile in reversed(line):             # render tiles in the current line
        profiler.measure_start("map rend. tiles")
        
        if not tile.to_be_destroyed:          # don't render a tile that is being destroyed
          if tile.kind == MapTile.TILE_BLOCK:
            result.blit(environment_images[1],(x,y + y_offset_block))
          elif tile.kind == MapTile.TILE_WALL:
            result.blit(environment_images[2],(x,y + y_offset_wall))
          elif tile.item != None:
            result.blit(self.item_images[tile.item],(x,y))

        if len(tile.flames) != 0:             # if there is at least one flame, draw it
          sprite_name = tile.flames[0].direction
          result.blit(self.flame_images[flame_animation_frame][sprite_name],(x,y))

      # for debug: uncomment this to see danger values on the map
      # pygame.draw.rect(result,(int((1 - map_to_render.get_danger_value(tile.coordinates) / float(GameMap.SAFE_DANGER_VALUE)) * 255.0),0,0),pygame.Rect(x + 10,y + 10,30,30))

        x -= Renderer.MAP_TILE_WIDTH
  
        profiler.measure_stop("map rend. tiles")
  
      x = (GameMap.MAP_WIDTH - 1) * Renderer.MAP_TILE_WIDTH + Renderer.MAP_BORDER_WIDTH + self.map_render_location[0]
  
      y += Renderer.MAP_TILE_HEIGHT
      line_number += 1

    if len(overhead_curse_labels) > 0:
      self.__render_overhead_curse_labels(result,overhead_curse_labels)
      
    # update animations
    
    profiler.measure_start("map rend. anim")
    
    for animation_index in self.animations:
      self.animations[animation_index].draw(result)
    
    profiler.measure_stop("map rend. anim")
      
    # draw info boards
      
    profiler.measure_start("map rend. boards")
      
    players_by_numbers = map_to_render.get_players_by_numbers()
      
    x = self.map_render_location[0] + 12
    map_bottom_y = self.map_render_location[1] + self.prerendered_map_background.get_size()[1]
    board_height = self.gui_images["info board"].get_size()[1]
    available_below = self.screen_resolution[1] - map_bottom_y
    if available_below < board_height + 24:
      y = max(map_bottom_y - 4,self.screen_resolution[1] - board_height - 4)
    else:
      y = map_bottom_y + 16
      
    for i in players_by_numbers:
      if players_by_numbers[i] == None or self.player_info_board_images[i] == None:
        continue
        
      if players_by_numbers[i].is_dead():
        movement_offset = (0,0)
      else:
        movement_offset = (int(math.sin(pygame.time.get_ticks() / 64.0 + i) * 2),int(4 * math.sin(pygame.time.get_ticks() / 128.0 - i)))
        
      result.blit(self.player_info_board_images[i],(x + movement_offset[0],y + movement_offset[1]))
        
      x += self.gui_images["info board"].get_size()[0] - 2

    profiler.measure_stop("map rend. boards")

    profiler.measure_start("map rend. earthquake")

    if map_to_render.earthquake_is_active(): # shaking effect
      rotated = pygame.transform.rotate(result,random.uniform(-4,4))
      shaken_surface = pygame.Surface(self.screen_resolution)
      shaken_surface.blit(rotated,((self.screen_resolution[0] - rotated.get_size()[0]) // 2,(self.screen_resolution[1] - rotated.get_size()[1]) // 2))
      result = shaken_surface
   
    profiler.measure_stop("map rend. earthquake")

    profiler.measure_start("map rend. hud")
    self.__render_powerup_hud(result,map_to_render,key_maps)
    profiler.measure_stop("map rend. hud")
   
    time_left = map_to_render.get_time_left()

    if time_left != None:                    # time limit
      seconds_left = int(math.ceil(time_left / 1000.0))
      time_left_color = (255,65,65) if seconds_left <= 10 else (255,255,255)
      time_left_text = self.render_text(self.font_guide_header if not Renderer.uses_sidebar_hud(self.screen_resolution) else self.font_normal,"%d:%02d" % (seconds_left // 60,seconds_left % 60),time_left_color)
      map_center_x = self.map_render_location[0] + self.prerendered_map_background.get_size()[0] // 2
      if Renderer.uses_sidebar_hud(self.screen_resolution):
        timer_y = max(2,self.map_render_location[1] - time_left_text.get_size()[1] + 6)
      else:
        timer_y = self.map_render_location[1] + 8
      timer_x = map_center_x - time_left_text.get_size()[0] // 2
      pill_rect = pygame.Rect(timer_x - 8,timer_y - 1,time_left_text.get_size()[0] + 16,time_left_text.get_size()[1] + 2)
      pygame.draw.rect(result,(22,25,32),pill_rect,border_radius=4)
      pygame.draw.rect(result,(215,75,75) if seconds_left <= 10 else (95,105,125),pill_rect,1,border_radius=4)
      result.blit(time_left_text,(timer_x,timer_y))

    if map_to_render.get_state() == GameMap.STATE_WAITING_TO_PLAY:
      third = GameMap.START_GAME_AFTER // 3
      
      countdown_image_index = int(min(3,max(3 - map_to_render.get_map_time() // third,1)))
      countdown_image = self.gui_images["countdown"][countdown_image_index]
      map_cx = self.map_render_location[0] + self.prerendered_map_background.get_size()[0] // 2
      map_cy = self.map_render_location[1] + self.prerendered_map_background.get_size()[1] // 2
      countdown_position = (map_cx - countdown_image.get_size()[0] // 2,map_cy - countdown_image.get_size()[1] // 2)
      
      result.blit(countdown_image,countdown_position)
   
    return result    

#==============================================================================
    
class AI(object):
  REPEAT_ACTIONS = (100,300)    ##< In order not to compute actions with every single call to
                                #   play(), actions will be stored in self.outputs and repeated
                                #   for next random(REPEAT_ACTIONS[0],REPEAT_ACTIONS[1]) ms - saves
                                #   CPU time and prevents jerky AI movement.

  ## Movement action for each of the four directions, in the same order as the
  #  direction ratings (up, right, down, left).
  DIRECTION_ACTIONS = (PlayerKeyMaps.ACTION_UP,PlayerKeyMaps.ACTION_RIGHT,PlayerKeyMaps.ACTION_DOWN,PlayerKeyMaps.ACTION_LEFT)

  #----------------------------------------------------------------------------
  
  def __init__(self, player, game_map):
    self.player = player
    self.game_map = game_map
    
    self.outputs = []           ##< holds currently active outputs
    self.recompute_compute_actions_on = 0
    
    self.do_nothing = False     ##< this can turn AI off for debugging purposes
    self.didnt_move_since = 0 

  #----------------------------------------------------------------------------
   
  def tile_is_escapable(self, tile_coordinates):
    if not self.game_map.tile_is_walkable(tile_coordinates) or self.game_map.tile_has_flame(tile_coordinates):
      return False
    
    tile = self.game_map.get_tile_at(tile_coordinates)
    
    if tile.special_object == MapTile.SPECIAL_OBJECT_LAVA:
      return False
    
    return True

  #----------------------------------------------------------------------------
   
  ## Returns a two-number tuple of x, y coordinates, where x and y are
  #  either -1, 0 or 1, indicating a rough general direction in which to
  #  move in order to prevent AI from walking in nonsensical direction (towards
  #  outside of the map etc.).
   
  def decide_general_direction(self):
    players = self.game_map.get_players()
    
    enemy_players = list(filter(lambda p: p.is_enemy(self.player) and not p.is_dead(), players))
    enemy_player = enemy_players[0] if len(enemy_players) > 0 else self.player
            
    my_tile_position = self.player.get_tile_position()
    another_player_tile_position = enemy_player.get_tile_position()

    dx = another_player_tile_position[0] - my_tile_position[0]
    dy = another_player_tile_position[1] - my_tile_position[1]
    
    dx = min(max(-1,dx),1)
    dy = min(max(-1,dy),1)
    
    return (dx,dy)
   
  #----------------------------------------------------------------------------
 
  ## Rates all 4 directions from a specified tile (up, right, down, left) with a number
  #  that says how many possible safe tiles are there accesible in that direction in
  #  case a bomb is present on the specified tile. A tuple of four integers is returned
  #  with numbers for each direction - the higher number, the better it is to run to
  #  safety in that direction. 0 means there is no escape and running in that direction
  #  means death.
    
  def rate_bomb_escape_directions(self, tile_coordinates):
                    #          up       right   down   left 
    axis_directions =          ((0,-1), (1,0),  (0,1), (-1,0))
    perpendicular_directions = ((1,0),  (0,1),  (1,0), (0,1))

    result = [0,0,0,0]
    
    for direction in (0,1,2,3):
      for i in range(1,self.player.get_flame_length() + 2):
        axis_tile = (tile_coordinates[0] + i * axis_directions[direction][0],tile_coordinates[1] + i * axis_directions[direction][1])
        
        if not self.tile_is_escapable(axis_tile):
          break
        
        perpendicular_tile1 = (axis_tile[0] + perpendicular_directions[direction][0],axis_tile[1] + perpendicular_directions[direction][1])
        perpendicular_tile2 = (axis_tile[0] - perpendicular_directions[direction][0],axis_tile[1] - perpendicular_directions[direction][1])

        if i > self.player.get_flame_length() and self.game_map.get_danger_value(axis_tile) >= GameMap.SAFE_DANGER_VALUE:
          result[direction] += 1
          
        if self.tile_is_escapable(perpendicular_tile1) and self.game_map.get_danger_value(perpendicular_tile1) >= GameMap.SAFE_DANGER_VALUE:
          result[direction] += 1
          
        if self.tile_is_escapable(perpendicular_tile2) and self.game_map.get_danger_value(perpendicular_tile2) >= GameMap.SAFE_DANGER_VALUE:  
          result[direction] += 1
    
    return tuple(result)

  #----------------------------------------------------------------------------
    
  ## Returns an integer score in range 0 - 100 for given file (100 = good, 0 = bad).
    
  def rate_tile(self, tile_coordinates):
    danger = self.game_map.get_danger_value(tile_coordinates)
    
    if danger == 0:
      return 0
    
    score = 0
    
    if danger < 1000:
      score = 20
    elif danger < 2500:
      score = 40
    else:
      score = 60
    
    tile_item = self.game_map.get_tile_at(tile_coordinates).item
    
    if tile_item != None:
      if tile_item != GameMap.ITEM_DISEASE:
        score += 20
      else:
        score -= 10
        
    if any(self.game_map.tile_has_lava(neighbour) for neighbour in Positionable.get_neighbours_of(tile_coordinates)):
      score -= 5    # don't go near lava
    
    if self.game_map.tile_has_bomb(tile_coordinates):
      if not self.player.can_box():
        score -= 5
    
    return score

  #----------------------------------------------------------------------------
    
  def is_trapped(self):
    neighbour_tiles = self.player.get_neighbour_tile_coordinates()
  
    trapped = True
    
    for tile_coordinates in neighbour_tiles:
      if self.game_map.tile_is_walkable(tile_coordinates):
        trapped = False
        break
    
    return trapped

  #----------------------------------------------------------------------------
    
  def number_of_blocks_next_to_tile(self, tile_coordinates):
    count = 0
    
    for tile_offset in ((0,-1),(1,0),(0,1),(-1,0)):  # for each neigbour file
      helper_tile = self.game_map.get_tile_at((tile_coordinates[0] + tile_offset[0],tile_coordinates[1] + tile_offset[1]))
      
      if helper_tile != None and helper_tile.kind == MapTile.TILE_BLOCK:
        count += 1
      
    return count

  #----------------------------------------------------------------------------
    
  ## Returns a tuple in format: (nearby_enemies, nearby allies).
    
  def players_nearby(self):
    current_position = self.player.get_tile_position()
    
    allies = 0
    enemies = 0
    
    for player in self.game_map.get_players():
      if player.is_dead() or player == self.player:
        continue
      
      player_position = player.get_tile_position()
      
      if abs(current_position[0] - player_position[0]) <= 1 and abs(current_position[1] - player_position[1]) <= 1:
        if player.is_enemy(self.player):
          enemies += 1
        else:
          allies += 1
      
    return (enemies,allies)

  #----------------------------------------------------------------------------
    
  ## Decides what moves to make and returns a list of event in the same
  #  format as PlayerKeyMaps.get_current_actions().
    
  def play(self):
    if self.do_nothing or self.player.is_dead():
      return []
    
    current_time = self.game_map.get_map_time()
    
    still_in_decision_cooldown = current_time < self.recompute_compute_actions_on
    player_is_mid_transition = self.player.get_state() in (Player.STATE_IN_AIR,Player.STATE_TELEPORTING)

    if still_in_decision_cooldown or player_is_mid_transition:
      return self.outputs          # repeat the previous actions
     
    # start decisions here:
    
    # moevement decisions:
    
    self.outputs = []
    
    current_tile = self.player.get_tile_position()
    trapped = self.is_trapped()
    escape_direction_ratings = self.rate_bomb_escape_directions(current_tile)
    
    # consider possible actions and find the one with biggest score:
    
    if trapped:
      # in case the player is trapped spin randomly and press box in hope to free itself
      chosen_movement_action = random.choice((PlayerKeyMaps.ACTION_UP,PlayerKeyMaps.ACTION_RIGHT,PlayerKeyMaps.ACTION_DOWN,PlayerKeyMaps.ACTION_LEFT))
    elif self.game_map.tile_has_bomb(current_tile):
      # standing on a bomb, find a way to escape
      
      # find the best rated escape direction (max returns the first one on ties)
      best_direction = max(range(4),key=lambda direction: escape_direction_ratings[direction])
      chosen_movement_action = AI.DIRECTION_ACTIONS[best_direction]
    else:             # not standing on a bomb
      
      # should I not move?
      
      maximum_score = self.rate_tile(current_tile)
      best_direction_actions = [None]
    
      general_direction = self.decide_general_direction()

                       # up                     # right                     # down                     # left
      tile_increment  = ((0,-1),                  (1,0),                      (0,1),                     (-1,0))
      action =          (PlayerKeyMaps.ACTION_UP, PlayerKeyMaps.ACTION_RIGHT, PlayerKeyMaps.ACTION_DOWN, PlayerKeyMaps.ACTION_LEFT)
    
      # should I move up, right, down or left?
    
      for direction in (0,1,2,3):
        score = self.rate_tile((current_tile[0] + tile_increment[direction][0],current_tile[1] + tile_increment[direction][1]))  
      
        # count in the general direction
        extra_score = 0
        
        if tile_increment[direction][0] == general_direction[0]:
          extra_score += 2
        
        if tile_increment[direction][1] == general_direction[1]:
          extra_score += 2
          
        score += extra_score
      
        if score > maximum_score:
          maximum_score = score
          best_direction_actions = [action[direction]]
        elif score == maximum_score:
          best_direction_actions.append(action[direction])
      
      chosen_movement_action = random.choice(best_direction_actions)
      
    if chosen_movement_action != None:
      if self.player.get_disease() == Player.DISEASE_REVERSE_CONTROLS:
        chosen_movement_action = PlayerKeyMaps.get_opposite_action(chosen_movement_action)
      
      self.outputs.append((self.player.get_number(),chosen_movement_action))
      
      self.didnt_move_since = self.game_map.get_map_time()

    if self.game_map.get_map_time() - self.didnt_move_since > 10000:   # didn't move for 10 seconds or more => force move
      chosen_movement_action = random.choice((PlayerKeyMaps.ACTION_UP,PlayerKeyMaps.ACTION_RIGHT,PlayerKeyMaps.ACTION_DOWN,PlayerKeyMaps.ACTION_LEFT))
      self.outputs.append((self.player.get_number(),chosen_movement_action))
      
    # bomb decisions
    
    bomb_laid = False
    
    if self.game_map.tile_has_bomb(current_tile):
      # should I throw?
      
      if self.player.can_throw() and max(escape_direction_ratings) == 0:
        self.outputs.append((self.player.get_number(),PlayerKeyMaps.ACTION_BOMB_DOUBLE))
    elif self.player.get_bombs_left() > 0 and (self.player.can_throw() or self.game_map.get_danger_value(current_tile) > 2000 and max(escape_direction_ratings) > 0): 
      # should I lay bomb?
      
      chance_to_put_bomb = 100    # one in how many
      
      players_near = self.players_nearby()
      
      if players_near[0] > 0 and players_near[1] == 0:  # enemy nearby and no ally nearby
        chance_to_put_bomb = 5
      else:
        block_tile_ratio = self.game_map.get_number_of_block_tiles() / float(GameMap.MAP_WIDTH * GameMap.MAP_HEIGHT)

        if block_tile_ratio < 0.4:   # if there is not many tiles left, put bombs more often
          chance_to_put_bomb = 80
        elif block_tile_ratio < 0.2:
          chance_to_put_bomb = 20
      
      number_of_block_neighbours = self.number_of_blocks_next_to_tile(current_tile)
     
      if number_of_block_neighbours == 1:
        chance_to_put_bomb = 3
      elif number_of_block_neighbours == 2 or number_of_block_neighbours == 3:
        chance_to_put_bomb = 2
      
      do_lay_bomb = random.randint(0,chance_to_put_bomb) == 0
      
      if do_lay_bomb:
        bomb_laid = True
        
        if random.randint(0,2) == 0 and self.should_lay_multibomb(chosen_movement_action):  # lay a single bomb or multibomb?
          self.outputs.append((self.player.get_number(),PlayerKeyMaps.ACTION_BOMB_DOUBLE))
        else:
          self.outputs.append((self.player.get_number(),PlayerKeyMaps.ACTION_BOMB))
  
    # should I box?
    
    if self.player.can_box() and not self.player.detonator_is_active():
      if trapped or self.game_map.tile_has_bomb(self.player.get_forward_tile_position()):
        self.outputs.append((self.player.get_number(),PlayerKeyMaps.ACTION_SPECIAL))
  
    if bomb_laid:   # if bomb was laid, the outputs must be recomputed fast in order to prevent laying bombs to other tiles
      self.recompute_compute_actions_on = current_time + 10
    else:
      self.recompute_compute_actions_on = current_time + random.randint(AI.REPEAT_ACTIONS[0],AI.REPEAT_ACTIONS[1])

    # should I detonate the detonator?
    
    if self.player.detonator_is_active():
      if random.randint(0,2) == 0 and self.game_map.get_danger_value(current_tile) >= GameMap.SAFE_DANGER_VALUE:
        self.outputs.append((self.player.get_number(),PlayerKeyMaps.ACTION_SPECIAL))
  
    return self.outputs

  #----------------------------------------------------------------------------

  def should_lay_multibomb(self, movement_action):
    if self.player.can_throw():    # multibomb not possible with throwing glove
      return False
    
    multibomb_count = self.player.get_multibomb_count()
    
    if multibomb_count <= 1:       # multibomb not possible
      return False

    current_tile = self.player.get_tile_position()

    player_direction = movement_action if movement_action != None else self.player.get_direction_number()

    # by laying multibomb one of the escape routes will be cut off, let's check
    # if there would be any escape routes left

    escape_direction_ratings = list(self.rate_bomb_escape_directions(current_tile))
    escape_direction_ratings[player_direction] = 0

    if max(escape_direction_ratings) == 0:
      return False

    direction_vector = self.player.get_direction_vector()

    for i in range(multibomb_count):
      if not self.game_map.tile_is_walkable(current_tile) or not self.game_map.tile_is_withing_map(current_tile):
        break

      if self.game_map.get_danger_value(current_tile) < 3000 or self.game_map.tile_has_lava(current_tile):
        return False

      current_tile = (current_tile[0] + direction_vector[0],current_tile[1] + direction_vector[1])

    return True

#==============================================================================
    
## Parses a "WIDTHxHEIGHT" string from the settings file into a resolution tuple.

def parse_resolution(value_string):
  helper_tuple = value_string.split("x")
  return (int(helper_tuple[0]),int(helper_tuple[1]))

## Parses a boolean the way save_to_string() writes it.

def parse_bool(value_string):
  return True if value_string == "True" else False

class Settings(StringSerializable):
  POSSIBLE_SCREEN_RESOLUTIONS = (
    (960,720),
    (1024,768),
    (1280,720),
    (1280,1024),
    (1366,768),
    (1680,1050),
    (1920,1080)
    )
  
  SOUND_VOLUME_THRESHOLD = 0.01
  CONTROL_MAPPING_DELIMITER = "CONTROL MAPPING"

  ## Maps a key in the settings file to (attribute name, value parser).
  SETTING_PARSERS = {
    "sound volume":      ("sound_volume",float),
    "music volume":      ("music_volume",float),
    "screen resolution": ("screen_resolution",parse_resolution),
    "fullscreen":        ("fullscreen",parse_bool),
    "control by mouse":  ("control_by_mouse",parse_bool)
    }
  
  #----------------------------------------------------------------------------

  def __init__(self, player_key_maps):
    self.player_key_maps = player_key_maps
    self.reset()

  #----------------------------------------------------------------------------
         
  def reset(self):
    self.sound_volume = 0.7
    self.music_volume = 0.2
    self.screen_resolution = Settings.POSSIBLE_SCREEN_RESOLUTIONS[0]
    self.fullscreen = False
    self.control_by_mouse = False
    self.player_key_maps.reset()

  #----------------------------------------------------------------------------

  def save_to_string(self):
    result = ""
    
    result += "sound volume: " + str(self.sound_volume) + "\n"
    result += "music volume: " + str(self.music_volume) + "\n"
    result += "screen resolution: " + str(self.screen_resolution[0]) + "x" + str(self.screen_resolution[1]) + "\n"
    result += "fullscreen: " + str(self.fullscreen) + "\n"
    result += "control by mouse: " + str(self.control_by_mouse) + "\n"
    result += Settings.CONTROL_MAPPING_DELIMITER + "\n"
    
    result += self.player_key_maps.save_to_string() + "\n"

    result += Settings.CONTROL_MAPPING_DELIMITER + "\n"
    
    return result

  #----------------------------------------------------------------------------
    
  def load_from_string(self, input_string):
    self.reset()
    
    helper_position = input_string.find(Settings.CONTROL_MAPPING_DELIMITER)
    
    if helper_position >= 0:
      helper_position1 = helper_position + len(Settings.CONTROL_MAPPING_DELIMITER)
      helper_position2 = input_string.find(Settings.CONTROL_MAPPING_DELIMITER,helper_position1)

      debug_log("loading control mapping")

      settings_string = input_string[helper_position1:helper_position2].lstrip().rstrip()
      self.player_key_maps.load_from_string(settings_string)

      input_string = input_string[:helper_position] + input_string[helper_position2 + len(Settings.CONTROL_MAPPING_DELIMITER):]
    
    lines = input_string.split("\n")
    
    for line in lines:
      helper_position = line.find(":")
      
      if helper_position < 0:
        continue
      
      key_string = line[:helper_position]
      value_string = line[helper_position + 1:].lstrip().rstrip()
      
      if key_string in Settings.SETTING_PARSERS:
        attribute_name, parse_value = Settings.SETTING_PARSERS[key_string]
        setattr(self,attribute_name,parse_value(value_string))

  #----------------------------------------------------------------------------
    
  def sound_is_on(self):
    return self.sound_volume > Settings.SOUND_VOLUME_THRESHOLD

  #----------------------------------------------------------------------------
  
  def music_is_on(self):
    return self.music_volume > Settings.SOUND_VOLUME_THRESHOLD

  #----------------------------------------------------------------------------
   
  def current_resolution_index(self):
    return next((i for i in range(len(Settings.POSSIBLE_SCREEN_RESOLUTIONS)) if self.screen_resolution == Settings.POSSIBLE_SCREEN_RESOLUTIONS[i]),0)

#==============================================================================
    
class Game(object):    
  # colors used for players and teams
  COLOR_WHITE = 0
  COLOR_BLACK = 1
  COLOR_RED = 2
  COLOR_BLUE = 3
  COLOR_GREEN = 4
  COLOR_CYAN = 5
  COLOR_YELLOW = 6
  COLOR_ORANGE = 7
  COLOR_BROWN = 8
  COLOR_PURPLE = 9

  COLOR_NAMES = [
    "white",
    "black",
    "red",
    "blue",
    "green",
    "cyan",
    "yellow",
    "orange",
    "brown",
    "purple"
    ]
    
  STATE_PLAYING = 0
  STATE_EXIT = 1
  STATE_MENU_MAIN = 2
  STATE_MENU_SETTINGS = 3
  STATE_MENU_ABOUT = 4
  STATE_MENU_PLAY_SETUP = 5
  STATE_MENU_MAP_SELECT = 6
  STATE_MENU_CONTROL_SETTINGS = 7
  STATE_MENU_PLAY = 8
  STATE_MENU_RESULTS = 9
  STATE_GAME_STARTED = 10
  STATE_MENU_TUTORIAL = 11
  
  CHEAT_PARTY = 0
  CHEAT_ALL_ITEMS = 1
  CHEAT_PLAYER_IMMORTAL = 2
  
  VERSION_STR = "0.95"
  
  NUMBER_OF_CONTROLLED_PLAYERS = 4    ##< maximum number of non-AI players on one PC
  
  RESOURCE_PATH = "resources"
  MAP_PATH = "maps"
  SETTINGS_FILE_PATH = "settings.txt"

  #----------------------------------------------------------------------------
  
  def __init__(self):
    check_pygame_version()
    
    pygame.mixer.pre_init(22050,-16,2,512)   # set smaller audio buffer size to prevent audio lag
    pygame.init()
    pygame.font.init()
    pygame.mixer.init()
    
    self.frame_number = 0
    
    self.player_key_maps = PlayerKeyMaps()
    
    self.settings = Settings(self.player_key_maps)
    
    self.game_number = 0
    
    if os.path.isfile(Game.SETTINGS_FILE_PATH):
      debug_log("loading settings from file " + Game.SETTINGS_FILE_PATH)
      
      self.settings.load_from_file(Game.SETTINGS_FILE_PATH)
 
    self.settings.save_to_file(Game.SETTINGS_FILE_PATH)  # save the reformatted settings file (or create a new one)
    
    pygame.display.set_caption("Bombman")
    
    self.renderer = Renderer()
    self.apply_screen_settings()
    
    self.sound_player = SoundPlayer()
    self.sound_player.change_music()
    self.apply_sound_settings()
    
    self.apply_other_settings()
             
    self.map_name = ""
    self.random_map_selection = False
    self.current_map_name = None
    self.restart_current_game = False
    self.round_start_kill_counts = [0 for i in range(10)]
    self.round_start_win_counts = [0 for i in range(10)]
    self.game_map = None
    
    self.play_setup = PlaySetup()
    
    self.menu_main = MainMenu(self.sound_player)
    self.menu_settings = SettingsMenu(self.sound_player,self.settings,self)
    self.menu_about = AboutMenu(self.sound_player)
    self.menu_tutorial = TutorialMenu(self.sound_player,self.player_key_maps)
    self.menu_play_setup = PlaySetupMenu(self.sound_player,self.play_setup)
    self.menu_map_select = MapSelectMenu(self.sound_player)
    self.menu_play = PlayMenu(self.sound_player)
    self.menu_controls = ControlsMenu(self.sound_player,self.player_key_maps,self)
    self.menu_results = ResultMenu(self.sound_player)
    
    self.ais = []
    
    self.state = Game.STATE_MENU_MAIN

    self.immortal_players_numbers = []
    self.active_cheats = set()

  #----------------------------------------------------------------------------

  def deactivate_all_cheats(self):
    self.active_cheats = set()

    debug_log("all cheats deactivated")

  #----------------------------------------------------------------------------
      
  def activate_cheat(self, what_cheat):
    self.active_cheats.add(what_cheat)
    
    debug_log("cheat activated")

  #----------------------------------------------------------------------------
    
  def deactivate_cheat(self, what_cheat):
    if what_cheat in self.active_cheats:
      self.active_cheats.remove(what_cheat)

  #----------------------------------------------------------------------------

  def cheat_is_active(self, what_cheat):
    return what_cheat in self.active_cheats

  #----------------------------------------------------------------------------

  def get_player_key_maps(self):
    return self.player_key_maps

  #----------------------------------------------------------------------------

  def get_settings(self):
    return self.settings

  #----------------------------------------------------------------------------

  def apply_screen_settings(self):
    display_flags = 0
    
    if self.settings.fullscreen:
      display_flags += pygame.FULLSCREEN
 
    self.screen = pygame.display.set_mode(self.settings.screen_resolution,display_flags)
    
    screen_center = (Renderer.get_screen_size()[0] // 2,Renderer.get_screen_size()[1] // 2)
    pygame.mouse.set_pos(screen_center)
    
    self.renderer.update_screen_info()

  #----------------------------------------------------------------------------
  
  def apply_sound_settings(self):
    self.sound_player.set_music_volume(self.settings.music_volume)
    self.sound_player.set_sound_volume(self.settings.sound_volume)

  #----------------------------------------------------------------------------
  
  def apply_other_settings(self):
    self.player_key_maps.allow_control_by_mouse(self.settings.control_by_mouse)

  #----------------------------------------------------------------------------
  
  def save_settings(self):
    self.settings.save_to_file(Game.SETTINGS_FILE_PATH)

  #----------------------------------------------------------------------------

  def __check_cheat(self, cheat_string, cheat = None):
    if self.player_key_maps.string_was_typed(cheat_string):
      if cheat != None:
        self.activate_cheat(cheat)
      else:
        self.deactivate_all_cheats()

      self.player_key_maps.clear_typing_buffer()

  #----------------------------------------------------------------------------

  ## Manages the menu actions and sets self.active_menu.

  def manage_menus(self):
    new_state = self.state
    prevent_input_processing = False
    
    # cheack if any cheat was typed:
    self.__check_cheat("party",Game.CHEAT_PARTY)
    self.__check_cheat("herecomedatboi",Game.CHEAT_ALL_ITEMS)
    self.__check_cheat("leeeroy",Game.CHEAT_PLAYER_IMMORTAL)
    self.__check_cheat("revert")

    self.player_key_maps.get_current_actions()       # this has to be called in order for player_key_maps to update mouse controls properly
      
    # ================ MAIN MENU =================
    if self.state == Game.STATE_MENU_MAIN: 
      self.active_menu = self.menu_main
      
      if self.active_menu.get_state() == Menu.MENU_STATE_CONFIRM:
        new_state = [
          Game.STATE_MENU_PLAY_SETUP,
          Game.STATE_MENU_SETTINGS,
          Game.STATE_MENU_TUTORIAL,
          Game.STATE_MENU_ABOUT,
          Game.STATE_EXIT
          ] [self.active_menu.get_selected_item()[0]]

       # ================ PLAY MENU =================
    elif self.state == Game.STATE_MENU_PLAY:
      self.active_menu = self.menu_play

      if self.active_menu.get_state() == Menu.MENU_STATE_CANCEL:
        new_state = Game.STATE_PLAYING

      elif self.active_menu.get_state() == Menu.MENU_STATE_CONFIRM:
        if self.active_menu.get_selected_item() == (0,0):
          new_state = Game.STATE_PLAYING

          for player in self.game_map.get_players():
            player.wait_for_bomb_action_release()

        elif self.active_menu.get_selected_item() == (1,0):
          self.restart_current_game = True
          new_state = Game.STATE_GAME_STARTED

        elif self.active_menu.get_selected_item() == (2,0):
          new_state = Game.STATE_MENU_MAIN
          self.sound_player.change_music()
          self.deactivate_all_cheats()

    # ============== SETTINGS MENU ===============
    elif self.state == Game.STATE_MENU_SETTINGS: 
      self.active_menu = self.menu_settings
      
      if self.active_menu.get_state() == Menu.MENU_STATE_CANCEL:
        new_state = Game.STATE_MENU_MAIN
      elif self.active_menu.get_state() == Menu.MENU_STATE_CONFIRM:
        if self.active_menu.get_selected_item() == (5,0):
          new_state = Game.STATE_MENU_CONTROL_SETTINGS
        elif self.active_menu.get_selected_item() == (7,0):
          new_state = Game.STATE_MENU_MAIN

    # ========== CONTROL SETTINGS MENU ===========
    elif self.state == Game.STATE_MENU_CONTROL_SETTINGS:
      self.active_menu = self.menu_controls
      self.active_menu.update(self.player_key_maps)    # needs to be called to scan for pressed keys
      
      if self.active_menu.get_state() == Menu.MENU_STATE_CANCEL:
        new_state = Game.STATE_MENU_SETTINGS
      elif self.active_menu.get_state() == Menu.MENU_STATE_CONFIRM:
        if self.active_menu.get_selected_item() == (0,0):
          new_state = Game.STATE_MENU_SETTINGS
        
    # =============== TUTORIAL MENU ===============
    elif self.state == Game.STATE_MENU_TUTORIAL:
      self.active_menu = self.menu_tutorial
      self.active_menu.update_text()    # the key mapping may have changed in the meantime

      if self.active_menu.get_state() in (Menu.MENU_STATE_CONFIRM,Menu.MENU_STATE_CANCEL):
        new_state = Game.STATE_MENU_MAIN

    # ================ ABOUT MENU =================
    elif self.state == Game.STATE_MENU_ABOUT: 
      self.active_menu = self.menu_about
      
      if self.active_menu.get_state() in (Menu.MENU_STATE_CONFIRM,Menu.MENU_STATE_CANCEL):
        new_state = Game.STATE_MENU_MAIN
    
    # ============== PLAY SETUP MENU ==============
    elif self.state == Game.STATE_MENU_PLAY_SETUP: 
      self.active_menu = self.menu_play_setup
      
      if self.active_menu.get_state() == Menu.MENU_STATE_CANCEL:
        new_state = Game.STATE_MENU_MAIN
      elif self.active_menu.get_state() == Menu.MENU_STATE_CONFIRM:
        if self.active_menu.get_selected_item() == (0,1):
          new_state = Game.STATE_MENU_MAP_SELECT
        elif self.active_menu.get_selected_item() == (0,0):
          new_state = Game.STATE_MENU_MAIN
    
    # ============== MAP SELECT MENU ==============
    elif self.state == Game.STATE_MENU_MAP_SELECT:
      self.active_menu = self.menu_map_select
      
      if self.active_menu.get_state() == Menu.MENU_STATE_CANCEL:
        new_state = Game.STATE_MENU_PLAY_SETUP
      elif self.active_menu.get_state() == Menu.MENU_STATE_CONFIRM:
        self.map_name = self.active_menu.get_selected_map_name()
        self.random_map_selection = self.active_menu.random_was_selected()
        self.game_number = 1     # first game
        new_state = Game.STATE_GAME_STARTED
        
        self.deactivate_cheat(Game.CHEAT_PARTY)
    
    # ================ RESULT MENU ================
    elif self.state == Game.STATE_MENU_RESULTS:
      self.active_menu = self.menu_results
    
      if self.active_menu.get_state() in (Menu.MENU_STATE_CONFIRM,Menu.MENU_STATE_CANCEL):
        new_state = Game.STATE_MENU_MAIN
      
    if new_state != self.state:  # going to new state
      self.state = new_state
      self.active_menu.leaving()
    
    self.active_menu.process_inputs(self.player_key_maps.get_current_actions())

  #----------------------------------------------------------------------------

  def acknowledge_wins(self, winner_team_number, players):
    for player in players:
      if player.get_team_number() == winner_team_number:
        player.set_wins(player.get_wins() + 1)    

  #----------------------------------------------------------------------------

  def run(self):
    time_before = pygame.time.get_ticks()

    show_fps_in = 0
    pygame_clock = pygame.time.Clock()

    while True:                                  # main loop
      profiler.measure_start("main loop")
      
      dt = min(pygame.time.get_ticks() - time_before,100)
      time_before = pygame.time.get_ticks()

      pygame_events = []

      for event in pygame.event.get():
        if event.type == pygame.QUIT:
          self.state = Game.STATE_EXIT
        
        pygame_events.append(event)

      self.player_key_maps.process_pygame_events(pygame_events,self.frame_number)

      if self.state == Game.STATE_PLAYING:
        self.renderer.process_animation_events(self.game_map.get_and_clear_animation_events()) # play animations
        self.sound_player.process_events(self.game_map.get_and_clear_sound_events())           # play sounds
        
        profiler.measure_start("map rend.")
        self.screen.blit(self.renderer.render_map(self.game_map,self.player_key_maps),(0,0)) 
        profiler.measure_stop("map rend.")
        
        profiler.measure_start("sim.")
        self.simulation_step(dt)
        profiler.measure_stop("sim.")
        
        if self.game_map.get_state() == GameMap.STATE_GAME_OVER:
          self.game_number += 1
          
          if self.game_number > self.play_setup.get_number_of_games():
            previous_winner = self.game_map.get_winner_team()
            self.acknowledge_wins(previous_winner,self.game_map.get_players())
            self.menu_results.set_results(self.game_map.get_players())
            self.game_map = None
            self.state = Game.STATE_MENU_RESULTS   # show final results
            self.deactivate_all_cheats()
          else:
            self.state = Game.STATE_GAME_STARTED   # new game
      
      elif self.state == Game.STATE_GAME_STARTED:
        debug_log("starting game " + str(self.game_number))

        restart_current_game = self.restart_current_game

        if restart_current_game:
          # Restore the statistics saved at the beginning of this round.
          previous_winner = -1
          kill_counts = self.round_start_kill_counts[:]
          win_counts = self.round_start_win_counts[:]
          self.restart_current_game = False
        else:
          previous_winner = -1

          if self.game_number != 1 and self.game_map is not None:
            previous_winner = self.game_map.get_winner_team()

          kill_counts = [0 for i in range(10)]
          win_counts = [0 for i in range(10)]

          if self.game_map is not None:
            for player in self.game_map.get_players():
              kill_counts[player.get_number()] = player.get_kills()
              win_counts[player.get_number()] = player.get_wins()

        if restart_current_game:
          map_name_to_load = self.current_map_name
        elif self.random_map_selection:
          map_name_to_load = self.menu_map_select.get_random_map_name(self.current_map_name)
        else:
          map_name_to_load = self.map_name

        self.current_map_name = map_name_to_load

        with open(os.path.join(Game.MAP_PATH, map_name_to_load)) as map_file:
          map_data = map_file.read()
          self.game_map = GameMap(
              map_data,
              self.play_setup,
              RoundInfo(self.game_number, self.play_setup.get_number_of_games()),
              self.cheat_is_active(Game.CHEAT_ALL_ITEMS)
          )

        player_slots = self.play_setup.get_slots()

        if self.cheat_is_active(Game.CHEAT_PLAYER_IMMORTAL):
          self.immortal_players_numbers = []

          for i in range(len(player_slots)):
            if player_slots[i] != None and player_slots[i][0] >= 0:
              self.immortal_players_numbers.append(i)

        self.ais = []

        for i in range(len(player_slots)):
          if player_slots[i] != None and player_slots[i][0] < 0:
            self.ais.append(AI(self.game_map.get_players_by_numbers()[i], self.game_map))

        for player in self.game_map.get_players():
          player.set_kills(kill_counts[player.get_number()])
          player.set_wins(win_counts[player.get_number()])

        self.acknowledge_wins(previous_winner, self.game_map.get_players())

        # Save the scores at the beginning of this round.
        self.round_start_kill_counts = [0 for i in range(10)]
        self.round_start_win_counts = [0 for i in range(10)]

        for player in self.game_map.get_players():
          player_number = player.get_number()
          self.round_start_kill_counts[player_number] = player.get_kills()
          self.round_start_win_counts[player_number] = player.get_wins()

        self.sound_player.change_music()
        self.state = Game.STATE_PLAYING
      elif self.state == Game.STATE_EXIT:
        break
      else:   # in menu
        self.manage_menus()

        profiler.measure_start("menu rend.")
        self.screen.blit(self.renderer.render_menu(self.active_menu, self), (0, 0))
        profiler.measure_stop("menu rend.")

      pygame.display.flip()
      pygame_clock.tick()

      if show_fps_in <= 0:
        if DEBUG_FPS:
          debug_log("fps: " + str(pygame_clock.get_fps()))

        show_fps_in = 255
      else:
        show_fps_in -= 1
        
      self.frame_number += 1
      
      profiler.measure_stop("main loop")
      
      if DEBUG_PROFILING:
        debug_log(profiler.get_profile_string())
        profiler.end_of_frame()

  #----------------------------------------------------------------------------

  ## Filters a list of performed actions so that there are no actions of
  #  human players that are not participating in the game.

  def filter_out_disallowed_actions(self, actions):
    player_slots = self.play_setup.get_slots()
    result = list(filter(lambda a: (player_slots[a[0]] != None and player_slots[a[0]][0] >=0) or (a[1] == PlayerKeyMaps.ACTION_MENU), actions))
    return result

  #----------------------------------------------------------------------------

  def simulation_step(self, dt):
    actions_being_performed = self.filter_out_disallowed_actions(self.player_key_maps.get_current_actions())
    
    for action in actions_being_performed:
      if action[0] == -1:                                # menu key pressed
        self.state = Game.STATE_MENU_PLAY
        return
    
    profiler.measure_start("sim. AIs")
    
    for i in range(len(self.ais)):
      actions_being_performed = actions_being_performed + self.ais[i].play()
      
    profiler.measure_stop("sim. AIs")
    
    players = self.game_map.get_players()

    profiler.measure_start("sim. inputs")
    
    for player in players:
      player.react_to_inputs(actions_being_performed,dt,self.game_map)
      
    profiler.measure_stop("sim. inputs")
      
    profiler.measure_start("sim. map update")
    
    self.game_map.update(dt,self.immortal_players_numbers)
    
    profiler.measure_stop("sim. map update")

  #----------------------------------------------------------------------------

  ## Sets up a test game for debugging, so that the menus can be avoided.
 
  def setup_test_game(self, setup_number = 0):
    if setup_number == 0:
      self.map_name = "classic"
      self.random_map_selection = False
      self.game_number = 1
      self.state = Game.STATE_GAME_STARTED
    elif setup_number == 1:
      self.play_setup.player_slots = [(-1,i) for i in range(10)]
      self.random_map_selection = True
      self.game_number = 1
      self.state = Game.STATE_GAME_STARTED      
    else:
      self.play_setup.player_slots = [((i,i) if i < 4 else None) for i in range(10)]
      self.map_name = "classic"
      self.game_number = 1
      self.state = Game.STATE_GAME_STARTED      

#==============================================================================
    
profiler = Profiler()     # profiler object is global, for simple access

if __name__ == "__main__":
  game = Game()

  if len(sys.argv) > 1: 
    if "--test" in sys.argv:       # allows to quickly init a game
      game.setup_test_game(0)
    elif "--test2" in sys.argv:
      game.setup_test_game(1)
    elif "--test3" in sys.argv:
      game.setup_test_game(2)

  game.run()
