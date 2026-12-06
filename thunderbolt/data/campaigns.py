"""The ten campaigns: theatre, palette, allowed hazards, target pool and story framing."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

Colour = tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    key: str
    sky_top: Colour
    sky_bottom: Colour
    ground_a: Colour
    ground_b: Colour
    grid: Colour
    fog: Colour
    water: bool = False
    stars: bool = False
    props: tuple[str, ...] = ()
    prop_density: float = 1.0          # props per 100 m of level, per side


@dataclass(frozen=True)
class Campaign:
    number: int
    key: str
    title: str
    location: str
    year: str
    theme: Theme
    hazards: tuple[str, ...]              # hazard kinds the generator may place
    soft_targets: tuple[str, ...]         # primary/secondary target pool
    boss_kind: str
    boss_name: str
    time_of_day: str = "day"
    precipitation: str = "none"
    wind: tuple[float, float] = (0.0, 2.0)      # min/max |wind| m/s
    fog: tuple[float, float] = (650.0, 650.0)   # fog distance range (far -> near over the campaign)
    moving_pool: tuple[str, ...] = ()           # kinds that may move in this campaign
    intro: str = ""
    map_pos: tuple[float, float] = (0.5, 0.5)   # position on the war-room map, 0..1
    briefings: tuple[str, ...] = ()             # 9 lines for levels 1-9 (boss has its own)
    boss_briefing: str = ""
    outro: str = ""


DESERT = Theme("desert", (112, 158, 196), (226, 204, 160), (204, 176, 118), (190, 162, 106),
               (160, 134, 88), (226, 206, 170), props=("palm", "tent", "ridge"), prop_density=0.9)
MEDITERRANEAN = Theme("mediterranean", (86, 140, 200), (210, 200, 170), (150, 150, 92), (136, 138, 82),
                      (110, 110, 70), (204, 196, 176), props=("building", "palm", "pine", "church"), prop_density=1.1)
ATLANTIC = Theme("atlantic", (120, 130, 140), (170, 176, 180), (62, 80, 100), (56, 72, 92),
                 (80, 100, 120), (170, 176, 180), water=True, props=(), prop_density=0.0)
BOCAGE = Theme("bocage", (210, 150, 110), (236, 210, 170), (92, 128, 70), (82, 116, 62),
               (70, 96, 54), (230, 206, 176), props=("pine", "building", "church", "hospital"), prop_density=1.3)
FJORD = Theme("fjord", (150, 170, 190), (200, 206, 212), (54, 78, 100), (48, 70, 92),
              (80, 104, 128), (200, 206, 212), water=True, props=("ridge", "pine"), prop_density=1.4)
RUHR_NIGHT = Theme("ruhr_night", (12, 16, 30), (48, 44, 60), (40, 40, 46), (34, 34, 40),
                   (60, 60, 68), (40, 38, 52), stars=True, props=("building", "ruin", "church"), prop_density=1.2)
WINTER = Theme("winter", (150, 162, 178), (216, 222, 230), (214, 220, 228), (212, 216, 222),
               (180, 186, 194), (216, 222, 230), props=("pine", "building", "ruin"), prop_density=1.0)
PACIFIC = Theme("pacific", (70, 150, 220), (190, 225, 240), (40, 140, 160), (34, 128, 150),
                (60, 160, 180), (190, 225, 240), water=True, props=("palm",), prop_density=0.6)
ARDENNES = Theme("ardennes", (120, 124, 130), (168, 170, 172), (70, 78, 64), (62, 70, 58),
                 (90, 96, 84), (168, 170, 172), props=("pine", "pine", "building", "church"), prop_density=1.8)
BERLIN = Theme("berlin", (120, 40, 40), (200, 120, 80), (70, 64, 60), (62, 56, 54),
               (96, 88, 84), (170, 110, 80), props=("ruin", "ruin", "building", "hospital"), prop_density=1.6)

CAMPAIGNS: tuple[Campaign, ...] = (
    Campaign(1, "africa", "Desert Trials", "Western Desert, Libya", "1942", DESERT,
             hazards=(), soft_targets=("depot", "tent", "fuel_dump"), boss_kind="tank",
             boss_name="Panzer Supply Column", wind=(1.0, 4.0), moving_pool=(),
             precipitation="sand", map_pos=(0.47, 0.78),
             intro="Project Thunderbolt is a radio-guided missile nobody in Cairo believes in. "
                   "You have ten sorties over the Western Desert to change their minds.",
             briefings=(
                 "First live drop. A derelict supply depot in the sand. Keep the nose level, ride the motor, and put it on the roof.",
                 "Afrika Korps tents at a forward airstrip. The wind is up from the south; lean into it early.",
                 "A fuel dump feeding their recon patrols. Fuel burns slowly in this heat. Do not waste the missile.",
                 "Two depots this time. Control says hit the big one; the second is a bonus if the blast reaches.",
                 "Night-cooled air means less drift. Make the most of it: the target is small and far.",
                 "Sandstorm on the edge of the map. Visibility is poor and the wind will push you hard.",
                 "The Italians left a water depot behind a ridge. Clear the ridge, then dive onto it.",
                 "A column stopped to refuel. Trucks are parked tight; a central hit takes several.",
                 "Final test before the brass arrive. Long range, strong wind. Prove the guidance works.",
             ),
             boss_briefing="A Panzer supply column is strung out along the coast road. The lead tank is the target. "
                           "General Ritchie is watching from the escort aircraft. Do not miss.",
             outro="Cairo signs the order that night. Thunderbolt is going to war."),
    Campaign(2, "italy", "Mare Nostrum", "Sicily and the Italian coast", "1943", MEDITERRANEAN,
             hazards=("flak_light",), soft_targets=("depot", "truck", "halftrack", "fuel_dump", "building"),
             boss_kind="bunker", boss_name="Coastal Gun Battery", wind=(0.0, 3.0),
             moving_pool=("truck", "halftrack"), map_pos=(0.52, 0.62),
             intro="Operation Husky. The Germans are pulling back up the boot and moving everything at night. "
                   "Your missile must learn to hit things that move.",
             briefings=(
                 "A truck crawls along the coast road near Gela. Watch its heading and lead it. Light flak nearby.",
                 "Half-tracks in a lemon grove. They keep rolling; aim for where they will be, not where they are.",
                 "An ammunition depot above Catania. Flak gunners have been told to expect you.",
                 "A convoy halted at a bridge approach. Hit the lead truck and the rest are stuck.",
                 "Messina ferry depot. The light flak is thicker here. Weave early; it costs less fuel than weaving late.",
                 "Two half-tracks and a fuel dump at Salerno. The dump is primary. The vehicles are bonus.",
                 "A command building in Naples' outskirts. There is a church across the square: do not touch it.",
                 "Moving trucks on the Volturno road, hidden by hills. Wait for the gap in the ridge.",
                 "The Gustav Line is forming. Supply trucks on a mountain switchback; flak on both sides.",
             ),
             boss_briefing="A coastal gun battery at Anzio has the landing beaches covered. Its concrete casemate is "
                           "thick. Our HE warhead should be enough if you put it dead centre. Flak will be heavy.",
             outro="The guns fall silent. Allied landing craft reach the beach. Rome is next, but not for you."),
    Campaign(3, "biscay", "Grey Wolves", "Bay of Biscay", "1943", ATLANTIC,
             hazards=("flak_light", "balloon"), soft_targets=("ship", "depot", "fuel_dump"),
             boss_kind="uboat_pen", boss_name="U-boat Pen, Lorient", wind=(2.0, 6.0),
             moving_pool=("ship",), fog=(650.0, 520.0), map_pos=(0.36, 0.52),
             intro="U-boats are sinking a ship a day. Coastal Command wants Thunderbolt over the Bay: "
                   "supply ships, escorts and, when the SAP warhead is ready, the pens themselves.",
             briefings=(
                 "A supply ship running for Brest. Ships drift. So do you, in this wind. Correct early.",
                 "Harbour fuel tanks at Saint-Nazaire under barrage balloons. Fly over the cables, not through.",
                 "An escort trawler on patrol. It turns slowly; it is the sea that will move you.",
                 "Two freighters anchored at La Pallice. Balloons overhead, flak on the quay.",
                 "A tanker in the channel. Long run, heavy swell, and the gunners have had practice.",
                 "Dock warehouses at Bordeaux. Flak and balloons. Pick a lane and commit.",
                 "A minesweeper moving fast across your path. Lead it by more than feels right.",
                 "The fog has come in. Target lock would help here, if the hangar can afford it.",
                 "Supply ship under escort. Hit the ship; the escort's flak will try to stop you.",
             ),
             boss_briefing="The U-boat pens at Lorient have four metres of reinforced concrete. A plain HE warhead "
                           "will bounce off. Fit the SAP warhead, thread the balloon cables, and strike the pen door.",
             outro="One pen door is gone and two boats with it. Doenitz moves the rest to Norway."),
    Campaign(4, "normandy", "Atlantic Wall", "Normandy", "1944", BOCAGE,
             hazards=("flak_light", "flak_heavy", "balloon"), soft_targets=("bunker", "depot", "truck", "building", "flak_gun"),
             boss_kind="bunker", boss_name="Bunker Complex, Pointe du Hoc", wind=(0.0, 3.0),
             moving_pool=("truck",), map_pos=(0.40, 0.44),
             intro="Spring 1944. Before the landings, the Atlantic Wall must be softened. Heavy flak batteries "
                   "now aim at you instead of filling the sky at random.",
             briefings=(
                 "A radar station behind the dunes. Dawn light, calm air, and the first heavy flak battery.",
                 "Casemated gun at Longues. Armoured: you need SAP or better. Aimed flak will lead your course.",
                 "Supply trucks on the Bayeux road. A hospital sits beside it; the Red Cross is off limits.",
                 "A flak battery itself. Dive onto the gun while the others shoot at where you were.",
                 "Fuel depot in a bocage lane. Hedgerows hide it until late. Trust the reticle.",
                 "Two bunkers, one is a decoy made of timber. The briefing photo shows the real one has a periscope.",
                 "Command post in a chateau. Church and village around it. Precision, not power.",
                 "Barrage balloons over a railway yard, heavy flak beyond. Go high early, drop late.",
                 "The night before. A battery that covers Omaha. Flak is everywhere. Fly like it matters.",
             ),
             boss_briefing="Pointe du Hoc. Six casemates, heavy flak, and the Rangers climb those cliffs at dawn. "
                           "The command bunker in the centre is the target. Nothing else will do.",
             outro="At 0630 the Rangers find the command bunker already burning."),
    Campaign(5, "norway", "The Lonely Queen", "Norwegian fjords", "1944", FJORD,
             hazards=("flak_heavy", "balloon", "wall"), soft_targets=("ship", "depot", "fuel_dump", "flak_gun"),
             boss_kind="battleship", boss_name="Tirpitz", wind=(1.0, 5.0),
             moving_pool=("ship",), fog=(620.0, 480.0), map_pos=(0.50, 0.18),
             intro="The battleship Tirpitz sits in a fjord so narrow the bombers cannot line up. "
                   "A missile can fly where a bomber cannot. First, learn the fjords.",
             briefings=(
                 "A supply ship in Altafjord. Rock walls on both sides; the channel bends left.",
                 "Fuel barges beneath a cliff. The fjord narrows to forty metres. Keep the wings level.",
                 "Flak battery on a headland. Approach low along the water and climb at the last second.",
                 "A destroyer moving down the fjord. Walls, balloons and a moving target. Breathe.",
                 "Harbour depot at Tromso. The fog sits on the water today. Trust the heading.",
                 "Anti-aircraft ship anchored mid-fjord. Its flak is accurate. Weave through the walls.",
                 "A tanker in a side fjord. The entrance is a slot between two cliffs.",
                 "Smoke generators ring the anchorage: fog you can see through only with Radar.",
                 "The escort screen. Hit the lead destroyer so the big ship is alone tomorrow.",
             ),
             boss_briefing="Tirpitz. Armour belt, smoke screens, flak from the ship and both shorelines, and a "
                           "fjord that bends twice. SAP warhead minimum. Hit her amidships.",
             outro="Tirpitz lists, settles and rolls. The Home Fleet can finally leave Scapa Flow."),
    Campaign(6, "ruhr", "Night Shift", "Ruhr valley, Germany", "1944", RUHR_NIGHT,
             hazards=("flak_heavy", "balloon", "searchlight"), soft_targets=("building", "depot", "fuel_dump", "bunker"),
             boss_kind="dam", boss_name="Sorpe Dam", wind=(0.0, 3.0), time_of_day="night",
             fog=(560.0, 420.0), map_pos=(0.55, 0.42),
             intro="Bomber Command flies at night. So, now, do you. Searchlights sweep the sky; "
                   "caught in a beam, every gun in the valley finds you at once.",
             briefings=(
                 "A synthetic fuel plant at Gelsenkirchen. Searchlights sweep slow. Time your run between beams.",
                 "Steelworks furnace hall. The decoy plant next door is painted canvas; look for the chimney smoke.",
                 "Rail depot at Hamm. Balloons in the dark. The reticle is your only friend.",
                 "A power station on the Ruhr. Heavy flak, two searchlights, no moon.",
                 "Bunker housing the valley's flak control. Armoured. Hit it and the guns go quiet for a night.",
                 "Chemical works at Leverkusen. The hospital on the river bank is not a target.",
                 "Three searchlights in a line. Cross them at an angle, never straight down the row.",
                 "Marshalling yard, Dortmund. Decoy fires burn to the east. The real yard is dark.",
                 "The valley's last big battery. Take it out and tomorrow's run is survivable.",
             ),
             boss_briefing="The Sorpe Dam. Lancasters failed to breach it. A missile flying down the reservoir can "
                           "strike the base of the wall where the earth core is weakest. Searchlights and heavy flak all the way.",
             outro="The wall does not break, but the crack is enough. The Ruhr goes dark for a month."),
    Campaign(7, "east", "White Steel", "Eastern Front, Poland", "Winter 1944", WINTER,
             hazards=("flak_light", "flak_heavy", "balloon", "wall"), soft_targets=("train", "depot", "tank", "halftrack", "fuel_dump"),
             boss_kind="train", boss_name="Armoured Train 'Panzerzug 61'", wind=(3.0, 8.0),
             precipitation="snow", fog=(520.0, 360.0), moving_pool=("train", "halftrack"), map_pos=(0.66, 0.40),
             intro="On loan to the Soviets, flying from a frozen strip. Trains are the enemy here: "
                   "fast, long, and the locomotive is the only part worth hitting.",
             briefings=(
                 "A supply train on the open steppe. Hit the locomotive, the first car. Blizzard gusts all day.",
                 "Fuel depot behind a snow fence. The fence counts as a wall. Go over it.",
                 "A train inside a cutting. Rock walls, moving target, drift. Nothing is easy here.",
                 "Tank park near Warsaw. Light flak, heavy snow. The tanks are the target.",
                 "Troop train at speed. You must lead it by a full train length.",
                 "Rail bridge approach with heavy flak on both banks. Trains wait their turn to cross.",
                 "White-out. Draw distance is nothing. Radar shows the flak; your memory shows the rest.",
                 "Two trains crossing. Hit the locomotive of the one heading east.",
                 "Flak train. The target shoots back. Dive from above the gun angle.",
             ),
             boss_briefing="Panzerzug 61: an armoured train with its own flak cars, running at full speed through a cutting. "
                           "Hit the locomotive. SAP or better. Lead it, and lead it again.",
             outro="The train stops. The front moves west. Moscow sends a medal and a bottle."),
    Campaign(8, "pacific", "Blue Water", "Philippine Sea", "1944", PACIFIC,
             hazards=("flak_heavy", "fighter", "balloon"), soft_targets=("ship", "fuel_dump", "depot", "flak_gun"),
             boss_kind="carrier", boss_name="Carrier Zuikaku", wind=(1.0, 4.0),
             moving_pool=("ship",), map_pos=(0.90, 0.72),
             intro="Transferred to the Pacific Fleet. The Japanese fly interceptors at anything that crosses "
                   "the fleet, including your missile. Learn to dodge tracers.",
             briefings=(
                 "A transport off Saipan. The first fighter will come straight at you. Jink in altitude.",
                 "Fuel dump on a jungle airstrip. Flak from the tree line, Zeros overhead.",
                 "A destroyer at speed. Fighters attack from the sun; watch the tracer stream.",
                 "Supply depot on Guam. Two fighters this time, and the flak knows your height.",
                 "Oiler in the lagoon. Balloons over the reef, fighters inside.",
                 "Flak ship. Hit the gun platform amidships before the fighters arrive.",
                 "A cruiser turning hard. Lead the turn; the reticle lock predicts it.",
                 "Airfield fuel farm, dawn. Three fighters, light flak. Keep changing altitude.",
                 "The screen around the carrier. Hit the picket destroyer and open the lane.",
             ),
             boss_briefing="The carrier Zuikaku, last of the Pearl Harbor fleet, turning into the wind to launch. "
                           "Fighters, heavy flak, a moving armoured target. Hit the flight deck as she turns.",
             outro="Zuikaku burns from bow to stern. Admiral Ozawa's flag comes down."),
    Campaign(9, "ardennes", "Fog of War", "The Ardennes", "December 1944", ARDENNES,
             hazards=("flak_light", "flak_heavy", "balloon", "wall", "searchlight"),
             soft_targets=("tank", "halftrack", "truck", "depot", "fuel_dump", "building"),
             boss_kind="bridge", boss_name="Bridge over the Our", wind=(0.0, 3.0),
             precipitation="fog", fog=(420.0, 300.0), moving_pool=("tank", "halftrack", "truck"), map_pos=(0.47, 0.40),
             intro="The Germans attack through fog so thick the air force is grounded. "
                   "Thunderbolt flies by radar and nerve. Columns move through the forest; you must find them.",
             briefings=(
                 "A Panther column on a forest road. You will see it late. Radar sees it early.",
                 "Fuel dump at Stavelot the enemy is desperate to capture. Deny it to them.",
                 "Half-tracks in a village square. Church on the left. Fog everywhere.",
                 "A road junction with a flak battery. Hit the battery; the column behind is bonus.",
                 "King Tigers, slow but heading for Bastogne. Lead them through the trees.",
                 "Decoy column: wooden tanks on trucks. The real one has exhaust smoke.",
                 "Supply trucks on a ridge road with stone walls. Over the walls, onto the road.",
                 "Searchlights at dusk and fog. Beams make the fog glow; you can see them coming.",
                 "A command post in a hunting lodge. The forest hides everything until two hundred metres.",
             ),
             boss_briefing="The bridge over the Our is the only crossing feeding the offensive. Steel truss, flak on both banks, "
                           "fog on the river. Hit the central span. If it falls, the Bulge starves.",
             outro="The span drops into the river. By January the Germans are walking home."),
    Campaign(10, "berlin", "Thunderbolt Falls", "Berlin and Peenemunde", "1945", BERLIN,
             hazards=("flak_heavy", "balloon", "wall", "ring", "fighter", "searchlight"),
             soft_targets=("v2_bunker", "bunker", "building", "depot", "fuel_dump", "flak_gun"),
             boss_kind="v2_bunker", boss_name="V-2 Launch Bunker", wind=(2.0, 6.0), time_of_day="dusk",
             fog=(520.0, 400.0), moving_pool=("truck",), map_pos=(0.58, 0.36),
             intro="The war is ending but the rockets keep falling on London. The last sorties go to the launch "
                   "sites, through everything the Reich has left, and finally down the tunnel itself.",
             briefings=(
                 "A V-2 fuelling bunker outside Peenemunde. Rings of concrete blast shields: fly through them.",
                 "Liquid oxygen plant. Fighters, the last of the Luftwaffe, come from the east.",
                 "Mobile launch trucks on the autobahn. Moving targets, heavy flak, dusk light.",
                 "Flak tower at the Zoo. Armoured, enormous. AP warhead if you have it.",
                 "Rail tunnel exit where the rockets are loaded. Rings mark the approach.",
                 "Command bunker under a ruined ministry. Hospital next door. Precision.",
                 "Three rings, two fighters, one battery. Fly the line, not the sky.",
                 "Fuel farm in the ruins. Searchlights make the smoke glow. The decoy burns already.",
                 "Final approach rehearsal: the real tunnel's twin. Rings the whole way down.",
             ),
             boss_briefing="The last V-2 launch bunker: a tunnel in a hillside ringed with blast shields, flak on the "
                           "slopes, fighters above. Fly down the tunnel and detonate at the launch table. This is the one.",
             outro="The rocket on the table never flies. Three weeks later the war in Europe is over. "
                   "Project Thunderbolt is filed, classified, and forgotten by everyone except you."),
)

CAMPAIGN_BY_NUMBER: Mapping[int, Campaign] = {c.number: c for c in CAMPAIGNS}
THEMES: Mapping[str, Theme] = {c.theme.key: c.theme for c in CAMPAIGNS}


def campaign_for_level(level: int) -> Campaign:
    if not 1 <= level <= 100:
        raise ValueError(f"level {level} out of range 1..100")
    return CAMPAIGN_BY_NUMBER[(level - 1) // 10 + 1]
