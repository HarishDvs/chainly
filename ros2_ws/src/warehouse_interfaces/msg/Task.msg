# A unit of robot work. id = chainly task id (internal charge/manual tasks use ids >= 2000000000).
uint32 id
string kind        # putaway | pick | charge | manual
string item_id
uint32 qty
string from_loc    # layout location id: dock, packing, chargerN, slot:ITM001 ...
string to_loc
string status      # queued | assigned | active | completed | requeued | failed | cancelled
string robot       # robotN, or empty while queued
