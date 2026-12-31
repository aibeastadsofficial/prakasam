"""Prakasam District categories and official location metadata."""

BUSINESS_CATEGORIES = [
    "Clothing and textile shops",
    "Gold and jewellery shops",
    "Retail shops",
    "Wholesale businesses",
    "Supermarkets and grocery stores",
    "Mobile and electronics shops",
    "Furniture shops",
    "Restaurants and hotels",
    "Bakeries and sweet shops",
    "Hospitals and clinics",
    "Medical and pharmacy shops",
    "Beauty parlours and salons",
    "Automobile showrooms",
    "Real estate companies",
    "Construction companies",
    "Hardware shops",
    "Electrical shops",
    "Interior designers",
    "Educational institutions",
    "Software and IT companies",
    "Manufacturing companies",
    "Agricultural businesses",
    "Travel agencies",
    "Local service providers",
    "Other small and large businesses",
]

COMPANY_CATEGORIES = {
    "Real estate companies",
    "Construction companies",
    "Software and IT companies",
    "Manufacturing companies",
}

# Prioritized commercial centers and mandals within current Prakasam District boundaries
# Coordinates represent town/mandal centers for bounded OpenStreetMap and Google Places queries.
PRAKASAM_LOCATIONS = [
    # Priority 1: District Headquarters & Major Commercial Hubs
    {"town": "Ongole", "mandal": "Ongole", "lat": 15.5057, "lon": 80.0499, "radius_m": 9000, "priority": 1},
    {"town": "Markapur", "mandal": "Markapur", "lat": 15.7364, "lon": 79.2703, "radius_m": 6000, "priority": 1},
    {"town": "Kanigiri", "mandal": "Kanigiri", "lat": 15.4050, "lon": 79.5122, "radius_m": 5500, "priority": 1},
    {"town": "Giddalur", "mandal": "Giddalur", "lat": 15.3775, "lon": 78.9265, "radius_m": 5500, "priority": 1},
    {"town": "Podili", "mandal": "Podili", "lat": 15.6050, "lon": 79.6150, "radius_m": 5000, "priority": 1},
    {"town": "Darsi", "mandal": "Darsi", "lat": 15.7745, "lon": 79.6790, "radius_m": 5000, "priority": 1},
    {"town": "Chimakurthy", "mandal": "Chimakurthy", "lat": 15.5819, "lon": 79.8669, "radius_m": 5000, "priority": 1},
    {"town": "Singarayakonda", "mandal": "Singarayakonda", "lat": 15.2530, "lon": 80.0290, "radius_m": 5000, "priority": 1},
    {"town": "Cumbum", "mandal": "Cumbum", "lat": 15.5867, "lon": 79.1100, "radius_m": 5000, "priority": 2},
    {"town": "Yerragondapalem", "mandal": "Yerragondapalem", "lat": 16.0211, "lon": 79.3025, "radius_m": 5000, "priority": 2},
    {"town": "Tangutur", "mandal": "Tangutur", "lat": 15.3514, "lon": 80.0145, "radius_m": 4500, "priority": 2},
    {"town": "Bestavaripeta", "mandal": "Bestavaripeta", "lat": 15.5453, "lon": 79.0928, "radius_m": 4500, "priority": 2},
    {"town": "Pamur", "mandal": "Pamur", "lat": 15.0956, "lon": 79.4125, "radius_m": 4500, "priority": 2},
    {"town": "Kondepi", "mandal": "Kondepi", "lat": 15.3833, "lon": 79.8500, "radius_m": 4500, "priority": 2},
    {"town": "Maddipadu", "mandal": "Maddipadu", "lat": 15.5844, "lon": 80.0086, "radius_m": 4500, "priority": 2},
    {"town": "Santhanuthalapadu", "mandal": "Santhanuthalapadu", "lat": 15.5333, "lon": 79.9333, "radius_m": 4500, "priority": 2},
    {"town": "Naguluppala Padu", "mandal": "Naguluppala Padu", "lat": 15.6500, "lon": 80.1333, "radius_m": 4500, "priority": 2},
    {"town": "Kothapatnam", "mandal": "Kothapatnam", "lat": 15.4367, "lon": 80.1658, "radius_m": 4500, "priority": 2},
    # Priority 3: Remaining Mandals & Villages
    {"town": "Ardhaveedu", "mandal": "Ardhaveedu", "lat": 15.6050, "lon": 79.0180, "radius_m": 4000, "priority": 3},
    {"town": "Chandra Sekhara Puram", "mandal": "Chandra Sekhara Puram", "lat": 15.1760, "lon": 79.2810, "radius_m": 4000, "priority": 3},
    {"town": "Donakonda", "mandal": "Donakonda", "lat": 15.8333, "lon": 79.4833, "radius_m": 4000, "priority": 3},
    {"town": "Dornala", "mandal": "Dornala", "lat": 15.8969, "lon": 79.0956, "radius_m": 4000, "priority": 3},
    {"town": "Hanumanthuni Padu", "mandal": "Hanumanthuni Padu", "lat": 15.4833, "lon": 79.3500, "radius_m": 4000, "priority": 3},
    {"town": "Komarolu", "mandal": "Komarolu", "lat": 15.2750, "lon": 79.0080, "radius_m": 4000, "priority": 3},
    {"town": "Konakanamitla", "mandal": "Konakanamitla", "lat": 15.6500, "lon": 79.4833, "radius_m": 4000, "priority": 3},
    {"town": "Kurichedu", "mandal": "Kurichedu", "lat": 15.8833, "lon": 79.6667, "radius_m": 4000, "priority": 3},
    {"town": "Marripudi", "mandal": "Marripudi", "lat": 15.4833, "lon": 79.7167, "radius_m": 4000, "priority": 3},
    {"town": "Mundlamuru", "mandal": "Mundlamuru", "lat": 15.7333, "lon": 79.8000, "radius_m": 4000, "priority": 3},
    {"town": "Peda Araveedu", "mandal": "Peda Araveedu", "lat": 15.8500, "lon": 79.2333, "radius_m": 4000, "priority": 3},
    {"town": "Pedacherlo Palle", "mandal": "Pedacherlo Palle", "lat": 15.2667, "lon": 79.4500, "radius_m": 4000, "priority": 3},
    {"town": "Ponnaluru", "mandal": "Ponnaluru", "lat": 15.3000, "lon": 79.7833, "radius_m": 4000, "priority": 3},
    {"town": "Pullalacheruvu", "mandal": "Pullalacheruvu", "lat": 16.0667, "lon": 79.4500, "radius_m": 4000, "priority": 3},
    {"town": "Racherla", "mandal": "Racherla", "lat": 15.4500, "lon": 78.9667, "radius_m": 4000, "priority": 3},
    {"town": "Tallur", "mandal": "Tallur", "lat": 15.7333, "lon": 79.8833, "radius_m": 4000, "priority": 3},
    {"town": "Tarlupadu", "mandal": "Tarlupadu", "lat": 15.6167, "lon": 79.3500, "radius_m": 4000, "priority": 3},
    {"town": "Tripurantakam", "mandal": "Tripurantakam", "lat": 16.0014, "lon": 79.4519, "radius_m": 4000, "priority": 3},
    {"town": "Veligandla", "mandal": "Veligandla", "lat": 15.3333, "lon": 79.3333, "radius_m": 4000, "priority": 3},
    {"town": "Zarugumilli", "mandal": "Zarugumilli", "lat": 15.3167, "lon": 79.9333, "radius_m": 4000, "priority": 3},
]

# Prakasam District overall bounding box (South, West, North, East) for district-wide OSM queries
PRAKASAM_BBOX = (14.95, 78.75, 16.20, 80.25)
