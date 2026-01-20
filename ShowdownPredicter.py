#imports
import copy
import json
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from uuid import uuid4
from fastapi import FastAPI, HTTPException

app = FastAPI()

#reads moves using json
with open('moves.json', 'r') as f:
    moves_data = json.load(f)


#type chart
typechart = {
    "fire": {"fire": 0.5, "grass": 2.0, "water": 0.5, "ice": 2.0, "bug": 2.0, "steel": 2.0, "rock": 0.5, "dragon": 0.5},
    "water": {"water": 0.5, "fire": 2.0, "grass": 0.5, "ground": 2.0, "rock": 2.0, "dragon": 0.5},
    "grass": {"grass": 0.5, "water": 2.0, "fire": 0.5, "poison": 0.5, "ground": 2.0, "rock": 2.0, "bug": 0.5, "dragon": 0.5, "flying": 0.5, "steel": 0.5},
    "electric": {"water": 2.0, "grass": 0.5, "electric": 0.5,"flying": 2.0, "ground": 0.0, "dragon": 0.5},
    "ice": {"fire": 0.5,"grass": 2.0, "water": 0.5, "ice": 0.5, "flying": 2.0, "ground": 2.0, "dragon": 2.0, "steel": 0.5},
    "fighting": {"normal": 2.0, "ice": 2.0, "rock": 2.0, "dark": 2.0, "steel": 2.0, "poison": 0.5, "psychic": 0.5, "flying": 0.5, "bug": 0.5, "fairy": 0.5},
    "poison": {"grass": 2.0, "fairy": 2.0, "steel": 0.0, "poison": 0.5, "ground": 0.5, "rock": 0.5, "ghost": 0.5},
    "ground": {"fire": 2.0, "electric": 2.0, "grass": 0.5, "bug": 0.5, "rock": 2.0, "flying": 0.0, "steel": 2.0},
    "flying": {"grass": 2.0, "fighting": 2.0, "bug": 2.0, "electric": 0.5, "rock": 0.5, "steel": 0.5},
    "psychic": {"fighting": 2.0, "poison": 2.0, "psychic": 0.5, "dark": 0.0, "steel": 0.5},
    "bug": {"grass": 2.0, "psychic": 2.0, "dark": 2.0, "fire": 0.5, "fighting": 0.5, "poison": 0.5, "flying": 0.5, "ghost": 0.5, "fairy": 0.5, "steel": 0.5},
    "rock": {"fire": 2.0, "ice": 2.0, "flying": 2.0, "bug": 2.0, "fighting": 0.5, "ground": 0.5, "steel": 0.5},
    "ghost": {"psychic": 2.0, "ghost": 2.0, "dark": 0.5, "normal": 0.0},
    "dragon": {"dragon": 2.0, "fairy": 0.0, "steel": 0.5},
    "dark": {"psychic": 2.0, "ghost": 2.0, "fighting": 0.5, "dark": 0.5, "fairy": 0.5},
    "fairy": {"fighting": 2.0, "dragon": 2.0, "dark": 2.0, "fire": 0.5, "poison": 0.5, "steel": 0.5},
    "steel": {"fairy": 2.0, "ice": 2.0, "rock": 2.0, "fire": 0.5, "water": 0.5, "electric": 0.5, "steel": 0.5},
    "normal": {"rock": 0.5, "steel": 0.5, "ghost": 0.0},
    }
#TODO code accuracy/evasion
#TODO code sleep talk, rage fist, glaive rush, weight based moves, dire claw, shed tail, endure, spirit shackle, revival blessing, crit, transform, copycat, yawn
#TODO code terrain effects

class BattleState:
    def __init__(self, player, opponent):
        self.phase = "awaiting_moves"
        self.player = player
        self.opponent = opponent

        self.player.active().firstturnin=True
        self.opponent.active().firstturnin=True

        self.move_plan = []      # list of planned actions
        self.plan_index = 0      # which step we're on
        self.plan_score = None   # evaluation score
        self.force_recalc = True # start by planning

        self.pending_player_move = None
        self.pending_opponent_move = None

        self.turnstep = None
        self.damage_done = 0
        self.move_used = None

        self.fieldEffects={}

class PokemonModel(BaseModel):
    name: str
    hp: int
    maxhp: int
    maxspeed: int
    attack: int
    spattack: int
    defense: int
    spdefense: int
    type1: str
    type2: Optional[str] = None
    moves: List[str] = []
    atkboost: int = 0
    spaboost: int = 0
    defboost: int = 0
    spdefboost: int = 0
    spdboost: int = 0
    status: Optional[str] = None
    othereffects: List[str] = []
    charging_move: Optional[str] = None
    invincible: bool = False
    protectingTurns: int = 0
    roosting: bool = False
    previousmove: Optional[str] = None
    firstturnin: bool = False
    substitutehp: int = -1

class TeamModel(BaseModel):
    pokemon: List[PokemonModel]
    activeIndex: int = 0
    hazards: dict = {}
    screens: dict = {}
    wishing: List[int] = [-1,0]
    healingwish: bool = False
    futuresight: List[Optional[int]] = [-1,None]
    tailwind: int = 0

class TurnRequest(BaseModel):
    lookahead_turns: int = Field(ge=1, le=6)

class OpponentMoveRequest(BaseModel):
    did_switch: bool
    switchIndex: Optional[int] = None
    switchPokemon: Optional[PokemonModel] = None
    move_name: str

class SwitchRequest(BaseModel):
    switchIndex: int

#creates team class
class Team:
    #Accepts parameter as a list of pokemon objects, declares active pokemon as first one
    def __init__(self, pokemon):
        self.pokemon=pokemon
        self.activeIndex=0
        self.availablepokemon=len(pokemon)
        self.hazards={}
        self.screens={}
        self.wishing=[-1,0]
        self.healingwish=False
        self.futuresight=[-1,None]
        self.tailwind=0

        for mon in self.pokemon:
            mon.team = self

    #active method returns active pokemon
    def active(self):
        return self.pokemon[self.activeIndex]
    
    def switch(self,switchIndex,defender,fieldEffects):
        #clears boosts and other effects
        self.active().atkboost=0
        self.active().spaboost=0
        self.active().spdefboost=0
        self.active().defboost=0
        self.active().spdboost=0
        self.active().othereffects={}
        self.active().statuscounter=0
        self.active().previousmove=None
        self.active().substitutehp=-1
        if defender.othereffects.get("Binded",0)>0:
            defender.othereffects["Binded"]=0
        #changes active index to new index
        self.activeIndex=switchIndex
        self.active().firstturnin=True
        if self.active().type1=="poison" or self.active().type2=="poison":
            self.hazards["Toxic Spikes"]=0
        #entry hazards
        if self.hazards.get("Spikes",0) > 0 and (self.active().type1!="flying" and self.active().type2!="flying"):
            if self.hazards.get("Spikes")==1:
                self.active().hp=min(0,self.active().hp-1/8*self.active().maxhp)
            elif self.hazards.get("Spikes")==2:
                self.active().hp=min(0,self.active().hp-1/6*self.active().maxhp)
            elif self.hazards.get("Spikes")==3:
                self.active().hp=min(0,self.active().hp-1/4*self.active().maxhp)
        if self.hazards.get("Stealth Rocks",0) > 0:
            rock_weakness=1.0
            rock_weakness*=typechart["rock"].get(self.active().type1,1.0)
            if self.active().type2:
                rock_weakness*=typechart["rock"].get(self.active().type2,1.0)
            self.active().hp=min(0,self.active().hp-1/8*rock_weakness*self.active().maxhp)
        if self.hazards.get("Toxic Spikes",0)>0 and (self.active().type1 not in ["flying","steel"] and self.active().type2 not in ["flying","steel"]) and self.active().status==None and fieldEffects.get("Misty Terrain",0)==0:
            if self.hazards.get("Toxic Spikes")==1:
                self.active().status="Poison"
            if self.hazards.get("Toxic Spikes")==2:
                self.active().status="Badly Poisoned"
        if self.hazards.get("Sticky Web",0)>0 and (self.active().type1!="flying" and self.active().type2!="flying"):
            self.active().spdboost-=1
    
    def validswitches(self):
        #returns indices of pokemon able to be switched in
        return [i for i,pkmn in enumerate(self.pokemon) if pkmn.hp>0 and pkmn!=self.active()]
    
    def alivePokemon(self):
        return len([i for i in self.pokemon if i.hp>0])
    
class Move:
    #Creates move attributes
    def __init__(self, name, power, accuracy, move_type, category, pp, priority=0,twoTurn=False,flinchchance=0,switchmove=False,switchout=False,soundbased=False,minhit=1,maxhit=1):
        self.name = name
        self.power = power
        self.accuracy = accuracy
        self.type = move_type
        self.category = category
        self.pp = pp
        self.priority = priority
        self.twoTurn = twoTurn
        self.flinchchance=flinchchance
        self.switchmove=switchmove
        self.minhit=minhit
        self.maxhit=maxhit
        self.switchout=switchout
        self.soundbased=soundbased

class Pokemon:
    #creates pokemon class setting attributes
    def __init__(self,name,hp,maxspeed,attack,spattack,defense,spdefense,type1,type2=None,moves=[],atkboost=0,spaboost=0,defboost=0,spdefboost=0,spdboost=0,status=None, maxhp=None,othereffects={}):
        self.name=name
        self.hp=hp
        if maxhp:
            self.maxhp=maxhp
        else:
            self.maxhp=hp
        self.type1=type1
        self.type2=type2
        self.maxspeed=maxspeed
        self.attack=attack
        self.spattack=spattack
        self.defense=defense
        self.spdefense=spdefense
        self.moves=moves
        self.atkboost=atkboost
        self.spaboost=spaboost
        self.defboost=defboost
        self.spdefboost=spdefboost
        self.spdboost=spdboost
        self.status=status
        self.statuscounter=0
        self.othereffects=othereffects
        self.charging_move=None
        self.invincible=False
        self.protectingTurns=0
        self.roosting=False
        self.team=None
        self.previousmove=None
        self.firstturnin=False
        self.substitutehp=-1

    #function for player damage dealt
    def doDamage(self,opponent,move,battle,oppmove=None,oppDmg=0,second=False):
        #PP check
        if move.pp <= 0:
            print(f"{self.name} tried to use {move.name}, but it has no PP left!")
            return
        
        #encore check
        if self.othereffects.get("Encore",0)>0 or self.othereffects.get("Raging",0)>0:
            move=self.previousmove

        self.previousmove=move
        
        #status check
        if move.category == "status" and self.othereffects.get("Taunt",0)==0 and ((oppmove.name if oppmove is not None else "")!="Protect" or opponent.protectingTurns>0):
            statusTable(move, self.team, opponent.team, True, battle)
            move.pp -= 1
            damage=0
        else:
            if self.othereffects.get("Taunt",0)>0:
                self.othereffects["Taunt"]+=1
            #sucker punch check
            if move.name in ["sucker punch","thunderclap"] and (second or oppmove.category=="status"):
                damage=0
                move.pp-=1
            else:
                #reduce opp hp
                damage = calculateDamage(self, move, opponent, battle, reducePP=True)
            #accounts for flinching
            if second:
                if (move.name=="counter" and oppmove.category=="physical" if oppmove!=True else True) or (move.name=="mirror coat" and oppmove.category=="special"):
                    damage=2*oppDmg

                if move.name=="avalanche" and (oppmove.category!="status" if oppmove!=None else True):
                    damage*=2

                damage*=(1-oppmove.flinchchance if oppmove !=None else 1)

            if (oppmove.name if oppmove !=None else "")=="protect" and move.name not in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]:
                damage*=(1-(1/3)**opponent.protectingTurns)

            if opponent.substitutehp>-1 and not move.soundbased:
                if opponent.substitutehp-damage<=0:
                    opponent.subtitutehp=-1
                    print(f"{opponent.name}'s substitute broke")
                else:
                    opponent.substitutehp = opponent.substitutehp-damage
                    print(f"{opponent.name}'s substitute took damage for it")
            else:
                opponent.hp = max(0, opponent.hp - damage)

            #confusion check
            if self.othereffects.get("Confusion",0)>0:
                recoil=calculateDamage(self, Move("Recoil",40,100,"Typeless","Physical",99),self, battle,reducePP=True)
                self.hp = max(0,self.hp-int(recoil*0.33))

            #message printing
            if opponent.hp == 0:
                print(f"{self.name} used {move.name}, {opponent.name} fainted!")
            else:
                print(f"{self.name} used {move.name} and dealt {damage} damage. {opponent.name} has {opponent.hp} HP left.")

            
            if ((oppmove.name if oppmove else "")!="protect" or opponent.protectingTurns>0 or move.name in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]):
                #secondary effect check
                secondaryEffectTable(move, damage, self, opponent, True, battle)

        if opponent.othereffects.get("Destiny Bond",0)>0:
            opponent.othereffects["Destiny Bond"]=0
            if opponent.hp==0:
                self.hp=0
                print(f"{self.name} was taken down with {opponent.name}")

        if move.switchout and opponent.substitutehp<0:
            #if move is a switch out move, opp switches
            if opponent.team.alivePokemon()>1:
                oppSwitch()
            else:
                print(f"{opponent.name} cannot switch out as it is the last pokemon left!")
        prevmove=move
        return damage
        
    #function for predicted opponent Damage Dealt
    def takeDamage(self,opponent,battle,reducePP=True):
        #Encore
        if opponent.othereffects.get("Encore",0)>0 or opponent.othereffects.get("Raging",0)>0:
            [opponent.previousmove,min(self.hp,calculateDamage(opponent,opponent.previousmove,self,battle))]
        #checks valid moves
        valid_moves = [move for move in opponent.moves if move.pp > 0]
        if opponent.charging_move!=None:
            return [opponent.charging_move,min(self.hp,calculateDamage(opponent,opponent.charging_move,self,battle))]
        #checks if pp should be reduced
        if reducePP:
            moves_damage=[calculateDamage(opponent,move,self,battle) for move in valid_moves if not move.switchmove and not move.twoTurn]
        else:
            moves_damage=[calculateDamage(opponent,move,self,battle,reducePP=False) for move in valid_moves if not move.switchmove and not move.twoTurn]

        #adds generic 90 base power STAB move(s) using opponent's higher attack stat if no stab move is revealed
        if all(move.type!=opponent.type1 for move in valid_moves)  and len(valid_moves)<4:
            if opponent.attack>opponent.spattack:
                moves_damage.append(calculateDamage(opponent,Move("Generic Move 1", 90, 100, opponent.type1,"Physical",16),self,battle))
            else:
                moves_damage.append(calculateDamage(opponent,Move("Generic Move 1", 90, 100, opponent.type1,"Special",16),self,battle))
        
        if opponent.type2:
            if all(move.type!=opponent.type2 for move in opponent.moves) and len(opponent.moves)<4:
                if opponent.attack>opponent.spattack:
                    moves_damage.append(calculateDamage(opponent,Move("Generic Move 2", 90, 100, opponent.type2,"Physical",16),self,battle))
                else:
                    moves_damage.append(calculateDamage(opponent,Move("Generic Move 2", 90, 100, opponent.type2,"Special",16),self,battle))
        
        #returns move that deals most damage
        used_move=opponent.moves[moves_damage.index(max(moves_damage))] if moves_damage.index(max(moves_damage))<len(opponent.moves) else "Generic Move"
        opponent.previousmove=used_move
        if self.substitutehp>0 and used_move.soundbased==False:
            return [used_move,min(self.substitutehp,max(moves_damage))]
        return [used_move,min(self.hp,max(moves_damage))]
    
def secondaryEffectTable(move,move_damage, attacker, defender, player, battle, printmessages=True):
    move_name=move.name

    #table to apply secondary effects of some moves
    match move_name:
        case "drain punch" | "giga drain" | "leech life" | "horn leech" | "bitter blade" | "matcha gotcha" if attacker.othereffects.get("Heal Block",0)==0:
            attacker.hp = min(attacker.maxhp,attacker.hp+int(0.5 * move_damage))

            if printmessages:
                print(f"{attacker.name} healed to {attacker.hp} HP using {move_name}.")

        case "draining kiss":
            attacker.hp = min(attacker.maxhp,attacker.hp+int(0.75 * move_damage))

            if printmessages:
                print(f"{attacker.name} healed to {attacker.hp} HP using {move_name}.")

        case "draco meteor" | "overheat" | "psycho boost" | "leaf storm" | "fleur cannon":
            attacker.spaboost -= 2

        case "wild charge":
            recoil = int(0.25 * move_damage)
            attacker.hp -= recoil

            if printmessages:
                print(f"{attacker.name} took {recoil} recoil damage from {move_name}.")

        case "brave bird" | "wood hammer" |"flare blitz"|"wave crash"|"double edge":
            recoil = int(0.33 * move_damage)
            attacker.hp -= recoil

            if printmessages:
                print(f"{attacker.name} took {recoil} recoil damage from {move_name}.")


        case "head smash":
            recoil = int(0.5 * move_damage)
            attacker.hp -= recoil

            if printmessages:
                print(f"{attacker.name} took {recoil} recoil damage from {move_name}.")

        case "superpower":
            attacker.atkboost -= 1
            attacker.defboost -= 1

        case "close combat"|"headlong rush"|"dragon ascent"|"armor cannon":
            attacker.defboost -= 1
            attacker.spdefboost -= 1

        case "steel beam":
            recoil = int(0.5 * attacker.maxhp)
            attacker.hp -= recoil

            if printmessages:
                print(f"{attacker.name} took {recoil} recoil damage from Steel Beam.")

        case "salt cure" if defender.substitutehp<=0:
            defender.othereffects["Salt Cure"]=1

        case "whirlpool"|"fire spin"|"wrap"|"bind"|"magma storm"|"sand tomb"|"infestation" if defender.substitutehp<=0:
            defender.othereffects["Binded"]=1

        case "psychic noise":
            defender.othereffects["Heal Block"]=1

        case "scale shot":
            attacker.spdboost+=1
            attacker.defboost-=1

        case "mystical fire"|"spirit break" if defender.substitutehp<=0:
            defender.spaboost-=1

        case "outrage"|"raging fury":
            defender.othereffects["Raging"]=1

        case "make it rain":
            attacker.spaboost-=1

        case "mortal spin":
            attacker.team.hazards={}
            if "leech seed" in attacker.othereffects:
                attacker.othereffects["Leech Seed"]=0
            if "binded" in attacker.othereffects:
                attacker.othereffects["Binded"]=0
            if defender.status==None and defender.substitutehp<=0 and battle.fieldEffects.get("Misty Terrain",0)==0 or (attacker.type1=="flying" or attacker.type2=="flying"):
                defender.status="Poison"

        case "rapid spin":
            attacker.team.hazards={}
            if "leech seed" in attacker.othereffects:
                attacker.othereffects["Leech Seed"]=0
            if "binded" in attacker.othereffects:
                attacker.othereffects["Binded"]=0
            attacker.spdboost+=1

        case "mud shot" | "rock tomb"| "icy wind"|"bulldoze"|"pounce" if defender.substitutehp<=0:
            defender.spdboost-=1

        case "nuzzle" if defender.status==None and defender.substitutehp<=0 and battle.fieldEffects.get("Misty Terrain",0)==0 or (attacker.type1=="flying" or attacker.type2=="flying"):
                defender.status="Paralyze"

        case "firey dance"|"torch song":
            attacker.spaboost+=1

        case "malignant chain" if defender.status==None and defender.substitutehp<=0 and battle.fieldEffects.get("Misty Terrain",0)==0 or (attacker.type1=="flying" or attacker.type2=="flying"):
                defender.status="Badly Poisoned"

        case "ceaseless edge" if defender.team.hazards.get("Spikes",0)<3:
            defender.team.hazards["Spikes"]=defender.team.hazards.get("Spikes",0)+1

            if printmessages:
                print(f"{attacker.name} set up {defender.team["Spikes"]} layers of spikes")

        case "razor shell"|"triple arrows" if defender.substitutehp<=0:
            defender.defboost-=1

        case "luster purge"|"apple acid" if defender.substitutehp<=0:
            defender.spdefboost-=1

        case "psychic fangs"|"brick break" if defender.substitutehp<=0:
            defender.team.screens={}

        case "hyperspace fury" | "clanging scales":
            attacker.defboost-=1

        case "trailblaze" | "aqua step" | "flame charge"|"aura wheel"|"esper wing":
            attacker.spdboost+=1

        case "explosion" | "misty explosion":
            attacker.hp=0
            if printmessages:
                print(f"{attacker.name} fainted due to {move.name}")

        case "supercell slam" | "high jump kick" if move_damage==0:
                attacker.hp=max(0,attacker.hp//2)
                if printmessages:
                    print(f"{attacker.name}'s kept going and crashed they now have {attacker.hp} hp")

        case "sacred fire" if defender.status==None and defender.substitutehp<=0 and battle.fieldEffects.get("Misty Terrain",0)==0 or (attacker.type1=="flying" or attacker.type2=="flying"):
            defender.status="Burn"
            if printmessages:
                print(f"{defender.name} was burned")

        case "future sight" if defender.team.futuresight[0]==-1:
            defender.team.futuresight=[3,attacker]
        
        case "seed flare"|"acid spray" if defender.substitutehp<=0:
            defender.spdefboost-=2

        case "throat chop" if defender.substitutehp<=0:
            defender.othereffects["Throat Chop"]=3
            if printmessages:
                print(f"{defender.name} cannot use sound-based")

        case "diamond storm":
            attacker.defboost+=1

        case "stone axe" if defender.team.hazards.get("Stealth Rocks",0)==0:
            defender.team.hazards["Stealth Rocks"]=1

            if printmessages:
                print(f"{attacker.name} set up stealth rocks")

        case "endeavor" if defender.hp>attacker.hp and defender.type1!="ghost" and defender.type2!="ghost":
            if defender.substitutehp>0:
                if (defender.hp-attacker.hp) >= defender.substitutehp:
                    defender.substitutehp=-1
                else:
                    defender.substitutehp-=(defender.hp-attacker.hp)
            else:
                defender.hp=attacker.hp

            if printmessages:
                print(f"{attacker.name} set its and {defender.name}'s hp to the same")

        case "lunge" if defender.substitutehp<=0:
            defender.atkboost-=1

        case "barb barrage" if defender.status==None and defender.substitutehp>0 and battle.fieldEffects.get("Misty Terrain",0)==0 or (attacker.type1=="flying" or attacker.type2=="flying"):
            defender.status="Poison"

            if printmessages:
                print(f"{defender.name} was poisoned")

        case "hammer arm"|"ice hammer":
            attacker.spdboost-=1

        case "clear smog":
            defender.atkboost,defender.defboost,defender.spaboost,defender.spdboost,defender.spdefboost=0

            if printmessages:
                print(f"{attacker.name} reset all of {defender.names}'s stats")

        case "dynamic punch":
            defender.othereffects["Confusion"]=1

            if printmessages:
                print(f"{defender.name} was confused")

        case "ice spinner":
            for i in ["Electric Terrain","Grassy Terrain","Psychic Terrain","Misty Terrain"]:
                if battle.fieldEffects.get(i,0)>0:
                    battle.fieldEffects[i]=0
                    if printmessages:
                        print(f"{attacker.name} cleared all terrain")

    
    if move.switchmove and move_damage>0:
        if player or printmessages==False:
            bestSwitchAttacker=bestSwitch(attacker.team,defender.team,battle)
            if bestSwitchAttacker>=0:
                attacker.team.switch(bestSwitchAttacker,defender, battle.fieldEffects)

    #caps boosts
    attacker.atkboost = min(6, max(-6, attacker.atkboost))
    attacker.defboost = min(6, max(-6, attacker.defboost))
    attacker.spdefboost = min(6, max(-6, attacker.spdefboost))
    attacker.spaboost = min(6, max(-6, attacker.spaboost))
    attacker.spdboost = min(6, max(-6, attacker.spdboost))
    defender.atkboost = min(6, max(-6, defender.atkboost))
    defender.defboost = min(6, max(-6, defender.defboost))
    defender.spdefboost = min(6, max(-6, defender.spdefboost))
    defender.spaboost = min(6, max(-6, defender.spaboost))
    defender.spdboost = min(6, max(-6, defender.spdboost))

def statusTable(move, attacker_team, defender_team,player, battle, printmessages=True):
    #table to deal with effects of status moves
    if move.pp<=0:
        return
    attacker=attacker_team.active()
    defender=defender_team.active()
    if move.name == "swords dance":
        attacker.atkboost += 2

        if printmessages:
            print(f"{attacker.name}'s Attack rose sharply!")

    elif move.name == "calm mind":  
        attacker.spaboost += 1
        attacker.spdefboost += 1

        if printmessages:
            print(f"{attacker.name}'s Special Attack and Special Defense rose!")

    elif move.name == "nasty plot":
        attacker.spaboost += 2

        if printmessages:
            print(f"{attacker.name}'s Special Attack rose sharply!")

    elif move.name in ["recover","slack off","soft-boiled"] and attacker.othereffects.get("Heal Block",0)==0:
        attacker.hp = min(attacker.maxhp,int(0.5 * attacker.maxhp))

        if printmessages:
            print(f"{attacker.name} healed to {attacker.hp} HP using {move.name}.")

    elif move.name in ["moonlight","synthesis","morning sun"] and attacker.othereffects.get("Heal Block",0)==0:
        if battle.fieldEffects.get("Sun",0)>0:
            healamount=0.66
        elif battle.fieldEffects.get("Rain",0)>0 or battle.fieldEffects.get("Hail",0)>0 or battle.fieldEffects.get("Sandstorm",0)>0:
            healamount=0.25
        else:
            healamount=0.5
        attacker.hp = min(attacker.maxhp,int(healamount * attacker.maxhp))

        if printmessages:
            print(f"{attacker.name} healed to {attacker.hp} HP using {move.name}.")

    elif move.name=="shore up" and attacker.othereffects.get("Heal Block",0)==0:
        if battle.fieldEffects.get("Sandstorm",0)>0:
            healamount=0.66
        else:
            healamount=0.5
        attacker.hp = min(attacker.maxhp,int(healamount * attacker.maxhp))

        if printmessages:
            print(f"{attacker.name} healed to {attacker.hp} HP using {move.name}.")

    elif move.name in ["iron defense","acid armor"]:
        attacker.defboost += 2

        if printmessages:
            print(f"{attacker.name}'s Defense rose sharply!")

    elif move.name == "will-o-wisp" and defender.status is None and defender.type1!="fire" and (defender.type2!="fire" if defender.type2 else True) and defender.substitutehp<=0:
        defender.status = "Burn"

        if printmessages:
            print(f"{defender.name} was burned!")

    elif move.name == "thunder wave" and defender.status is None and defender.type1 not in ["electric", "ground"] and (defender.type2 not in ["electric", "ground"] if defender.type2 else True) and defender.substitutehp<=0:
        defender.status = "Paralyze"

        if printmessages:  
            print(f"{defender.name} was paralyzed!")

    elif move.name == "stun spore" and defender.status is None and defender.type1 not in ["electric","grass"] and (defender.type2 not in ["electric","grass"] if defender.type2 else True) and defender.substitutehp<=0:
        defender.status = "Paralyze"

        if printmessages:
            print(f"{defender.name} was paralyzed")

    elif move.name == "glare" and defender.status is None and defender.type1 != "electric" and (defender.type2 != "electric" if defender.type2 else True) and defender.substitutehp<=0:
        defender.status = "Paralyze"

        if printmessages:
            print(f"{defender.name} was paralyzed")

    elif move.name == "toxic" and defender.status is None and defender.type1 not in ["poison", "steel"] and (defender.type2 not in ["poison", "steel"] if defender.type2 else True) and defender.substitutehp<=0:
        defender.status = "Badly Poisoned"

        if printmessages:  
            print(f"{defender.name} was badly poisoned!")

    elif move.name == "curse" and attacker.type1=="ghost":
        defender.othereffects["Curse"]=1
        attacker.hp = max(0,attacker.hp-int(0.5 * attacker.maxhp))

        if printmessages:
            print(f"{attacker.name} cut down its own HP to place a curse on {defender.name}!")

    elif move.name == "curse":
        attacker.atkboost += 1
        attacker.defboost += 1
        attacker.spdboost -= 1

        if printmessages:
            print(f"{attacker.name}'s Attack and Defense rose, but Speed fell!")

    elif move.name == "dragon dance":
        attacker.atkboost += 1
        attacker.spdboost += 1

        if printmessages:
            print(f"{attacker.name}'s Attack and Speed rose!")
            
    elif move.name == "roost" and attacker.othereffects.get("Heal Block",0)==0:
        attacker.hp = min(attacker.maxhp,int(0.5 * attacker.maxhp))
        #removes flying type
        attacker.roosting=True
        if attacker.type1=="flying":
            attacker.type1=None
        if attacker.type2=="flying":
            attacker.type2=None
        if printmessages:
            print(f"{attacker.name} healed to {attacker.hp} HP using Roost.")

    elif move.name == "bulk up":
        attacker.atkboost += 1
        attacker.defboost += 1

        if printmessages:
            print(f"{attacker.name}'s Attack and Defense rose!")

    elif move.name == "quiver dance":
        attacker.spaboost += 1
        attacker.spdefboost += 1
        attacker.spdboost += 1

        if printmessages:
            print(f"{attacker.name}'s Special Attack, Special Defense, and Speed rose!")

    elif move.name == "leech seed" and defender.type1!="grass" and (defender.type2!="grass" if defender.type2 else True):
        defender.othereffects["Leech Seed"]=1

        if printmessages:
            print(f"{defender.name} was seeded with Leech Seed!")

    elif move.name == "taunt":
        defender.othereffects["Taunt"]=1

        if printmessages:
            print(f"{defender.name} was taunted")

    elif move.name =="spikes" and defender_team.hazards.get("Spikes",0)<3:
        defender_team.hazards["Spikes"]=defender_team.hazards.get("Spikes",0)+1

        if printmessages:
            print(f"{attacker.name} set up {defender_team["Spikes"]} layers of spikes")

    elif move.name == "stealth rock" and defender_team.hazards.get("Stealth Rocks",0)<1:
        defender_team.hazards["Stealth Rocks"]=1

        if printmessages:
            print(f"{attacker.name} set up stealth rocks")
        
    elif move.name == "toxic spikes" and defender_team.hazards.get("Toxic Spikes",0)<2:
        defender_team.hazards["Toxic Spikes"]=defender_team.hazards.get("Toxic Spikes",0)+1

        if printmessages:
            print(f"{attacker.name} set up {defender_team["Toxic Spikes"]} layers of toxic spikes")
        
    elif move.name == "sticky web" and defender_team.hazards.get("Sticky Web",0)<1:
        defender_team.hazards["Sticky Web"]=1

        if printmessages:
            print(f"{attacker.name} set up sticky web")

    elif move.name == "wish":
        #stores turns till wish and damage to heal
        attacker_team.wishing=[1,int(0.5*attacker.maxhp)]

        if printmessages:
            print(f"{attacker.name} made a wish")
    
    elif move.name == "court change":
        attacker_team.hazards,defender_team.hazards=defender_team.hazards,attacker_team.hazards
        attacker_team.screens,defender_team.screens=defender_team.screens,attacker_team.screens
        attacker_team.tailwind,defender_team.tailwind=defender_team.tailwind,defender_team.tailwind

        if printmessages:
            print(f"{attacker.name} swapped Team Effects")

    elif move.name == "defog":
        attacker_team.hazards={}
        defender_team.hazards={}
        for i in ["Electric Terrain","Grassy Terrain","Psychic Terrain","Misty Terrain"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0

        if printmessages:
            print(f"{attacker.name} cleared Team Effects")

    elif move.name == "reflect":
        attacker_team.screens["Reflect"]=5

        print(f"{attacker.name} set up reflect")

    elif move.name=="light screen":
        attacker_team.screens["Light Screen"]=5

        if printmessages:
            print(f"{attacker.name} set up light screen")

    elif move.name=="aurora veil" and battle.fieldEffects.get("Snow",0)>0:
        attacker_team.screens["Aurora Veil"]=5

        if printmessages:
            print(f"{attacker.name} set up aurora veil")

    elif move.name=="rest" and (battle.fieldEffects.get("Electric Terrain",0)==0 and battle.fieldEffects.get("Misty Terrain",0)==0 or (attacker.type1=="flying" or attacker.type2=="flying")):
        attacker.hp=attacker.maxhp
        attacker.status="Sleep"

        if printmessages:
            print(f"{attacker.name} went to sleep and fully healed")

    elif move.name in ["healing wish","lunar dance"]:
        attacker.hp=0
        attacker_team.healingWish=True

        if printmessages:
            print(f"{attacker.name} fainted and made a healing wish")

    elif move.name=="encore" and defender.previousmove!=None:
        defender.othereffects["Encore"]=1

        if printmessages:
            print(f"{defender.name} must do an encore")

    elif move.name=="pain split" and defender.substitutehp<=0:
        averagehp=(attacker.hp+defender.hp)//2
        attacker.hp=min(attacker.maxhp,averagehp)
        defender.hp=min(defender.maxhp,averagehp)
        if printmessages:
            print(f"{attacker.name} and {defender.name} split their pain and now have {attacker.hp} and {defender.hp} HP respectively")

    elif move.name=="trick room":
        if battle.fieldEffects.get("Trick Room",0)==0:
            battle.fieldEffects["Trick Room"]=6
            if printmessages:
                print("The battlefield is twisted by Trick Room!")
        else:
            battle.fieldEffects["Trick Room"]=0
            if printmessages:
                print("The effects of Trick Room wore off!")

    elif move.name=="parting shot":
        defender.atkboost -= 1
        defender.spaboost -= 1

        if printmessages:
            print(f"{defender.name}'s Attack and Special Attack fell!")

    elif move.name=="chilly reception":
        battle.fieldEffects["Snow"]=5
        if printmessages:
            print("A hailstorm started!")

    elif move.name=="growth":
        if battle.fieldEffects.get("Sun",0)>0:
            attacker.atkboost+=2
            attacker.spaboost+=2
            if printmessages:
                print(f"{attacker.name}'s Attack and Special Attack rose sharply!")
        else:
            attacker.atkboost+=1
            attacker.spaboost+=1
            if printmessages:
                print(f"{attacker.name}'s Attack and Special Attack rose!")

    elif move.name=="clangorous soul" and attacker.hp>attacker.maxhp//3:
        attacker.atkboost+=1
        attacker.defboost+=1
        attacker.spaboost+=1   
        attacker.spdefboost+=1
        attacker.spdboost+=1
        attacker.hp-=(attacker.maxhp//3)
        if printmessages:
            print(f"{attacker.name}'s sacrificed {attacker.maxhp//3} hp to raise all their stats!")

    elif move.name in ["agility","rock polish"]:
        attacker.spdboost+=2
        if printmessages:
            print(f"{attacker.name}'s Speed rose sharply!")

    elif move.name=="shell smash":
        attacker.atkboost+=2
        attacker.spaboost+=2
        attacker.spdboost+=2
        attacker.defboost-=1
        attacker.spdefboost-=1
        if printmessages:
            print(f"{attacker.name}'s Attack and Special Attack rose sharply, but Defense and Special Defense fell!")

    elif move.name=="strength sap" and defender.substitutehp<=0:
        defender.atkboost-=1
        if attacker.othereffects.get("Heal Block",0)==0:
            attacker.hp = min(attacker.maxhp,attacker.hp + defender.attack)

            if printmessages:
                print(f"{attacker.name} healed to {attacker.hp} HP using Strength Sap.")

    elif move.name=="charm" and defender.substitutehp<=0:
        defender.atkboost-=2

    elif move.name=="jungle healing" and attacker.othereffects.get("Heal Block",0)==0:
        attacker.hp = min(attacker.maxhp,attacker.hp + int(0.25 * attacker.maxhp))
        if attacker.status:
            attacker.status=None
        if printmessages:
            print(f"{attacker.name} healed to {attacker.hp} HP using Jungle Healing.")

    elif move.name=="belly drum" and attacker.hp>attacker.maxhp//2:
        attacker.atkboost=6
        attacker.hp-=(attacker.maxhp//2)
        if printmessages:
            print(f"{attacker.name}'s sacrificed {attacker.maxhp//2} hp to maximize Attack!")

    elif move.name=="amnesia":
        attacker.spdefboost+=2
        if printmessages:
            print(f"{attacker.name}'s Special Defense rose sharply!")

    elif move.name=="tail glow":
        attacker.spaboost+=3
        if printmessages:
            print(f"{attacker.name}'s Special Attack rose drastically!")
    
    elif move.name=="take heart":
        if attacker.status:
            attacker.status=None
        attacker.spaboost+=1
        attacker.spdefboost+=1
        if printmessages:
            print(f"{attacker.name}'s special attack and special defense rose!")

    elif move.name=="shift gear":
        attacker.spdboost+=2
        attacker.atkboost+=1
        if printmessages:
            print(f"{attacker.name}'s Attack rose and Speed rose sharply")

    elif move.name=="haze":
        attacker.atkboost,attacker.defboost,attacker.spdefboost,attacker.spaboost,attacker.spdboost,defender.atkboost,defender.defboost,defender.spdefboost,defender.spaboost,defender.spdboost=0

        if printmessages:
            print("All stat changes were reset")

    elif move.name=="cosmic power":
        attacker.defboost+=1
        attacker.spdefboost+=1
        if printmessages:
            print(f"{attacker.name}'s defense and special defense rose")

    elif move.name=="substitute":
        subhp=attacker.maxhp//4
        if attacker.hp<=subhp:
            if printmessages:
                print(f"{attacker.name} doesn't have enough hp to make a substitute")
        else:
            attacker.substitutehp=subhp
            attacker.hp-=subhp
            if printmessages:
                print(f"{attacker.name} made a substitute")

    elif move.name=="victory dance":
        attacker.atkboost+=1
        attacker.defboost+=1
        attacker.spdboost+=1
        if printmessages:
            print(f"{attacker.name} raised their attack, defense and speed")

    elif move.name=="tidy up":
        attacker.atkboost+=1
        attacker.spdboost+=1
        attacker_team.hazards={}
        defender_team.hazards={}
        attacker.substitutehp=-1
        defender.substitutehp=-1
        if printmessages:
            print(f"{attacker.name} cleaned up")

    elif move.name=="destiny bond" and attacker.othereffects.get("Destiny Bond",0)==0:
        attacker.othereffects["Destiny Bond"]=1
        if printmessages:
            print(f"If {attacker.name} is going down {defender.name} is going with it")

    elif move.name=="perish song" and attacker.othereffects.get("Perish Song",0)==0:
        attacker.othereffects["Perish Song"]=4
        defender.othereffects["Perish Song"]=4
        if printmessages:
            print("All pokemon on the field will faint in 3 turns")

    elif move.name=="tailwind":
        attacker_team.tailwind=4
        if printmessages:
            print(f"{attacker.name} set up a tailwind")

    elif move.name=="rain dance":
        battle.fieldEffects["Rain"]=5
        for i in ["Sun","Sandstorm","Snow"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print("It started to rain")

    elif move.name=="sunny day":
        battle.fieldEffects["Sun"]=5
        for i in ["Rain","Sandstorm","Snow"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print("The sun started to shine brightly")

    elif move.name=="sandstorm":
        battle.fieldEffects["Sandstorm"]=5
        for i in ["Rain","Sun","Snow"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print(f"{attacker.name} whipped up a sandstorm")

    elif move.name=="snowscape":
        battle.fieldEffects["Snow"]=5
        for i in ["Rain","Sun","Sandstorm"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print("It started to snow")

    elif move.name=="electric terrain":
        battle.fieldEffects["Electric Terrain"]=5
        for i in ["Grassy Terrain","Psychic Terrain","Misty Terrain"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print("An electric current ran through the ground")

    elif move.name=="grassy terrain":
        battle.fieldEffects["Grassy Terrain"]=5
        for i in ["Electric Terrain","Psychic Terrain","Misty Terrain"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print("A grassy field was summoned")

    elif move.name=="psychic terrain":
        battle.fieldEffects["Psychic Terrain"]=5
        for i in ["Electric Terrain","Grassy Terrain","Misty Terrain"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print("A psychic field ran through the ground")

    elif move.name=="misty terrain":
        battle.fieldEffects["Misty Terrain"]=5
        for i in ["Grassy Terrain","Psychic Terrain","Electric Terrain"]:
            if battle.fieldEffects.get(i,0)>0:
                battle.fieldEffects[i]=0
        if printmessages:
            print("A mist covers the battlefield")

    elif move.name=="coil":
        attacker.atkboost+=1
        attacker.defboost+=1
        if printmessages:
            print(f"{attacker.name} raised their attack and defense")

    elif move.name=="filet away" and attacker.hp>attacker.maxhp//2:
        attacker.atkboost+=2
        attacker.spaboost+=2
        attacker.spdboost+=2
        if printmessages:
            print(f"{attacker.name} sacrificied its hp to get faster")

    elif move.name=="spore" and (defender.type1!="grass" and defender.type2!="grass") and defender.status==None and (battle.fieldEffects.get("Misty Terrain",0)==0 or defender.type1=="flying" or defender.type1=="flying"):
        defender.status="Sleep"
        if printmessages:
            print(f"{defender.name} was put to sleep by spore")

    elif move.name=="heal bell":
        for i in attacker_team.pokemon:
            i.status=None
        if printmessages:
            print(f"{attacker.name} cleared all of their team's status")

    elif move.name=="hypnosis":
        defender.status="Sleep"
        if printmessages:
            print(f"{defender.name} was put to sleep by hypnosis")
    

    #switch move check
    if move.switchmove:
        if player and printmessages==False:
            bestSwitchAttacker=bestSwitch(attacker.team,defender.team)
            if bestSwitchAttacker>=0:
                attacker.team.switch(bestSwitchAttacker,defender)



    #caps boosts
    attacker.atkboost = min(6, max(-6, attacker.atkboost))
    attacker.defboost = min(6, max(-6, attacker.defboost))
    attacker.spdefboost = min(6, max(-6, attacker.spdefboost))
    attacker.spaboost = min(6, max(-6, attacker.spaboost))
    attacker.spdboost = min(6, max(-6, attacker.spdboost))
    defender.atkboost = min(6, max(-6, defender.atkboost))
    defender.defboost = min(6, max(-6, defender.defboost))
    defender.spdefboost = min(6, max(-6, defender.spdefboost))
    defender.spaboost = min(6, max(-6, defender.spaboost))
    defender.spdboost = min(6, max(-6, defender.spdboost))

def calculateDamage(attacker, move, defender, battle, reducePP=True):
    initialpower=move.power
    initialaccuracy=move.accuracy

    #changes water to be weak to ice if move is freeze-dry
    if move.name=="freeze-dry":
        typechart["ice"]["water"]=2.0
    else:
        typechart["ice"]["water"]=0.5

    #changes tera blast category based on higher atk stat
    if move.name in ["tera blast","photon geyser","shell side arm"]:
        if attacker.attack>attacker.spattack:
            move.category="physical"
        else:
            move.category="special"

    #sets attack and defense stats based on move category
    if move.category == "physical":
        #makes body press use def stat
        if move.name=="body press":
            attack_stat = attacker.defense
            AttackBoost = attacker.defboost
        elif move.name=="foul play":
            attack_stat=defender.attack
            AttackBoost=defender.atkboost
        else:
            attack_stat = attacker.attack
            AttackBoost = attacker.atkboost

        defense_stat = defender.defense
        DefenseBoost = defender.defboost

    elif move.category == "special":
        attack_stat = attacker.spattack
        AttackBoost = attacker.spaboost
        if move.name in ["psyshock","secret sword","psystrike"]:
            defense_stat = defender.defense
            DefenseBoost = defender.defboost
        else:
            defense_stat = defender.spdefense
            DefenseBoost = defender.spdefboost

    else:
        return 0

    #move specific power and accuracy changes
    if attacker.othereffects.get("Throat Chop",0)>0 and move.soundbased:
        return 0

    if move.name=="gigaton hammer" and (attacker.previousmove if attacker.previousmove else "")=="gigaton hammer":
        return 0

    if move.name=="blood moon" and (attacker.previousmove if attacker.previousmove else "")=="blood moon":
        return 0

    if move.name=="gyro ball":
        attacker_speed, defender_speed=getSpeed(attacker,defender,battle)
        move.power=max(150,25*(defender_speed/attacker_speed))

    if move.name in ["ruination","super fang"]:
        return defender.hp//2
    
    if move.name=="misty explosion" and battle.fieldEffects.get("Misty Terrain",0)>0:
        move.power*=1.5

    if battle.fieldEffects.get("Psychic Terrain",0)>0:
        if move.name=="expanding force":
            move.power*=1.5
        elif move.type=="psychic":
            move.power*=1.3

    if (battle.fieldEffects.get("Electric Terrain",0)>0 and move.type=="electric") or (battle.fieldEffects.get("Grassy Terrain",0)>0 and move.type=="grass"):
        move.power*=1.3

    if move.name=="barb barrage" and defender.status in ["Badly Poisoned","Poisoned"]:
        move.power*=2
    
    if move.name in ["bleakwind storm", "wildbolt storm", "sandsear storm"]:
        if battle.fieldEffects.get("Rain",0)>0:
            move.accuracy=100
        else:
            move.accuracy=80

    if move.name in ["hurricane", "thunder"]:
        if battle.fieldEffects.get("Rain",0)>0:
            move.accuracy=100
        elif battle.fieldEffects.get("Sun",0)>0:
            move.accuracy=50
        else:
            move.accuracy=70

    if move.name=="blizzard":
        if battle.fieldEffects.get("Snow",0)>0:
            move.accuracy=100
        else:
            move.accuracy=70

    if move.name=="psyblade" and battle.fieldEffects.get("Electric Terrain"):
        move.power*=1.5

    if move.name in ["earthquake","bulldoze"]:
        move.power*=0.5

    if move.name=="population bomb":
        move.power=0
        for i in range(10):
            move.power+=((move.accuracy/100)**i)*(1-move.accuracy/100)*20*i
        move.power+=((move.accuracy/100)**10)*200
        move.power=int(move.power)

    if move.name=="triple axel":
        move.power=0
        for i in range(2):
            move.power=((move.accuracy/100)**i)*(1-move.accuracy/100)*20*(2*i-1)
        move.power+=((move.accuracy/100)**3)*120
        move.power=int(move.power)

    if move.name=="weather ball":
        if battle.fieldEffects.get("Rain",0)>0:
            move.type="water"
            move.power=100
        elif battle.fieldEffects.get("Sun",0)>0:
            move.type="fire"
            move.power=100
        elif battle.fieldEffects.get("Snow",0)>0:
            move.type="ice"
            move.power=100
        elif battle.fieldEffects.get("Sandstorm",0)>0:
            move.type="rock"
            move.power=100
        else:
            move.type="normal"
            move.power=50

    if move.name in ["judgement","revelation dance"]:
        move.type=attacker.type1

    if move.name in ["stored power", "power trip"]:
        move.power=20
        for boost in attacker.atkboost, attacker.defboost, attacker.spdefboost, attacker.spaboost, attacker.spdboost:
            if boost>0:
                move.power+=20*boost

    if move.name=="ivy cudgel":
        if attacker.name=="Ogerpon-Heartflame":
            move.type="fire"
        elif attacker.name=="Ogerpon-Wellspring":
            move.type="water"
        elif attacker.name=="Ogerpon-Cornerstone":
            move.type="rock"
        else:
            move.type="grass"

    if move.name=="beat up":
        move.power=0
        for member in attacker.team.pokemon:
            if member.hp>0 and member.status==None:
                move.power+=member.attack//10+5
       
    #applies attack and def boosts using formula
    if DefenseBoost > 0 and move.name not in ["flower trick","wicked blow","surging strikes","sacred sword"]:
        DefenseBoost = (2 + DefenseBoost) / 2
    elif DefenseBoost < 0 and move.name != "sacred sword":
        DefenseBoost =  2 / (2 - DefenseBoost)
    else:
        DefenseBoost = 1

    if AttackBoost > 0:
        AttackBoost =  (2+AttackBoost)/2
    elif AttackBoost < 0 and move.name not in ["flower trick","wicked blow","surging strikes"]:
        AttackBoost = 2/(2-AttackBoost)
    else:
        AttackBoost = 1

    if move.name=="future sight" and defender.team.futuresight==-1:
        return 0
    #applies move specific effects

    if move.name in ["hex","infernal parade"] and defender.status!=None:
        move.power*=2

    if move.name=="facade" and attacker.status!=None:
        move.power*=2

    if move.name in ["eruption","water spout", "dragon energy"]:
        move.power=max(1,int(150*(attacker.hp/attacker.maxhp)))

    #applies burn debuff
    if attacker.status=="Burn" and move.category=="physical":
        attack_stat*=0.5

    if battle.fieldEffects.get("Rain",0)>0 and move.name in ["solar beam", "solar blade"]:
        move.power//=2

    sleepchance=1.0
    if attacker.status=="Sleep" and move.name not in ["sleep talk", "snore", "rest"]:
        sleepchance=0.0
        if attacker.statuscounter>=1:
            sleepchance=1/(4-attacker.statuscounter)
        if sleepchance>1.0:
            sleepchance=1.0

    hitcount=(move.minhit+move.maxhit)//2
    #calculates base damage using damage formula
    #100 is level can be changed
    if (battle.fieldEffects.get("Sandstorm",0)>0 and defender.type1=="rock" or (defender.type2=="rock" if defender.type2 else False) and move.category=="special") or (battle.fieldEffects.get("Snow",0)>0 and defender.type1=="ice" or (defender.type2=="ice" if defender.type2 else False) and move.category=="physical"):
        base_damage = ((((((2 * 100 / 5 + 2) * move.power * ((attack_stat*AttackBoost) / (defense_stat*DefenseBoost)*1.5)) / 50) + 2)*move.accuracy/100))*sleepchance*hitcount
    else:
        base_damage = ((((((2 * 100 / 5 + 2) * move.power * ((attack_stat*AttackBoost) / (defense_stat*DefenseBoost))) / 50) + 2)*move.accuracy/100))*sleepchance*hitcount

    if attacker.status=="Paralyze":
        base_damage*=0.75
    
    if attacker.status=="Freeze" :
        if (move.type!="Fire" or move.name not in ["scald", "steam eruption", "matcha gotcha", "scorching sands"]):
            base_damage*=0.2
        else:
            attacker.status=None
    
    if move.name=="first impression":
        if not attacker.firstturnin: 
            return 0
    
    if move.name=="fake out":
        if attacker.firstturnin:
            move.flinchchance=1
        else:
            move.flinchchance=0
            return 0

    if attacker.othereffects.get("Confusion",0)>0:
        base_damage*=0.67

    if battle.fieldEffects.get("Rain",0)>0:
        if move.type=="water":
            base_damage*=1.5
        elif move.type=="fire":
            base_damage*=0.5
    elif battle.fieldEffects.get("Sun",0)>0:
        if move.type=="fire" or move.name=="hydro steam":
            base_damage*=1.5
        elif move.type=="water":
            base_damage*=0.5
    
    if (battle.fieldEffects.get("Psychic Terrain",0)>0) and (move.priority>0  and defender.type1!="flying" and defender.type2!="flying"):
        return 0

    if move.name in ["flower trick","wicked blow","surging strikes"]:
        base_damage*=1.5

    if move.name == "double shock":
        if attacker.type1=="electric":
            attacker.type1=None
        elif attacker.type2=="electric":
            attacker.type2=None
        else:
            return 0

    #adds stab multiplier
    STABMultiplier = 1.0
    if attacker.type1 == move.type or attacker.type2 == move.type:
        STABMultiplier *= 1.5 # STAB

    #adds type effectiveness
    type_multiplier = 1.0
    if move.type in typechart:
        type_multiplier*=typechart[move.type].get(defender.type1,1.0)

        if defender.type2:
            type_multiplier*=typechart[move.type].get(defender.type2,1.0)

    if move.name=="electro drift" and type_multiplier>1:
        base_damage*=1.3333

    if battle.fieldEffects.get("Misty Terrain",0)>0 and move.type=="dragon":
        base_damage*=0.5

    if move.name in ["seismic toss","night shade"]:
        if type_multiplier!=0:
            return 100
        else:
            return 0
    #screens
    if defender.team.screens.get("Aurora Veil",0)>0 and move.name not in ["flower trick","wicked blow","surging strikes"]:
        base_damage/=2
    elif move.category=="physical" and defender.team.screens.get("Reflect",0)>0 and move.name not in ["flower trick","wicked blow","surging strikes"]:
        base_damage/=2
    elif move.category=="special" and defender.team.screens.get("Light Screen",0)>0:
        base_damage/=2

    #reduces pp if the flag is enabled
    if reducePP:
        if move.pp <= 0:
            return 0
        move.pp -= 1

    #accounts for type and stab and returns truncated damage
    total_damage = base_damage * STABMultiplier * type_multiplier

    move.power=initialpower

    move.accuracy=initialaccuracy
    return int(total_damage)

def miniTurnDamage(player,opponent,planned_move,battle):
    if planned_move.twoTurn and player.charging_move==None:
        player.charging_move=planned_move
        if planned_move.name in ["fly", "dig"]:
            player.invincible=True
        if planned_move.name in ["meteor beam","electro shot"]:
            player.spaboost+=1
    else:
        if opponent.invincible==False:
            player.doDamage(opponent,planned_move,battle,oppmove=battle.move_used,oppDmg=battle.damage_done,second=True)
            battle.move_used=None
            battle.damage_done=0
        if player.charging_move:
            player.charging_move=None
            player.invincible=False

#function to calc turn outcome
def turnDamage(player,opponent,planned_move,oppAction,battle):
    #if action chosen is switch passes to switch turn function
    if isinstance(planned_move, tuple) and planned_move[0] == "switch":
        return switchTurn(player, opponent, planned_move[1], oppAction, battle)


    #if opponent switched pass that function
    if oppAction[0] == "switch":
        oppSwitch(opponent.team,player.team,oppAction[1])
        #sets opponent to active pokemon on opponents team
        opponent=opponent.team.active()

        #player gets free hit
        player.doDamage(opponent,planned_move,battle)

        #does after turn effects

        #asks to recalc
        return True
    
    #gets move based on opponent input
    used_move = oppAction[1]

    #checks for priority, making user with higher priority go first
    if planned_move.name=="grassy glide":
        if battle.fieldEffects.get("Grassy Terrain",0)>0:
            planned_move.priority=1
        else:
            planned_move.priority=0
    if used_move.name=="grassy glide":
        if battle.fieldEffects.get("Grassy Terrain",0)>0:
            used_move.priority=1
        else:
            used_move.priority=0
    if planned_move.priority>used_move.priority:
        playerfirst=True
    elif used_move.priority>planned_move.priority:
        playerfirst=False
    else:
        #if equal priority calcs speed and makes player go first if faster
        player_speed, opponent_speed = getSpeed(player, opponent, battle)
        playerfirst=opponent_speed<player_speed

    if planned_move.name in ["solar beam", "solar blade"]:
        if battle.fieldEffects.get("Sun",0)>0:
            planned_move.twoTurn=False
        else:
            planned_move.twoTurn=True

    if used_move.name in ["solar beam", "solar blade"]:
        if battle.fieldEffects.get("Sun",0)>0:
            used_move.twoTurn=False
        else:
            used_move.twoTurn=True

    if planned_move.name == "electro shot":
        if battle.fieldEffects.get("Rain",0)>0:
            player.spaboost+=1
            planned_move.twoTurn=False
        else:
            planned_move.twoTurn=True

    if used_move.name == "electro shot":
        if battle.fieldEffects.get("Rain",0)>0:
            opponent.spaboost+=1
            used_move.twoTurn=False
        else:
            used_move.twoTurn=True
    
    #if the player is faster
    if playerfirst:
        initialBoosts=(player.atkboost,player.defboost,player.spaboost,player.spdefboost,player.spdboost)
        if planned_move.twoTurn and player.charging_move==None:
            player.charging_move=planned_move
            if planned_move.name in ["fly", "dig"]:
                player.invincible=True
            if planned_move.name in ["meteor beam","electro shot"]:
                player.spaboost+=1
        else:
            if opponent.invincible==False:
                damage=player.doDamage(opponent,planned_move,battle,oppmove=used_move)
            if player.charging_move:
                player.charging_move=None
                player.invincible=False
        
        #checks if opponent is alive and lets them attack
        if opponent.hp>0 and planned_move.switchout==False:
            if used_move.twoTurn and opponent.charging_move==None:
                opponent.charging_move=used_move
                if used_move.name in ["fly", "dig"]:
                    opponent.invincible=True
                if used_move.name in ["meteor beam","electro shot"]:
                    opponent.spaboost+=1
            else:
                if player.invincible==False:
                    oppAttack(opponent,player,used_move,battle,playerMove=planned_move,playerDamage=damage,second=True)
                    if used_move.switchmove:
                        battle.phase="awaiting_switch_input"
                        battle.turnstep="2nd"
                        return [True,"Pivot"]

                    #alluring voice effect
                    if used_move.name=="alluring voice":
                        if any(i>initialBoosts[i] for i in (player.atkboost,player.defboost,player.spaboost,player.spdefboost,player.spdboost)):
                            player.othereffects["Confusion"]=1
                if opponent.charging_move:
                    opponent.charging_move=None
                    opponent.invincible=False

    else:
        initialBoosts=(opponent.atkboost,opponent.defboost,opponent.spaboost,opponent.spdefboost,opponent.spdboost)
        #opponent attacks first
        if used_move.twoTurn and opponent.charging_move==None:
                opponent.charging_move=used_move
                if used_move.name in ["fly", "dig"]:
                    opponent.invincible=True
                if used_move.name in ["meteor beam","electro shot"]:
                    opponent.spaboost+=1
        else:
            if player.invincible==False:
                opponentDmg=oppAttack(opponent,player,used_move,battle)
                if used_move.switchmove:
                    battle.phase="awaiting_switch_input"
                    battle.turnstep="1st"
                    battle.move_used=used_move
                    battle.damage_done=opponentDmg
                    return [True,"Pivot"]

            if opponent.charging_move:
                opponent.charging_move=None
                opponent.invincible=False

        #player attacks if alive
        if player.hp>0:
            if planned_move.twoTurn and player.charging_move==None:
                player.charging_move=planned_move
                if planned_move.name in ["fly", "dig"]:
                    player.invincible=True
                if planned_move.name in ["meteor beam","electro shot"]:
                    player.spaboost+=1
            else:
                if opponent.invincible==False:
                    player.doDamage(opponent,planned_move,battle,oppmove=used_move,oppDmg=opponentDmg,second=True)
                    if planned_move.name=="alluring voice":
                        if any(i>initialBoosts[i] for i in (opponent.atkboost,opponent.defboost,opponent.spaboost,opponent.spdefboost,opponent.spdboost)):
                            opponent.othereffects["Confusion"]=1
                if player.charging_move:
                    player.charging_move=None
                    player.invincible=False
    #protect turn increase
    if planned_move.name=="protect":
        player.protectingTurns+=1
    else:
        player.protectingTurns=0
    if used_move.name=="protect":
        opponent.protectingTurns+=1
    else:
        opponent.protectingTurns=0
    if player.roosting:
        if player.type1==None:
            player.type1="flying"
        elif player.type2==None:
            player.type2="flying"
        player.roosting=False
    if player.hp==0 or opponent.hp==0:
        return True
    return False

def switchTurn(player,opponent,switcher,oppAction,battle):
    #prints switching message
    print(f"{player.name} switched out into {switcher.name}")

    #switches player into switcher
    player=switcher
    player.team.switch(player.team.pokemon.index(switcher),opponent)

    #if opponent switches switches them then applies after turn effects recalcs
    if oppAction[0]=="switch":
            oppSwitch(opponent.team,player.team,oppAction[1],battle)
            opponent=opponent.team.active()
            return True
    
    #checks move opponent uses and lets opponent attack
    oppAttack(opponent,player,oppAction[1])

def oppSwitch(opponent_team,player_team,oppSwitch):
    opponent_team.switch(oppSwitch,player_team.active())

    if opponent_team.healingwish:
        opponent_team.active().hp=opponent_team.active().maxhp
        opponent_team.active().status=None
        opponent_team.healingwish=False

def oppAttack(opponent,player,used_move,battle,playerMove=None,playerDamage=0,second=False):
    if used_move:
        #Encore
        if opponent.othereffects.get("Encore",0)>0 or opponent.othereffects.get("Raging",0)>0:
            used_move=opponent.previousmove

        opponent.previousmove=used_move
        if used_move.name in ["sucker punch","thunderclap"] and (second or playerMove.category=="status"if playerMove is not None else False):
            damage=0
            used_move.pp-=1
        else:
            #calculates amount of damage opponent did
            damage = calculateDamage(opponent, used_move, player,battle)


        #accounts for flinching
        if second:
            if (used_move.name=="counter" and playerMove.category=="physical") or (used_move.name=="mirror coat" and playerMove.category=="special"):
                damage=2*playerDamage

            if used_move.name=="avalanche" and playerMove.category!="status":
                damage*=2

            damage*=(1-playerMove.flinchchance)
        
        #protect damage reduction
        if (playerMove.name if playerMove is not None else "")=="protect" and used_move.name not in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]:
            damage*=(1-(1/3)**player.protectingTurns)

        #uses status table if status move
        if used_move.category=="status" and opponent.othereffects.get("Taunt",0)==0 and ((playerMove.name if playerMove is not None else "")!="protect" or player.protectingTurns>0):
            statusTable(used_move,opponent.team,player.team,False,battle)

        if opponent.othereffects.get("Taunt",0)>0:
            opponent.othereffects["Taunt"]+=1

        if player.substitutehp>0 and not used_move.soundbased:
            if player.substitutehp - damage <=0:
                player.substitutehp=-1
                print(f"{player.name}'s substitute faded")
            else:
                player.substitutehp -= damage
                print(f"{player.name}'s substitute took damage for it")
        else:
            #subtracts damage from players hp
            player.hp = max(0, player.hp - damage)

        if opponent.othereffects.get("Confusion",0)>0:
            recoil=calculateDamage(opponent, Move("Recoil",40,100,"Typeless","Physical",99),opponent, battle, reducePP=False)
            opponent.hp = max(0,opponent.hp-int(recoil*0.33))

        #returns appropriate message
        if player.hp==0:
            print(f"{opponent.name} used {used_move.name}, {player.name} fainted!")
        else:
            print(f"{opponent.name} used {used_move.name} and dealt {damage} damage. {player.name} has {player.hp} HP left.")
                
        if ((playerMove.name if playerMove is not None else "")!="protect" or player.protectingTurns>0 or used_move.name in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]) and used_move.category!="status":
            #calcs secondary effects
            secondaryEffectTable(used_move,damage,opponent,player,False,battle)

        if player.othereffects.get("Destiny Bond",0)>0:
            player.othereffects["Destiny Bond"]=0
            if player.hp==0:
                opponent.hp=0
                print(f"{opponent.name} was taken down with {player.name}")

        
        
        if used_move.switchout and player.substitutehp<0:
            #if move is a switch out move, switches to best counter
            if player.team.alivePokemon()>1:
                getPlayerSwitch()
            else:
                print(f"{player.name} cannot switch out as it is the last pokemon left!")

        prevmove=used_move
        return damage

def moveEval(player_copy, opponent_team_copy, battle, lookahead=3,switchEval=False):
    #starts best sequence val at -inf
    max_value = -float('inf')

    #list of best sequence of moves
    best_sequence = []

    #creates action list (all possible moves and switches for active pokemon), stores move object and switch's index on team
    if switchEval==False:
        allActions=[("move",m) for m in player_copy.active().moves if m.pp>0]+[("switch",s) for s in player_copy.validswitches()]
    else:
        allActions=[("move",m) for m in player_copy.active().moves if m.pp>0]

    if player_copy.active().charging_move!=None:
        allActions=[("move",player_copy.active().charging_move)]

    if player_copy.active().othereffects.get("Encore",0)>0:
        allActions=[("move",player_copy.active().previousmove)]+[("switch",s) for s in player_copy.validswitches()]

    if player_copy.active().othereffects.get("Raging",0)>0:
        allActions=[("move",player_copy.active().previousmove)]

    #loops through every possible action
    for action_type,action_obj in allActions:
        playerActive=player_copy.active()
        opponent_copy = opponent_team_copy.active()
        for mon in opponent_team_copy.pokemon:
            mon.team=opponent_team_copy
        for mon in player_copy.pokemon:
            mon.team=player_copy
        opponent_copy.team=opponent_team_copy
        #sets current eval val to 0
        total_value=0
        damage=0
        prevhp=playerActive.hp

        
        if action_type=="move":
            #copies move used to avoid affecting actual turn
            move=action_obj
            move_copy = next(m for m in playerActive.moves if m.name == move.name)
            move_copy.pp -= 1

            #predicts opponents highest damaging move
            opp_move_name, opp_damage = playerActive.takeDamage(opponent_copy, battle, reducePP=False)
            opponent_move = next((m for m in opponent_copy.moves if m.name == opp_move_name), None)

            #checks if predicted move has higher priority, if so affects turn order
            opponent_priority = opponent_move.priority if opponent_move else 0
            opponent_priority = 1 if (opp_move_name=="grassy glide" and battle.fieldEffects.get("Grassy Terrain",0)>0) else opponent_priority

            if (move.name=="grassy glide"):
                if battle.fieldEffects.get("Grassy Terrain",0)>0:
                    move.priority=1
                else:
                    move.priority=0

            if move.priority > opponent_priority:
                first = True
            elif opponent_priority > move.priority:
                first = False
            else:
                player_speed, opponent_speed = getSpeed(playerActive, opponent_copy, battle)
                first = player_speed > opponent_speed
            #checks for two turn moves being converted to one turn due to weather
            if move.name in ["solar beam", "solar blade"]:
                if battle.fieldEffects.get("Sun",0)>0:
                    move.twoTurn=False
                else:
                    move.twoTurn=True

            if opp_move_name in ["solar beam", "solar blade"]:
                if battle.fieldEffects.get("Sun",0)>0:
                    opponent_move.twoTurn=False
                else:
                    opponent_move.twoTurn=True

            if move.name == "electro shot":
                if battle.fieldEffects.get("Rain",0)>0:
                    playerActive.spaboost+=1
                    move.twoTurn=False
                else:
                    move.twoTurn=True

            if opp_move_name == "electro shot":
                if battle.fieldEffects.get("Rain",0)>0:
                    opponent_copy.spaboost+=1
                    opponent_move.twoTurn=False
                else:
                    opponent_move.twoTurn=True

            #checks if going first
            if first:
                initialBoosts=(playerActive.atkboost,playerActive.defboost,playerActive.spaboost,playerActive.spdefboost,playerActive.spdboost)
                if move.twoTurn and playerActive.charging_move==None:
                    playerActive.charging_move=move
                    if move.name in ["fly","dig"]:
                        playerActive.invincible=True
                    if move.name in ["meteor beam","electro shot"]:
                        playerActive.spaboost+=1
                else:              
                    #calcs damage done by move increasing score by the percent dealt, and subtracting that amount from opp
                    if move.category == "status" and playerActive.othereffects.get("Taunt",0)==0:
                        statusTable(move, player_copy, opponent_team_copy, True, battle, printmessages=False)
                        damage = calculateDamage(playerActive, move, opponent_copy, battle, reducePP=False)
                        #confusion check
                        if playerActive.othereffects.get("Confusion",0)>0:
                            recoil=calculateDamage(playerActive, Move("Recoil",40,100,"Typeless","Physical",99),playerActive, battle, reducePP=False)
                            playerActive.hp = max(0,playerActive.hp-int(recoil*0.33))
                    else:
                        damage = calculateDamage(playerActive, move, opponent_copy, battle, reducePP=False)
                        #confusion check
                        if playerActive.othereffects.get("Confusion",0)>0:
                            recoil=calculateDamage(playerActive, Move("Recoil",40,100,"Typeless","Physical",99),playerActive, battle, reducePP=False)
                            playerActive.hp = max(0,playerActive.hp-int(recoil*0.33))
                        if opponent_copy.substitutehp>0 and not move.soundtype:
                            if opponent_copy.substitutehp<=damage:
                                opponent_copy.substitutehp=-1
                            else:
                                opponent_copy.substitutehp -= damage
                        else:
                            opponent_copy.hp -= min(damage, opponent_copy.hp)

                        #applies secondary effects
                        secondaryEffectTable(move, damage, playerActive, opponent_copy, True, battle, printmessages=False)

                    if opponent_copy.othereffects.get("Destiny Bond")>0:
                        opponent_copy.othereffects["Destiny Bond"]=0
                        if opponent_copy.hp==0:
                            playerActive.hp=0

                    if playerActive.charging_move:
                        playerActive.charging_move=None
                        playerActive.invincible=False

                #assumes opponent switches into best counter
                if move.switchout and opponent_copy.substitutehp<0:
                    bestopp=bestSwitch(opponent_team_copy,player_copy,battle)
                    if bestopp>=0:
                        opponent_team_copy.switch(bestopp,player_copy.active())
                
                #if opponent survives lets them attack
                if opponent_copy.hp > 0 and move.switchout==False:
                    if (opponent_move.twoTurn if opponent_move!=None else False) and (opponent_copy.charging_move if opponent_move!=None else None)==None:
                        opponent_copy.charging_move=opponent_move
                        if opp_move_name in ["fly","dig"]:
                            opponent_copy.invincible=True
                        if opp_move_name in ["meteor beam","electro shot"]:
                            opponent_copy.spaboost+=1
                    else:
                        if move.name=="protect" and opp_move_name not in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]:
                            oppdamage*=(1-(1/3)**player_copy.active().protectingTurns)
                        #flinching
                        opp_damage*=(1-move.flinchchance)
                        #confusion check
                        if opponent_copy.othereffects.get("Confusion",0)>0:
                            recoil=calculateDamage(opponent_copy, Move("Recoil",40,100,"Typeless","Physical",99),opponent_copy, battle, reducePP=False)
                            opponent_copy.hp = max(0,opponent_copy.hp-int(recoil*0.33))

                        if player_copy.active().substitutehp>0 and not opponent_move.soundtype:
                            if opp_damage>=player_copy.active().substitutehp:
                                player_copy.active()=-1
                            else:
                                player_copy.active().substitutehp = player_copy.active().substitutehp - opp_damage
                        else:
                            player_copy.active().hp = max(0, player_copy.active().hp - opp_damage)

                        #applies secondary effects
                        if move.name!="protect" or player_copy.active().protectingTurns>0 or opp_move_name in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]:
                            secondaryEffectTable(move, opp_damage, opponent_copy, player_copy.active(), False, battle, printmessages=False)
                        
                        if playerActive.othereffects.get("Destiny Bond")>0:
                            playerActive.othereffects["Destiny Bond"]=0
                            if playerActive.hp==0:
                                opponent_copy.hp=0

                        if opp_move_name=="alluring voice" and any(i>initialBoosts[i] for i in (playerActive.atkboost,playerActive.defboost,playerActive.spaboost,playerActive.spdefboost,playerActive.spdboost)):
                            playerActive.othereffects["Confusion"]=1

                        if player_copy.active().hp == 0:
                            total_value -= 1 + (prevhp / player_copy.active().maxhp) * 999 #penalty if dead
                        
                        if opponent_copy.charging_move:
                            opponent_copy.charging_move=None
                            opponent_copy.invincible=False
                            #TODO implement eq damage on dig
                else:
                    total_value += 9999 #reward for killing opp

            else:
                initialBoosts=(opponent_copy.atkboost,opponent_copy.defboost,opponent_copy.spaboost,opponent_copy.spdefboost,opponent_copy.spdboost)
                #opp deals damage
                if (opponent_move.twoTurn if opponent_move!=None else False) and (opponent_copy.charging_move if opponent_move!=None else None)==None:
                    opponent_copy.charging_move=opponent_move
                    if opp_move_name in ["fly","dig"]:
                        opponent_copy.invincible=True
                    if opp_move_name in ["meteor beam","electro shot"]:
                        opponent_copy.spaboost+=1
                else:
                    if opponent_copy.othereffects.get("Confusion",0)>0:
                            recoil=calculateDamage(opponent_copy, Move("Recoil",40,100,"Typeless","Physical",99),opponent_copy, battle, reducePP=False)
                            opponent_copy.hp = max(0,opponent_copy.hp-int(recoil*0.33))
                    if playerActive.substitutehp>0 and not opponent_move.soundtype:
                        if playerActive.substitutehp<=opp_damage:
                            playerActive.substitutehp=-1
                        else:
                            playerActive.substitutehp=playerActive.substitutehp - opp_damage
                    else:
                        playerActive.hp = max(0, playerActive.hp - opp_damage) #takes damage from opp
                    secondaryEffectTable(move, opp_damage, opponent_copy, playerActive, False, battle, printmessages=False)

                    if playerActive.othereffects.get("Destiny Bond")>0:
                        playerActive.othereffects["Destiny Bond"]=0
                        if playerActive.hp==0:
                            opponent_copy.hp=0

                    if opponent_copy.charging_move:
                            opponent_copy.charging_move=None
                            opponent_copy.invincible=False

                if playerActive.hp == 0: #penalizes if dead
                    total_value -= 1 + (prevhp / playerActive.maxhp) * 999
                else:
                    if move.twoTurn and playerActive.charging_move==None:
                        playerActive.charging_move=move
                        if move.name in ["fly","dig"]:
                            playerActive.invincible=True
                        if move.name in ["meteor beam","electro shot"]:
                            playerActive.spaboost+=1
                    else:     
                        #deals damage
                        if move.category == "status" and playerActive.othereffects.get("Taunt",0)==0 and ((opp_move_name if opponent_move else "")!="protect" or opponent_copy.protectingTurns>0):
                            statusTable(move, player_copy, opponent_team_copy, False, battle, printmessages=False)
                            damage = calculateDamage(playerActive, move, opponent_copy, battle, reducePP=False)
                            #confusion check
                            if playerActive.othereffects.get("Confusion",0)>0:
                                recoil=calculateDamage(playerActive, Move("Recoil",40,100,"Typeless","Physical",99),playerActive, battle, reducePP=False)
                                playerActive.hp = max(0,playerActive.hp-recoil)
                        else:
                            damage=0
                            #counter and mirror coat
                            if (move.name=="counter" and (opponent_move.category=="physical" if opponent_move else "")) or (move.name=="mirror coat" and (opponent_move.category=="special" if opponent_move else "")):
                                damage=opp_damage*2
                            else:
                                damage = calculateDamage(playerActive, move, opponent_copy, battle, reducePP=False)
                                if move.name=="avalanche" and opponent_move.category!="status":
                                    damage*=2
                                #flinching
                                damage*=(1-move.flinchchance)
                                #protect
                                if opp_move_name=="protect" and move.name not in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]:
                                    damage*=(1-(1/3)**opponent_copy.protectingTurns)
                                #confusion check
                                if playerActive.othereffects.get("Confusion",0)>0:
                                    recoil=calculateDamage(playerActive, Move("Recoil",40,100,"Typeless","Physical",99),playerActive, battle, reducePP=False)
                                    playerActive.hp = max(0,playerActive.hp-recoil)
                                #increases score by % of hp dealt
                                if opponent_copy.substitutehp>0 and not move.soundtype:
                                    if opponent_copy.substitutehp<=damage:
                                        opponent_copy.substitutehp=-1
                                    else:
                                        opponent_copy.substitutehp = opponent_copy.substitutehp-damage
                                else:
                                    opponent_copy.hp = max(0, opponent_copy.hp-damage)

                                if move.name=="alluring voice" and any(i>initialBoosts[i] for i in (opponent_copy.atkboost,opponent_copy.defboost,opponent_copy.spaboost,opponent_copy.spdefboost,opponent_copy.spdboost)):
                                    opponent_copy.othereffects["Confusion"]=1
                                
                                #assumes opponent switches into best counter
                                if move.switchout and opponent_copy.substitutehp<0:
                                    bestopp=bestSwitch(opponent_team_copy,player_copy,battle)
                                    if bestopp>=0:
                                        opponent_team_copy.switch(bestopp,player_copy.active())
                            
                        #rewards if ko on opp
                        if opponent_copy.hp == 0:
                            total_value += 9999

                        if (opp_move_name!="protect" or opponent_copy.protectingTurns>0 or move.name in ["feint","phantom force","shadow force","hyperspace fury","hyperspace hole","mighty cleave","hyper drill"]) and move.category!="status":
                            secondaryEffectTable(move, damage, playerActive, opponent_copy, True, battle, printmessages=False) #calcs secondary effect

                        if opponent_copy.othereffects.get("Destiny Bond")>0:
                            opponent_copy.othereffects["Destiny Bond"]=0
                            if opponent_copy.hp==0:
                                playerActive.hp=0
                        
                        if playerActive.charging_move:
                            playerActive.charging_move=None
                            playerActive.invincible=False
            
            playerActive.previousmove=move

            #protect turn update
            if move.name=="protect":
                playerActive.protectingTurns+=1
            else:
                playerActive.protectingTurns=0
            if opp_move_name=="protect":
                opponent_copy.protectingTurns+=1
            else:
                opponent_copy.protectingTurns=0

            #hazard update
            if move.name =="spikes" and opponent_team_copy.hazards.get("Spikes",0)<=3:
                if opponent_team_copy.hazards["Spikes"]==1:
                    total_value+=1/8*len(opponent_team_copy.validswitches())
                elif opponent_team_copy.hazards["Spikes"]==2:
                    total_value+=(1/6-1/8)*len(opponent_team_copy.validswitches())
                elif opponent_team_copy.hazards["Spikes"]==3:
                    total_value+=(1/6-1/4)*len(opponent_team_copy.validswitches())
            elif move.name == "stealth rock" and opponent_team_copy.hazards.get("Stealth Rocks",0)==1:
                total_value+=0.15*len(opponent_team_copy.validswitches())
            elif move.name == "toxic spikes" and opponent_team_copy.hazards.get("Toxic Spikes",0)<=2:
                total_value+=0.125*len(opponent_team_copy.validswitches())
            elif move.name == "sticky web" and opponent_team_copy.hazards.get("Sticky Web",0)<1:
                total_value+=0.125*len(opponent_team_copy.validswitches())
            elif move.name=="healing wish":
                total_value+=1-(player_copy.pokemon[bestSwitch(player_copy, opponent_team_copy,battle)].hp/player_copy.pokemon[bestSwitch(player_copy, opponent_team_copy,battle)].maxhp)

        elif action_type=="switch":
            #switches player out
            player_copy.switch(action_obj,opponent_copy)
            
            #gives opponent free attack
            opp_move_name, opp_damage = playerActive.takeDamage(opponent_copy, battle, reducePP=False)
            playerActive.hp = max(0, playerActive.hp - opp_damage)
            
            if playerActive.hp == 0:
                total_value -= 1 + (prevhp / playerActive.maxhp) * 999 #penalty if user faints 
        
        #applies afterturn effects
        if player_copy.active().hp>0:
            afterturneffects(player_copy,opponent_team_copy,printmessages=False)
        if opponent_copy.hp>0:
            afterturneffects(opponent_team_copy,player_copy, printmessages=False)
        
        #updates total value
        total_value += damage/opponent_copy.maxhp
        if playerActive.name!=player_copy.active() and first:
            total_value -= opp_damage/player_copy.active().maxhp
        else:
            total_value -= opp_damage/playerActive.maxhp

        #if still looking ahead recurses, reducing lookahead by 1
        if lookahead > 1 and opponent_copy.hp > 0 and playerActive.hp > 0:
            next_value, next_sequence = moveEval(player_copy, opponent_copy, battle, lookahead=lookahead - 1)

            #adds output from lowest val to total
            total_value += next_value
            #adds move to front of sequence
            move_sequence = [(action_type, action_obj)] + next_sequence
        else:
            #otherwise sets move sequence end to the last object
            move_sequence = [(action_type,action_obj)]

        #if the current val is > than the max sets it to the max
        if total_value > max_value:
            best_sequence = move_sequence
            max_value = total_value

    #returns the max val and best sequence
    return max_value, best_sequence

def loadMove(move_name):
    #makes move object from info in json file, else returns error
    move_info = moves_data.get(move_name)

    if move_info:
        return Move(
            name=move_name,
            power=move_info['power'],
            accuracy=move_info['accuracy'],
            move_type=move_info['type'],
            category=move_info['category'],
            pp=move_info['pp'],
            priority=move_info.get('priority', 0),
            twoTurn=move_info.get('twoTurn', False),
            flinchchance=move_info.get('flinchchance', 0.0),
            switchmove=move_info.get('switchmove', False),
            switchout=move_info.get('switchout', False),
            soundbased=move_info.get('soundbased', False),
            minhit=move_info.get('minhit', 1),
            maxhit=move_info.get('maxhit', 1)
        )
    else:
        raise ValueError(f"Move '{move_name}' not found in moves data.")

def afterturneffects(pokemon1_team,pokemon2_team,battle,printmessages=True):
    pokemon1=pokemon1_team.active()
    pokemon2=pokemon2_team.active()
    pokemon1initialhp=pokemon1.hp
    #sand damage
    if battle.fieldEffects.get("Sandstorm",0)>0:
        if pokemon1.type1 not in ["rock","ground","steel"] and (pokemon1.type2 is None or pokemon1.type2 not in ["rock","ground","steel"]):
            sandDamage=pokemon1.maxhp//16
            pokemon1.hp=max(0,pokemon1.hp-sandDamage)
            if printmessages:
                print(f"{pokemon1.name} is hurt by the sandstorm and loses {sandDamage} HP! It now has {pokemon1.hp} HP.")
    #applies status damage/sleep curing
    if pokemon1.status=="Burn":
        burndamage=int(0.0625*pokemon1.maxhp)
        pokemon1.hp=max(0,pokemon1.hp-burndamage)

        if printmessages:
            print(f"{pokemon1.name} is hurt by its burn and loses {burndamage} HP! It now has {pokemon1.hp} HP.")

    elif pokemon1.status=="Poison":
        poisondamage=int(0.0625*pokemon1.maxhp)
        pokemon1.hp=max(0,pokemon1.hp-poisondamage)

        if printmessages:
            print(f"{pokemon1.name} is hurt by poison and loses {poisondamage} HP! It now has {pokemon1.hp} HP.")

    elif pokemon1.status=="Badly Poisoned":
        #makes toxic damage increase with each turn
        pokemon1.statuscounter+=1

        if pokemon1.statuscounter>15:
            pokemon1.statuscounter=15
        toxdamage=int(pokemon1.statuscounter/16*pokemon1.maxhp)
        pokemon1.hp=max(0,pokemon1.hp-toxdamage)

        if printmessages:
            print(f"{pokemon1.name} is hurt by toxic and loses {toxdamage} HP! It now has {pokemon1.hp} HP.")

    elif pokemon1.status=="Sleep":
        pokemon1.statuscounter+=1
        if pokemon1.statuscounter==3:
            pokemon1.status=None
            pokemon1.statuscounter=0
            if printmessages:
                print(f"{pokemon1.name} woke up")
        elif printmessages and pokemon1.statuscounter>1:
            if (input("Did Sleep wear off (Y/N): "))=="Y":
                pokemon1.status=None
                pokemon1.statuscounter=0
                print(f"{pokemon1.name} woke up")

    elif pokemon1.status=="Freeze":
        if printmessages:
            if (input("Did Freeze wear off (Y/N): "))=="Y":
                pokemon1.status=None
                print(f"{pokemon1.name} thawed")

    #Checks for status removal
    if pokemon1.othereffects.get("Confusion",0)>0:
        pokemon1.othereffects["Confusion"]+=1
        if pokemon1.othereffects.get("Confusion",0)==6:
            pokemon1.othereffects["Confusion"]=0
            if printmessages:
                print(f"{pokemon1.name}'s Confusion wore off")
        elif printmessages and pokemon1.othereffects.get("Confusion",0)>=3:
            if (input("Did Confusion wear off (Y/N): "))=="Y":
                pokemon1.othereffects["Confusion"]=0
                print(f"{pokemon1.name}'s Confusion wore off")

    if pokemon1_team.tailwind>0:
        pokemon1_team.tailwind-=1
        if pokemon1_team.tailwind==0:
            print(f"{pokemon1.name}'s team's tailwind wore off")
        

    if pokemon1.othereffects.get("Taunt",0)==5:
        pokemon1.othereffects["Taunt"]=0
        if printmessages:
            print(f"{pokemon1.name}'s Taunt wore off")

    #TODO check if speed matters
    if pokemon1.othereffects.get("Encore",0)>0:
        pokemon1.othereffects["Encore"]+=1
        if pokemon1.othereffects.get("Encore",0)==4:
            pokemon1.othereffects["Encore"]=0
            if printmessages:
                print(f"{pokemon1.name}'s Encore wore off")
    
    if pokemon1.othereffects.get("Raging",0)>0:
        pokemon1.othereffects["Raging"]+=1
        if pokemon1.othereffects.get("Raging",0)==4:
            pokemon1.othereffects["Raging"]=0
            pokemon1.othereffects["Confusion"]=1
            if printmessages:
                print(f"{pokemon1.name} became confused due to fatigue")
        elif printmessages:
            if (input("Did Raging wear off (Y/N): "))=="Y":
                pokemon1.othereffects["Raging"]=0
                pokemon1.othereffects["Confusion"]=1
                print(f"{pokemon1.name} became confused due to fatigue")


    if pokemon1.othereffects.get("Throat Chop",0)>0:
        pokemon1.othereffects["Throat Chop"]-=1
        if pokemon1.othereffects["Throat Chop"]==0:
            if printmessages:
                print(f"{pokemon1}'s Throat Chop wore off")

    if pokemon1.othereffects.get("Heal Block",0)>0:
        pokemon1.othereffects["Heal Block"]+=1
        if pokemon1.othereffects.get("Heal Block",0)==3:
            pokemon1.othereffects["Heal Block"]=0
            if printmessages:
                print(f"{pokemon1.name}'s Heal Block wore off")

    if pokemon1.othereffects.get("Binded",0)==5 and printmessages:
        if (input("Did Binding wear off (Y/N): "))=="Y":
            pokemon1.othereffects["Binded"]=0
            print(f"{pokemon1.name}'s Binding wore off")
    elif pokemon1.othereffects.get("Binded",0)>=6:
        pokemon1.othereffects["Binded"]=0
        if printmessages:
            print(f"{pokemon1.name}'s Binding wore off")

    if pokemon1.othereffects.get("Leech Seed",0)>0 and pokemon1.hp>0 and pokemon2.hp>0:
        leechdamage=int(0.0625*pokemon1.maxhp)
        pokemon1.hp=max(0,pokemon1.hp-leechdamage)
        if pokemon2.othereffects.get("Heal Block",0)==0:
            if pokemon2.substitutehp>0:
                pokemon2.substitutehp=min(pokemon2.maxhp//4,pokemon2.substitutehp+leechdamage)
            else:
                pokemon2.hp=min(pokemon2.maxhp,pokemon2.hp+leechdamage)

        if printmessages:
            print(f"{pokemon1.name} is hurt by Leech Seed and loses {leechdamage} HP! It now has {pokemon1.hp} HP. {pokemon2.name} heals {leechdamage} HP and now has {pokemon2.hp} HP.")

    if pokemon1.othereffects.get("Salt Cure",0)>0:
        if pokemon1.type1 in ["water","steel"] or (pokemon1.type2 and pokemon1.type2 in ["water","steel"]):
            saltdamage=int(0.25*pokemon1.maxhp)
        else:
            saltdamage=int(0.125*pokemon1.maxhp)

        pokemon1.hp=max(0,pokemon1.hp-saltdamage)

        if printmessages:
            print(f"{pokemon1.name} is hurt by Salt Cure and loses {saltdamage} HP! It now has {pokemon1.hp} HP.")

    if pokemon1.othereffects.get("Curse",0)>0:
        cursedamage=int(0.25*pokemon1.maxhp)
        pokemon1.hp=max(0,pokemon1.hp-cursedamage)

        if printmessages:
            print(f"{pokemon1.name} is hurt by Curse and loses {cursedamage} HP! It now has {pokemon1.hp} HP.")

    if pokemon1.othereffects.get("Binded",0)>0:
        bounddamage=pokemon1.maxhp//8
        pokemon1.hp=max(0,pokemon1.hp-bounddamage)
        pokemon1.othereffects["Binded"]+=1
        if printmessages:
            print(f"{pokemon1.name} is hurt by the trap and loses {bounddamage} HP! It now has {pokemon1.hp} HP.")

    for i in ["Reflect","Light Screen", "Aurora Veil"]:
        if i in pokemon1_team.screens:
            pokemon1_team.screens[i]-=1
            if pokemon1_team.screens[i]==0:
                if printmessages:
                    print(f"{pokemon1.name}'s {i} wore off")
    #Wish
    if pokemon1_team.wishing[0]>=0:
        #heals if time
        if pokemon1_team.wishing[0]==0 and pokemon1.othereffects.get("Heal Block",0)==0:
            pokemon1.hp=min(pokemon1.maxhp,pokemon1.hp+pokemon1_team.wishing[1])
            if printmessages:
                print(f"{pokemon1.name} healed to {pokemon1.hp} using wish")
            pokemon1_team.wishing[1]=0
        #decreases time by 1
        pokemon1_team.wishing[0]-=1

    #Trick Room counter
    if battle.fieldEffects.get("Trick Room",0)>0:
        battle.fieldEffects["Trick Room"]-=1
        if battle.fieldEffects["Trick Room"]==0 and printmessages:
            print("The effects of Trick Room wore off")

    if pokemon1.othereffects.get("Perish Song")>0:
        pokemon1.othereffects["Perish Song"]-=1
        if pokemon1.othereffects["Perish Song"]==0:
            pokemon1.hp=0
            if printmessages:
                print(f"{pokemon1.name} fainted to perish song")

    if pokemon1_team.futuresight[0]>=0:
        pokemon1_team.futuresight[0]-=1
        if pokemon1_team.futuresight[0]==0:
            pokemon1.hp=max(0,pokemon1.hp-calculateDamage(pokemon1_team.futuresight[1],loadMove("Future Sight"),pokemon1, battle, reducePP=False))
            pokemon1_team.futuresight=[-1,None]

    if battle.fieldEffects.get("Grassy Terrain",0)>0 and (pokemon1.type1!="flying" and pokemon1.type2!="flying"):
        pokemon1.hp=max(pokemon1.maxhp,pokemon1.hp+pokemon1.maxhp//16)
        if printmessages:
            print(f"{pokemon1.name} was healed due to grassy terrain")

    for i in ["Electric Terrain","Grassy Terrain","Psychic Terrain","Misty Terrain"]:
        if battle.fieldEffects.get(i,0)>0:
            battle.fieldEffects[i]-=1
            if battle.fieldEffects[i]==0 and printmessages:
                print(i+" wore off")

    if pokemon1.firstturnin:
        pokemon1.firstturnin=False

    #prints if pokemon dies
    if pokemon1.hp==0 and pokemon1initialhp>0:
        if printmessages:
            print(f"{pokemon1.name} fainted due to after-turn effects!")
        return True

def getSpeed(player, opponent, battle):
    playerparamult=1.0
    opponentparamult=1.0

    #halves speed if para
    if player.status=="Paralyze":
        playerparamult=0.5
    if opponent.status=="Paralyze":
        opponentparamult=0.5

    #calcs speed accounting for boosts
    player_speed = player.maxspeed * ((2 + player.spdboost) / 2 if player.spdboost > 0 else 2 / (2 - player.spdboost) if player.spdboost < 0 else 1) * playerparamult
    opponent_speed = opponent.maxspeed * ((2 + opponent.spdboost) / 2 if opponent.spdboost > 0 else 2 / (2 - opponent.spdboost) if opponent.spdboost < 0 else 1) * opponentparamult
    
    if battle.fieldEffects.get("Trick Room",0)>0:
        player_speed=(10000-player_speed)%8192
        opponent_speed=(10000-opponent_speed)%8192

    if player.team.tailwind>0:
        player_speed*=2
    
    if opponent.team.tailwind>0:
        opponent_speed*=2

    #returns speeds
    return player_speed, opponent_speed

def bestSwitch(player_team,opponent_team,battle,printmessages=True):
    #declares max score and best switch
    max_score=-float('inf')
    best_switch=-1
    #stimulates every switch with 1 turn ahead
    for i in player_team.validswitches():
        player_copy=copy.deepcopy(player_team)
        opponent_copy=copy.deepcopy(opponent_team.active())
        player_copy.switch(i,opponent_copy)
        score=moveEval(player_copy,opponent_copy,battle,lookahead=1,switchEval=True)[0]
        if score>max_score:
            max_score=score
            best_switch=i
    return best_switch

def getPlayerSwitch():

    #asks which pokemon to switch in
    switchpkmn=input("Which pokemon do you want to switch in? ")

    #switches in inputted pokemon
    # for pkmn in player_team.pokemon:
    #     if pkmn.name==switchpkmn and pkmn.hp>0:
    #         player_team.switch(player_team.pokemon.index(pkmn),opponent_team.active())
    #         print(f"{pkmn.name} was switched in")
    #         break

def pokemon_from_model(m: PokemonModel) -> Pokemon:
    moves=[]
    for move_model in m.moves:
        moves.append(loadMove(move_model.name))
    data = m.model_dump(exclude={"moves"})
    return Pokemon(**data, moves=moves)

def team_from_model(m: TeamModel) -> Team:
    pokemon_list = [pokemon_from_model(p) for p in m.pokemon]
    team = Team(m.name, pokemon_list)
    team.active_index = m.active_index
    return team

#creates player and opponent teams
#TODO implement with frontend
# player_team =Team([
#     Pokemon(
#         name="Dragonite",
#         hp=386, maxspeed=259, attack=328, spattack=236, defense=226, spdefense=236,
#         moves=[
#         loadMove("Dragon Dance"),loadMove("Extreme Speed"),loadMove("Dragon Tail"),loadMove("Earthquake")], 
#         type1="Dragon", type2="Flying"),
#     Pokemon(
#         name="Metagross",
#         hp=364, maxspeed=176,attack=405,defense=296,spattack=203,spdefense=217,
#         moves=[loadMove("Psychic Fangs"),loadMove("Bullet Punch"),loadMove("Iron Head"),loadMove("Earthquake")],
#         type1="Steel",type2="Psychic")])

# opponent_team = Team([
#     Pokemon(
#         name="Togekiss",
#         hp=350, maxspeed=260, attack=182, spattack=200, defense=200, spdefense=250,
#         type1="Fairy", type2="Flying",
#         moves=[loadMove("Air Slash")]),
#     Pokemon(
#         name="Great Tusk",
#         hp=371,attack=361,defense=298,spattack=127,spdefense=143,maxspeed=300,
#         type1="Ground",type2="Fighting"
# )])

def serialize_action(action):
    if action[0] == "switch":
        return {"action_type": "switch", "pokemon_index": action[1]}
    else:
        return {"action_type": "move", "move_name": action[1].name}

BATTLES: Dict[str, dict] = {}

@app.post("/create_battle")
def create_battle(player_team_data: TeamModel, opponent_team_data: TeamModel):
    battle_id = str(uuid4())

    BATTLES[battle_id] = BattleState(team_from_model(player_team_data),team_from_model(opponent_team_data))


@app.post("/predict_turn/{battle_id}")
def process_turn(battle_id: str, turn_request: TurnRequest):
    battle = BATTLES.get(battle_id)
    if not battle:
        raise HTTPException(status_code=404, detail="Battle not found")
    
    #asks for number of lookahead turns
    lookaheadturns=turn_request.lookahead_turns
    
    player_team = battle.player
    opponent_team = battle.opponent

    # Plan the next turns before starting
    if (battle.force_recalc or battle.plan_index >= len(battle.move_plan)):
        sim_battle= copy.deepcopy(BATTLES.get(battle_id))
        if (player_team.active().othereffects.get("Binded",0)>0 and (player_team.active().type1!="ghost" or player_team.active().type2!="ghost")):
            battle.plan_score, battle.move_plan = moveEval(sim_battle.player, sim_battle.opponent, sim_battle, lookahead=lookaheadturns,switchEval=True)
        else:
            battle.plan_score, battle.move_plan = moveEval(sim_battle.player, sim_battle.opponent, sim_battle, lookahead=lookaheadturns)
        battle.plan_index = 0
        battle.force_recalc = False
    print(f"Initial plan: {[("switch",player_team.pokemon[m[1]].name)if m[0]=="switch" else m[1].name for m in battle.move_plan]} (Score: {battle.plan_score})")

    battle.pending_player_move = battle.move_plan[battle.plan_index]
    battle.plan_index += 1

    return {"predicted_action": serialize_action(battle.pending_player_move)}

@app.post("/get_opp_move/{battle_id}")
def get_opp_move(battle_id: str, opp_move_request: OpponentMoveRequest):
    battle = BATTLES.get(battle_id)
    if not battle:
        raise HTTPException(status_code=404, detail="Battle not found")
    
    opponent_team = battle.opponent

    # Update opponent's move based on the request
    if opp_move_request.did_switch:
        battle.pending_opponent_move = ("switch", opp_move_request.switchIndex)
        if opp_move_request.switchIndex>len(opponent_team.pokemon)-1:
            opponent_team.pokemon.append(pokemon_from_model(opp_move_request.new_pokemon))
            battle.force_recalc = True
            
    else:
        chosen_move_name = opp_move_request.move_name
        new_move = False

        if chosen_move_name not in [move.name for move in opponent_team.active().moves]:
            opponent_team.active().moves.append(loadMove(chosen_move_name))
            new_move = True

        if new_move:
            battle.force_recalc = True

        battle.pending_opponent_move = ("move", loadMove(chosen_move_name))

    return {"message": "Opponent move updated successfully"}

@app.post("/execute_turn/{battle_id}")
def execute_turn(battle_id: str):
    battle = BATTLES.get(battle_id)
    if not battle:
        raise HTTPException(status_code=404, detail="Battle not found")
    
    if not battle.pending_player_move or not battle.pending_opponent_move:
        raise HTTPException(status_code=400, detail="Pending moves not set for both players")

    player_team = battle.player
    opponent_team = battle.opponent

    recalc=[False,""]

    #checks if switching or using a move passes appropriate args into turn damage
    planned_action = battle.pending_player_move

    if battle.turnstep=="1st":
        battle.turnstep="2nd"
        recalc=miniTurnDamage(player_team, opponent_team, planned_action,battle)
    else:
        if planned_action[0]=="switch":
            switch_target = player_team.pokemon[planned_action[1]]
            recalc=turnDamage(player_team.active(), opponent_team.active(), ("switch", switch_target), battle.pending_opponent_move,battle)
        else:
            planned_move = planned_action[1]
            recalc = turnDamage(player_team.active(), opponent_team.active(), planned_move, battle.pending_opponent_move,battle)
        if battle.phase=="awaiting_switch_input":
            return {"status": "awaiting_switch_input", "reason": recalc[1]}
    if player_team.active().hp>0:
        afterturneffects(player_team,opponent_team)
    if opponent_team.active().hp>0:
        afterturneffects(opponent_team,player_team)
    #faint check and provides free switch
    if opponent_team.active().hp==0:
        return {"status": "awaiting_switch_input", "reason": "Opponent fainted."}

    if player_team.active().hp==0:
        switchIndex=bestSwitch(player_team, opponent_team,battle)
        if switchIndex>=0:
            player_team.switch(switchIndex, opponent_team.active())
            if player_team.healingwish:
                player_team.active().hp=player_team.active().maxhp
                player_team.active().status=None
                player_team.healingwish=False
            print(f"{player_team.active().name} was switched in")
        else:
            print("No valid switches available!")
        recalc=True
    #forces recalculation of plan if needed
    if recalc:
        battle.force_recalc = True
    battle.plan_index += 1
    battle.phase="awaiting_moves"
    return {"message": "Turn processed successfully"}

@app.post("/return_opp_switch/{battle_id}")
def return_opp_switch(battle_id: str, switch_request: SwitchRequest):
    battle = BATTLES.get(battle_id)
    if not battle:
        raise HTTPException(status_code=404, detail="Battle not found")
    
    battle.opponent.switch(switch_request.switchIndex, battle.player.active())


    return execute_turn(battle_id)