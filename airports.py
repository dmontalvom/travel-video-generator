"""Coordinates (latitude, longitude) of the main airport of each city in cities.py.

Flights depart from and arrive at these points. Cities that are not here use their center.

The data comes from OurAirports (public domain).
"""

AIRPORTS = {
    "Lima": (-12.0219, -77.1143),  # LIM
    "Andahuaylas": (-13.7064, -73.3504),  # ANS
    "Arequipa": (-16.3408, -71.5695),  # AQP
    "Ayacucho": (-13.1548, -74.2044),  # AYP
    "Chiclayo": (-6.7892, -79.8283),  # CIX
    "Cusco": (-13.5357, -71.9388),  # CUZ
    "Huánuco": (-9.8788, -76.2048),  # HUU
    "Ilo": (-17.695, -71.344),  # ILQ
    "Iquitos": (-3.7847, -73.3088),  # IQT
    "Jauja": (-11.7831, -75.4734),  # JAU
    "Nazca": (-14.854, -74.9615),  # NZC
    "Pucallpa": (-8.3781, -74.5745),  # PCL
    "Puerto Maldonado": (-12.6136, -69.2286),  # PEM
    "Tacna": (-18.0533, -70.2758),  # TCQ
    "Cajamarca": (-7.1392, -78.4894),  # CJA
    "Chachapoyas": (-6.2019, -77.8562),  # CHH
    "Chimbote": (-9.1496, -78.5238),  # CHM
    "Jaén": (-5.5925, -78.774),  # JAE
    "Juliaca": (-15.4677, -70.1565),  # JUL
    "Piura": (-5.2058, -80.6164),  # PIU
    "Talara": (-4.5766, -81.2541),  # TYL
    "Tarapoto": (-6.5087, -76.3732),  # TPP
    "Trujillo": (-8.0824, -79.1088),  # TRU
    "Tumbes": (-3.5521, -80.3811),  # TBP
    "Yurimaguas": (-5.8938, -76.1182),  # YMS
    "Antofagasta": (-23.4453, -70.4452),  # ANF
    "Arica": (-18.3485, -70.3387),  # ARI
    "Calama": (-22.4982, -68.9036),  # CJC
    "Concepción (Chile)": (-36.7724, -73.0628),  # CCP
    "Copiapó": (-27.2612, -70.7792),  # CPO
    "Iquique": (-20.5363, -70.1814),  # IQQ
    "La Serena": (-29.9162, -71.1995),  # LSC
    "Osorno": (-40.6112, -73.061),  # ZOS
    "Puerto Montt": (-41.4431, -73.0941),  # PMC
    "Punta Arenas": (-53.0026, -70.8546),  # PUQ
    "Santiago": (-33.3903, -70.7947),  # SCL
    "Temuco": (-38.9259, -72.6515),  # ZCO
    "Valdivia": (-39.65, -73.0861),  # ZAL
    "Cuenca": (-2.8895, -78.9844),  # CUE
    "Esmeraldas": (0.9785, -79.6266),  # ESM
    "Guayaquil": (-2.1574, -79.8836),  # GYE
    "Latacunga": (-0.9068, -78.6158),  # LTX
    "Loja": (-3.9956, -79.3719),  # LOH
    "Machala": (-3.442, -79.997),  # ETR
    "Manta": (-0.9461, -80.6788),  # MEC
    "Quito": (-0.1254, -78.3543),  # UIO
    "Armenia": (4.4528, -75.7664),  # AXM
    "Barranquilla": (10.8896, -74.7808),  # BAQ
    "Bogotá": (4.7016, -74.1469),  # BOG
    "Bucaramanga": (7.1265, -73.1848),  # BGA
    "Cali": (3.5427, -76.3819),  # CLO
    "Cartagena": (10.4424, -75.513),  # CTG
    "Cúcuta": (7.9276, -72.5115),  # CUC
    "Ibagué": (4.4216, -75.1333),  # IBE
    "Leticia": (-4.1911, -69.942),  # LET
    "Manizales": (5.0296, -75.4647),  # MZL
    "Medellín": (6.1645, -75.4231),  # MDE
    "Montería": (8.8237, -75.8258),  # MTR
    "Neiva": (2.9501, -75.294),  # NVA
    "Pasto": (1.3967, -77.2909),  # PSO
    "Pereira": (4.8127, -75.7395),  # PEI
    "Popayán": (2.4544, -76.6093),  # PPN
    "Riohacha": (11.5262, -72.926),  # RCH
    "San Andrés": (12.5836, -81.7112),  # ADZ
    "Santa Marta": (11.1196, -74.2306),  # SMR
    "Villavicencio": (4.1679, -73.6138),  # VVC
    "Bariloche": (-41.1512, -71.1575),  # BRC
    "Buenos Aires": (-34.5594, -58.4155),  # AEP
    "Catamarca": (-28.5931, -65.7512),  # CTC
    "Comodoro Rivadavia": (-45.7869, -67.4634),  # CRD
    "Córdoba": (-31.3123, -64.2083),  # COR
    "Corrientes": (-27.4455, -58.7619),  # CNQ
    "El Calafate": (-50.2803, -72.0534),  # FTE
    "La Rioja": (-29.3816, -66.7958),  # IRJ
    "Mar del Plata": (-37.9342, -57.5733),  # MDQ
    "Mendoza": (-32.8317, -68.7929),  # MDZ
    "Neuquén": (-38.949, -68.1557),  # NQN
    "Posadas": (-27.3858, -55.9707),  # PSS
    "Puerto Iguazú": (-25.7373, -54.4734),  # IGR
    "Resistencia": (-27.4499, -59.0561),  # RES
    "Río Gallegos": (-51.6088, -69.3089),  # RGL
    "Rosario": (-32.9036, -60.785),  # ROS
    "Salta": (-24.856, -65.4862),  # SLA
    "San Juan": (-31.5715, -68.4182),  # UAQ
    "San Miguel de Tucumán": (-26.8374, -65.1042),  # TUC
    "San Salvador de Jujuy": (-24.3928, -65.0978),  # JUJ
    "Santa Fe": (-31.7117, -60.8117),  # SFN
    "Santiago del Estero": (-27.7656, -64.31),  # SDE
    "Ushuaia": (-54.8433, -68.2958),  # USH
}
