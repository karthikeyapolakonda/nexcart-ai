"""Idempotent seed script for NexCart's 36-product photo-accurate studio catalog (8 categories), demo users, and Neon embeddings."""

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

import app.db.models  # noqa: F401 - register all SQLAlchemy mappers
from app.account.models import User
from app.account.utils import hash_password
from app.ai.indexer import reindex_all
from app.db.config import async_session
from app.order.models import Order, OrderItem, OrderStatusEnum
from app.payment.models import Payment, PaymentGatewayEnum, PaymentStatusEnum
from app.product.models import Category, Product
from app.shipping.models import ShippingAddress, ShippingStatus, ShippingStatusEnum

CATEGORIES = [
    "Audio",
    "Electronics",
    "Workspaces",
    "Fitness & Outdoors",
    "Home & Living",
    "Smart Home",
    "Accessories",
    "Photography",
    "Kitchen",
    "Fragrances",
]

PRODUCTS = [
    # ---- Audio ----
    {
        "title": "Aether QuietPro ANC Headphones",
        "slug": "aether-quietpro-anc-headphones",
        "price": 11999,
        "stock_quantity": 18,
        "categories": ["Audio", "Electronics"],
        "description": "Silver over-ear hybrid active noise-cancelling wireless headphones built for flights, commutes, and deep focus coding sessions. 40mm dynamic drivers, 45-hour battery life, multipoint Bluetooth 5.4, USB-C fast charge, and plush memory-foam cushions.",
    },
    {
        "title": "PulseBuds Air Lite Wireless Earbuds",
        "slug": "pulsebuds-air-lite-earbuds",
        "price": 2999,
        "stock_quantity": 34,
        "categories": ["Audio", "Fitness & Outdoors"],
        "description": "Compact white true wireless earbuds with IPX5 sweat resistance, crisp call microphones, low-latency mode, and 32 hours total playback with the pocket USB-C charging case. Ideal for gym workouts, runs, and commutes.",
    },
    {
        "title": "FlexBeat Neckband Wireless Earphones",
        "slug": "velvetstitch-xl-desk-mat",
        "price": 1999,
        "stock_quantity": 35,
        "categories": ["Audio", "Fitness & Outdoors"],
        "description": "Featherweight magnetic neckband Bluetooth earphones with vibrant lime-yellow flex cable, 18-hour playback, fast 10-minute charge for 4 hours of audio, and secure in-ear sport tips for runs and daily calls.",
    },
    {
        "title": "Sonora Mini 360 Smart Speaker",
        "slug": "sonora-mini-360-speaker",
        "price": 4999,
        "stock_quantity": 14,
        "categories": ["Audio", "Smart Home"],
        "description": "Compact matte cosmic-grey spherical smart speaker with seamless acoustic fabric, glowing touch top surface, 360-degree room-filling audio, multi-room pairing, and crisp far-field voice microphones.",
    },
    {
        "title": "EchoPulse 360 Fabric Speaker",
        "slug": "soundbar-arc-compact",
        "price": 5999,
        "stock_quantity": 17,
        "categories": ["Audio", "Smart Home"],
        "description": "Cylindrical charcoal woven-fabric wireless smart speaker delivering rich bass, 360-degree room acoustics, built-in smart home hub controls, and ambient cyan LED status ring.",
    },

    # ---- Laptops & Tablets ----
    {
        "title": "ProBook 14 Space Grey Laptop",
        "slug": "folio-vegan-leather-laptop-sleeve",
        "price": 84999,
        "stock_quantity": 6,
        "categories": ["Electronics", "Workspaces"],
        "description": "14-inch space-grey aluminum pro laptop with crisp Liquid-class Retina display, 16GB unified memory, 512GB NVMe SSD, backlit keyboard, studio-quality mic array, and up to 17 hours battery life for software engineering and creative workflows.",
    },
    {
        "title": "ZenDuo Dual-Screen Creator Laptop",
        "slug": "keyforge-75-mechanical-keyboard",
        "price": 94999,
        "stock_quantity": 4,
        "categories": ["Electronics", "Workspaces"],
        "description": "High-performance creator laptop featuring dual high-resolution OLED displays for side-by-side timeline editing, code debugging, and multitasking. Dedicated graphics, Thunderbolt USB-C ports, and precision silent keyboard.",
    },
    {
        "title": "AirSlim 13 Carbon Ultrabook",
        "slug": "visionwide-27-2k-ips-monitor",
        "price": 72999,
        "stock_quantity": 8,
        "categories": ["Electronics", "Workspaces"],
        "description": "Featherlight 13-inch ultra-thin bezel laptop built for mobile professionals and developers. Vibrant matte anti-glare display, woven carbon palm rest, fast Wi-Fi 6E, and all-day 14-hour battery.",
    },
    {
        "title": "MateBook Air 14 Ultrabook",
        "slug": "apexlift-aluminum-laptop-stand",
        "price": 62999,
        "stock_quantity": 10,
        "categories": ["Electronics", "Workspaces"],
        "description": "Sleek CNC aluminum 14-inch productivity laptop with 3:2 tall reading display, ultra-slim bezels, silent dual-fan thermal cooling, USB-C fast charging, and comfortable travel keyboard.",
    },
    {
        "title": "SlateTab S8 Plus Stylus Tablet",
        "slug": "fluxdrive-1tb-nvme-ssd",
        "price": 38999,
        "stock_quantity": 11,
        "categories": ["Electronics", "Workspaces"],
        "description": "12.4-inch ultra-smooth 120Hz slate tablet bundled with precision magnetic stylus for note-taking, architectural sketching, PDF markup, and desktop split-screen productivity.",
    },
    {
        "title": "TabMini 8.3 Compact Tablet",
        "slug": "dockmate-8in1-usbc-hub",
        "price": 27999,
        "stock_quantity": 15,
        "categories": ["Electronics", "Workspaces"],
        "description": "Pocket-friendly 8.3-inch all-screen tablet ideal for reading technical books, travel entertainment, sketching on flights, and portable study workflows with USB-C fast charging.",
    },
    {
        "title": "AeroPad 10.5 Wi-Fi Tablet",
        "slug": "glidepro-vertical-ergonomic-mouse",
        "price": 19999,
        "stock_quantity": 18,
        "categories": ["Electronics", "Home & Living"],
        "description": "Crisp white 10.5-inch family and study tablet offering vivid display colors, dual stereo speakers, expandable storage, and 12-hour streaming battery life.",
    },

    # ---- Smartphones & Charging ----
    {
        "title": "NovaPhone 13 Pro 256GB",
        "slug": "snapframe-compact-mirrorless-camera",
        "price": 64999,
        "stock_quantity": 9,
        "categories": ["Electronics", "Photography"],
        "description": "Sierra-blue flagship smartphone with triple pro camera array, 3x optical telephoto, night-mode low-light photography, 4K HDR video, surgical-grade steel frame, and 120Hz OLED display.",
    },
    {
        "title": "Galaxy Edge OLED Smartphone",
        "slug": "thunderbolt-4k-webcam",
        "price": 34999,
        "stock_quantity": 12,
        "categories": ["Electronics"],
        "description": "Sleek prism-black Android smartphone featuring curved AMOLED edge display, triple ultra-wide camera system, ultrasonic fingerprint sensor, wireless power sharing, and IP68 water resistance.",
    },
    {
        "title": "VoltCore Fast USB-C Wall Charger",
        "slug": "voltcore-100w-gan-charger",
        "price": 1499,
        "stock_quantity": 40,
        "categories": ["Electronics", "Accessories"],
        "description": "Compact white fast wall charging adapter bundled with a durable braided USB-C cable. Safely powers smartphones, earbuds, tablets, and compact accessories with built-in surge protection.",
    },
    {
        "title": "MagCharge Magnetic Battery Pack",
        "slug": "magcharge-20000mah-power-bank",
        "price": 3699,
        "stock_quantity": 0,
        "categories": ["Electronics", "Accessories"],
        "description": "Snap-on matte white magnetic wireless portable battery pack for cable-free travel top-ups. Currently sold out — check Orbit MagPad Wireless Charger or VoltCore Fast USB-C Wall Charger as in-stock alternatives.",
    },
    {
        "title": "Orbit MagPad Wireless Charger",
        "slug": "orbit-magsafe-3in1-stand",
        "price": 2499,
        "stock_quantity": 26,
        "categories": ["Electronics", "Accessories", "Smart Home"],
        "description": "Minimalist low-profile white wireless charging pad with integrated braided power cable. Delivers fast Qi wireless charging for smartphones and wireless earbud cases on your desk or nightstand.",
    },

    # ---- Watches & Accessories ----
    {
        "title": "ChronoFit GPS Smartwatch S4",
        "slug": "chronofit-gps-smartwatch-s4",
        "price": 14999,
        "stock_quantity": 7,
        "categories": ["Fitness & Outdoors", "Electronics"],
        "description": "Brushed gold-bezel GPS smartwatch with vibrant AMOLED display, workout tracking, heart-rate & sleep stage monitoring, swim-ready water resistance, and crisp glanceable notification alerts.",
    },
    {
        "title": "SubZero Steel Diver Watch",
        "slug": "studiobeats-monitor-headphones",
        "price": 12499,
        "stock_quantity": 8,
        "categories": ["Accessories"],
        "description": "Classic brushed stainless steel automatic diver watch featuring matte black rotating bezel, luminous indices, sapphire-coated crystal, and 100m water resistance for everyday formal or weekend wear.",
    },
    {
        "title": "Heritage Moonphase Dress Watch",
        "slug": "clearcast-usbc-condenser-mic",
        "price": 8999,
        "stock_quantity": 10,
        "categories": ["Accessories"],
        "description": "Timeless white-dial dress wristwatch with gold-tone case, moonphase sub-dial, sculpted lugs, and stitched brown leather strap ideal for interviews, events, and minimalist wardrobes.",
    },
    {
        "title": "NomadPack Minimal White Backpack",
        "slug": "nomadpack-24l-tech-backpack",
        "price": 3999,
        "stock_quantity": 5,
        "categories": ["Accessories", "Fitness & Outdoors"],
        "description": "Structured minimalist off-white faux-leather everyday backpack with padded laptop compartment, front buckle flap pocket, water-resistant finish, and sleek gold hardware.",
    },
    {
        "title": "NoirCraft Structured Work Tote",
        "slug": "lenscraft-travel-cable-organizer",
        "price": 3499,
        "stock_quantity": 14,
        "categories": ["Accessories"],
        "description": "Refined matte-black structured handbag and work tote with dual carry handles, clean minimalist silhouette, zippered security compartment, and reinforced base feet for office and travel.",
    },
    {
        "title": "PolarEdge Classic Sunglasses",
        "slug": "halobar-led-monitor-light",
        "price": 1799,
        "stock_quantity": 28,
        "categories": ["Accessories", "Fitness & Outdoors"],
        "description": "Lightweight tortoise-black polarized UV400 sunglasses engineered to cut harsh road and water glare while maintaining true color clarity during drives, treks, and sunny commutes.",
    },

    # ---- Fitness & Outdoors ----
    {
        "title": "StridePro Retro Runner Sneakers",
        "slug": "stridepro-carbon-running-shoes",
        "price": 5499,
        "stock_quantity": 19,
        "categories": ["Fitness & Outdoors"],
        "description": "Cushioned retro-modern athletic trainer sneakers in cobalt blue, crisp white, and solar yellow with breathable suede-mesh upper and high-rebound foam midsole for walking and daily wear.",
    },
    {
        "title": "CourtHigh Crimson Basketball Shoes",
        "slug": "trailbeam-rechargeable-headlamp",
        "price": 7499,
        "stock_quantity": 13,
        "categories": ["Fitness & Outdoors"],
        "description": "Iconic high-top crimson, black, and white leather court sneakers featuring ankle collar support, responsive heel cushioning, and grippy concentric rubber outsole.",
    },
    {
        "title": "PeakPulse Compact Massage Gun",
        "slug": "peakpulse-massage-gun",
        "price": 4499,
        "stock_quantity": 14,
        "categories": ["Fitness & Outdoors", "Home & Living"],
        "description": "Whisper-quiet charcoal anodized handheld percussion massager delivering up to 3200 RPM deep-tissue recovery in a travel-friendly 480g body with USB-C fast charging.",
    },
    {
        "title": "ProStrike Match Football",
        "slug": "aligncore-6mm-tpe-yoga-mat",
        "price": 1299,
        "stock_quantity": 30,
        "categories": ["Fitness & Outdoors"],
        "description": "Classic 32-panel black-and-white stitched regulation size-5 match football with textured PU outer skin, reliable flight stability, and reinforced butyl bladder for grass or turf.",
    },

    # ---- Home & Living + Smart Home ----
    {
        "title": "AeroPure Compact HEPA Air Purifier",
        "slug": "aeropure-hepa-air-purifier",
        "price": 7999,
        "stock_quantity": 10,
        "categories": ["Home & Living", "Smart Home"],
        "description": "True H13 HEPA + activated carbon desktop and bedroom air purifier capturing 99.97% of PM2.5 dust, pollen, and smoke across rooms up to 280 sq ft. Ultra-quiet 22dB sleep mode.",
    },
    {
        "title": "ErgoFlex Sculpted Conference Chair",
        "slug": "ergoflex-pro-mesh-chair",
        "price": 14999,
        "stock_quantity": 4,
        "categories": ["Workspaces", "Home & Living"],
        "description": "Statement crimson-red sculpted swivel executive chair with supportive curved shell, polished chrome five-star caster base, and height-adjustable pneumatic lift for home offices and studios.",
    },
    {
        "title": "Lumos Warm Ambient Table Lamp",
        "slug": "lumos-smart-desk-lamp",
        "price": 3299,
        "stock_quantity": 16,
        "categories": ["Home & Living", "Smart Home"],
        "description": "Sculptural bedside and desk table lamp with warm pleated amber shade and classic botanical pedestal base casting cozy flicker-free illumination for reading and evening wind-down.",
    },
    {
        "title": "AuraTemp Matte Black Smart Mug",
        "slug": "auratemp-smart-thermostat-mug",
        "price": 1999,
        "stock_quantity": 22,
        "categories": ["Home & Living", "Smart Home"],
        "description": "Minimalist matte-black insulated aluminum mug with ergonomic handle keeping coffee or tea hot at your desk for hours without condensation rings.",
    },
    {
        "title": "BlendCore Pro Glass Blender",
        "slug": "brewcraft-thermal-french-press",
        "price": 3799,
        "stock_quantity": 12,
        "categories": ["Home & Living"],
        "description": "Powerful 800W stainless-steel base countertop blender with heavy-duty borosilicate glass pitcher, ice-crushing blades, and multi-speed dial for smoothies, protein shakes, and cold brews.",
    },
    {
        "title": "SteelStack 3-Tier Lunch Tiffin",
        "slug": "hydrosteel-950ml-insulated-flask",
        "price": 999,
        "stock_quantity": 36,
        "categories": ["Home & Living", "Accessories"],
        "description": "Durable 3-tier food-grade stainless steel stackable tiffin lunch box with side locking clamps and top carry handle for mess-free office meals, picnics, and travel. Qualifies for free express shipping.",
    },

    # ---- Photography & Creator Gear ----
    {
        "title": "HaloRing LED Studio Ring Light",
        "slug": "prismglow-wifi-light-strip",
        "price": 2499,
        "stock_quantity": 24,
        "categories": ["Photography", "Smart Home"],
        "description": "Adjustable tripod-mounted LED ring light with integrated phone clamp, warm/neutral/cool brightness modes, and even shadow-free illumination for video calls, reels, and creator shoots.",
    },
    {
        "title": "FlexGrip Compact Phone Tripod",
        "slug": "flexgrip-carbon-travel-tripod",
        "price": 1699,
        "stock_quantity": 25,
        "categories": ["Photography", "Accessories"],
        "description": "Sturdy matte-black portable mini tripod with universal spring phone mount, 360-degree tilt ball head, and non-slip rubberized feet for desk vlogging, Zoom calls, and travel timelapses.",
    },
    {
        "title": "CineLift Studio Tripod Pedestal",
        "slug": "echosense-smart-indoor-camera",
        "price": 9999,
        "stock_quantity": 6,
        "categories": ["Photography", "Accessories"],
        "description": "Heavy-duty aluminum broadcast studio camera tripod pedestal featuring twin-leg stability, smooth fluid pan-tilt head, quick-release plate, and precision locking collars for pro video rigs.",
    },

    # ---- Additional Tech & Mobile (6) ----
    {
        "title": "FlexBook Yoga 2-in-1 Convertible",
        "slug": "flexbook-yoga-2in1-laptop",
        "price": 76999,
        "stock_quantity": 7,
        "categories": ["Electronics", "Workspaces"],
        "description": "Ultra-slim 360-degree hinge convertible laptop with touchscreen IPS display, active stylus support, CNC aluminum watchband hinge, 16GB RAM, and 512GB NVMe SSD for presentations and creative travel work.",
    },
    {
        "title": "NovaPhone X OLED 128GB",
        "slug": "novaphone-x-oled",
        "price": 42999,
        "stock_quantity": 11,
        "categories": ["Electronics", "Photography"],
        "description": "Glossy obsidian stainless-steel smartphone featuring edge-to-edge Super Retina OLED display, dual optical-stabilized rear cameras, fast biometric unlock, and wireless charging support.",
    },
    {
        "title": "Galaxy Edge S8 Plus",
        "slug": "galaxy-edge-s8-plus",
        "price": 28999,
        "stock_quantity": 9,
        "categories": ["Electronics"],
        "description": "Midnight-black curved Infinity display smartphone offering vivid AMOLED contrast, water-resistant glass unibody, crisp low-light camera optics, and USB-C fast charging.",
    },
    {
        "title": "Zenith F19 Pro+ 5G",
        "slug": "zenith-f19-pro-plus-5g",
        "price": 24999,
        "stock_quantity": 16,
        "categories": ["Electronics", "Photography"],
        "description": "Slim space-silver 5G smartphone featuring quad portrait camera array, 50W flash charging, vibrant AMOLED display, and ultra-light everyday ergonomics.",
    },
    {
        "title": "MagShield Plum Magnetic Case",
        "slug": "magshield-plum-silicone-case",
        "price": 1299,
        "stock_quantity": 34,
        "categories": ["Accessories", "Electronics"],
        "description": "Soft-touch deep plum silicone protective case with built-in magnetic alignment ring for instant wireless charging attachment and plush microfiber interior lining.",
    },
    {
        "title": "ReachPro Telescopic Selfie Monopod",
        "slug": "reachpro-selfie-stick-monopod",
        "price": 1199,
        "stock_quantity": 29,
        "categories": ["Photography", "Accessories"],
        "description": "Compact extendable aluminum selfie stick monopod with universal angled phone clamp, ergonomic non-slip grip, and pocket-ready folded length for solo travel and group shots.",
    },

    # ---- Watches & Luxury Accessories (7) ----
    {
        "title": "MasterCraft Automatic Chronograph",
        "slug": "mastercraft-silver-chronograph",
        "price": 21999,
        "stock_quantity": 5,
        "categories": ["Accessories"],
        "description": "Precision stainless-steel automatic chronograph featuring deep black dial, multi-function stopwatch subdials, luminous hands, and brushed link bracelet suited for formal and business wear.",
    },
    {
        "title": "Obsidian Cellini Dress Watch",
        "slug": "obsidian-cellini-dress-watch",
        "price": 16499,
        "stock_quantity": 6,
        "categories": ["Accessories"],
        "description": "Refined rose-gold case dress timepiece paired with a matte black sunburst dial, minimalist date sub-ring, sapphire-coated crystal, and stitched black leather strap.",
    },
    {
        "title": "Aurum Fluted Steel Watch",
        "slug": "aurum-fluted-steel-watch",
        "price": 18999,
        "stock_quantity": 4,
        "categories": ["Accessories"],
        "description": "Two-tone brushed steel and gold fluted-bezel wristwatch showcasing a deep charcoal dial, magnified date window, and classic jubilee-style bracelet.",
    },
    {
        "title": "Ingenieur Brushed Steel Watch",
        "slug": "ingenieur-steel-automatic-watch",
        "price": 14499,
        "stock_quantity": 8,
        "categories": ["Accessories"],
        "description": "Minimalist integrated-bracelet stainless steel watch with matte slate dial, crisp baton markers, scratch-resistant crystal, and sleek low-profile case.",
    },
    {
        "title": "Aurelia Gold Classic Watch",
        "slug": "aurelia-gold-mesh-watch",
        "price": 9499,
        "stock_quantity": 12,
        "categories": ["Accessories"],
        "description": "Contemporary brushed-gold link wristwatch featuring a serene midnight-blue minimalist dial, slim bezel, and versatile styling for workdays or evening dinners.",
    },
    {
        "title": "Azure Structured Everyday Bag",
        "slug": "azure-structured-handbag",
        "price": 3899,
        "stock_quantity": 13,
        "categories": ["Accessories"],
        "description": "Deep cobalt-blue structured tote handbag crafted from supple pebbled faux leather with reinforced rolled top handles, zippered organizer compartment, and magnetic snap closure.",
    },
    {
        "title": "Saddle Leather Crossbody Bag",
        "slug": "saddle-leather-crossbody-bag",
        "price": 4599,
        "stock_quantity": 10,
        "categories": ["Accessories"],
        "description": "Warm cognac saddle-brown top-handle shoulder bag with soft pleated contour, brushed brass hardware, spacious interior pockets, and detachable crossbody strap.",
    },

    # ---- Eyewear & Footwear (4) ----
    {
        "title": "Aviator Classic UV Sunglasses",
        "slug": "aviator-classic-sun-glasses",
        "price": 1999,
        "stock_quantity": 26,
        "categories": ["Accessories", "Fitness & Outdoors"],
        "description": "Timeless thin-metal aviator sunglasses with gradient smoke UV400 lenses, adjustable silicone nose pads, and lightweight temple frames for bright city drives and holidays.",
    },
    {
        "title": "Emerald Rim Polarized Shades",
        "slug": "emerald-frame-shade-glasses",
        "price": 2199,
        "stock_quantity": 22,
        "categories": ["Accessories", "Fitness & Outdoors"],
        "description": "Matte black rounded browline frame paired with emerald-tinted polarized lenses that reduce water and asphalt glare while elevating everyday outdoor outfits.",
    },
    {
        "title": "Velocity Field Grip Cleats",
        "slug": "velocity-knit-cleat-shoes",
        "price": 6499,
        "stock_quantity": 11,
        "categories": ["Fitness & Outdoors"],
        "description": "High-traction white and forest-green athletic field cleats built with locked-in midfoot lacing, responsive cushioned midsole, and molded stud outsole for explosive acceleration.",
    },
    {
        "title": "CloudStride Off-White & Red Runners",
        "slug": "cloudstride-crimson-sneakers",
        "price": 5999,
        "stock_quantity": 15,
        "categories": ["Fitness & Outdoors"],
        "description": "Street-ready off-white leather athletic sneakers accented with bold crimson side chevron and cushioned rubber cup sole for effortless all-day walking comfort.",
    },

    # ---- Sports & Fitness Gear (5) ----
    {
        "title": "GrandSlam English Willow Cricket Bat",
        "slug": "grandslam-match-cricket-bat",
        "price": 6999,
        "stock_quantity": 9,
        "categories": ["Fitness & Outdoors"],
        "description": "Full-size Kashmir/English willow-grade match cricket bat with thick curved sweet spot, responsive cane handle, anti-slip rubber grip, and balanced pick-up for hard-ball club matches.",
    },
    {
        "title": "ProShield Steel-Grille Cricket Helmet",
        "slug": "proshield-cricket-helmet",
        "price": 2899,
        "stock_quantity": 14,
        "categories": ["Fitness & Outdoors"],
        "description": "High-impact sky-blue protective cricket helmet featuring powder-coated steel face grille, shock-absorbing inner foam liner, ventilation channels, and adjustable chin strap.",
    },
    {
        "title": "AceForce Graphite Tennis Racket",
        "slug": "aceforce-carbon-tennis-racket",
        "price": 4299,
        "stock_quantity": 12,
        "categories": ["Fitness & Outdoors"],
        "description": "Lightweight crimson graphite composite tennis racket engineered for crisp spin control, forgiving sweet spot, pre-strung tension frame, and cushioned overgrip handle.",
    },
    {
        "title": "HoopPro Grip Match Basketball",
        "slug": "hooppro-court-basketball",
        "price": 1499,
        "stock_quantity": 28,
        "categories": ["Fitness & Outdoors"],
        "description": "Official size-7 deep-channel pebbled composite basketball offering reliable grip and consistent bounce across indoor wooden courts and outdoor asphalt playgrounds.",
    },
    {
        "title": "AeroSpike Soft-Touch Volleyball",
        "slug": "aerospike-match-volleyball",
        "price": 1199,
        "stock_quantity": 25,
        "categories": ["Fitness & Outdoors"],
        "description": "Official stitched soft-touch indoor/beach volleyball in white, slate-blue, and charcoal panels designed for sting-free passing, accurate setting, and lasting air retention.",
    },

    # ---- Home, Furniture & Kitchen (5) ----
    {
        "title": "Nordic Ceramic Planter Pot",
        "slug": "nordic-ceramic-planter-pot",
        "price": 1299,
        "stock_quantity": 27,
        "categories": ["Home & Living"],
        "description": "Matte charcoal minimalist ceramic desk and shelf planter pot ideal for lush indoor foliage, succulents, or pothos—adds calm greenery to home offices and living rooms.",
    },
    {
        "title": "CherryWood Bedside Nightstand",
        "slug": "cherrywood-bedside-nightstand",
        "price": 8499,
        "stock_quantity": 5,
        "categories": ["Home & Living", "Workspaces"],
        "description": "Curved solid African-cherry finish bedside nightstand with single brass-knob drawer and spacious open lower shelf for books, chargers, and table lamps.",
    },
    {
        "title": "PowerWhip Stainless Hand Blender",
        "slug": "powerwhip-immersion-hand-blender",
        "price": 2299,
        "stock_quantity": 20,
        "categories": ["Kitchen", "Home & Living"],
        "description": "Compact crimson-and-steel 400W immersion hand blender with splash-guard blade shaft ideal for quick soups, cold coffee foam, protein shakes, and purees.",
    },
    {
        "title": "CounterPro Digital Microwave Oven",
        "slug": "counterpro-compact-microwave",
        "price": 7499,
        "stock_quantity": 8,
        "categories": ["Kitchen", "Home & Living"],
        "description": "Minimalist crisp-white 20L countertop microwave oven with intuitive rotary controls, auto-defrost presets, even turntable heating, and easy-clean enamel cavity.",
    },
    {
        "title": "HeatWave Ceramic Induction Stove",
        "slug": "heatwave-induction-electric-stove",
        "price": 3999,
        "stock_quantity": 14,
        "categories": ["Kitchen", "Home & Living"],
        "description": "Sleek tempered black-glass slim induction cooktop with rapid heating efficiency, precision touch temperature sliders, auto pan detection, and cool-to-touch borders.",
    },

    # ---- Fragrances (3) ----
    {
        "title": "Noir Velvet Eau de Parfum 100ml",
        "slug": "noir-velvet-eau-de-parfum",
        "price": 6999,
        "stock_quantity": 12,
        "categories": ["Fragrances", "Accessories"],
        "description": "Deep evening amber-floral eau de parfum presented in a faceted obsidian glass flacon—notes of bergamot, jasmine, warm patchouli, and vanilla lasting 8+ hours.",
    },
    {
        "title": "Citrus Mist Unisex Eau de Toilette",
        "slug": "citrus-mist-unisex-edt",
        "price": 3299,
        "stock_quantity": 23,
        "categories": ["Fragrances", "Accessories"],
        "description": "Fresh everyday frosted-glass unisex citrus eau de toilette blending crisp green tea, mandarin zest, cardamom, and clean white musk for office and warm-weather wear.",
    },
    {
        "title": "Flora Bloom Eau de Parfum 50ml",
        "slug": "flora-bloom-eau-de-parfum",
        "price": 5499,
        "stock_quantity": 15,
        "categories": ["Fragrances", "Accessories"],
        "description": "Signature blush-lacquered floral eau de parfum featuring natural tuberose, jasmine bud, and soft Rangoon creeper petals crafted for refined daytime elegance.",
    },
]


async def seed_database() -> None:
    async with async_session() as session:
        cat_map: dict[str, Category] = {}
        existing_cats = (await session.execute(select(Category))).scalars().all()
        for c in existing_cats:
            cat_map[c.name] = c
        for name in CATEGORIES:
            if name not in cat_map:
                cat = Category(name=name)
                session.add(cat)
                await session.flush()
                cat_map[name] = cat
        await session.commit()

        prod_map: dict[str, Product] = {}
        existing_prods = (
            await session.execute(select(Product).options(selectinload(Product.categories)))
        ).scalars().all()
        for ep in existing_prods:
            prod_map[ep.slug] = ep

        added = 0
        updated = 0
        for pdata in PRODUCTS:
            image_rel = f"/products/{pdata['slug']}.webp"
            desired_cats = [cat_map[cname] for cname in pdata["categories"]]
            if pdata["slug"] in prod_map:
                existing = prod_map[pdata["slug"]]
                changed = False
                for field in ("title", "description", "stock_quantity"):
                    if getattr(existing, field) != pdata[field]:
                        setattr(existing, field, pdata[field])
                        changed = True
                if float(existing.price) != float(pdata["price"]):
                    existing.price = float(pdata["price"])
                    changed = True
                if existing.image_url != image_rel:
                    existing.image_url = image_rel
                    changed = True
                if {c.name for c in existing.categories} != set(pdata["categories"]):
                    existing.categories = desired_cats
                    changed = True
                if changed:
                    updated += 1
                continue

            prod = Product(
                title=pdata["title"],
                slug=pdata["slug"],
                price=float(pdata["price"]),
                stock_quantity=pdata["stock_quantity"],
                description=pdata["description"],
                image_url=image_rel,
                categories=desired_cats,
            )
            session.add(prod)
            await session.flush()
            prod_map[pdata["slug"]] = prod
            added += 1
        await session.commit()
        print(f"Catalog synced: {len(PRODUCTS)} total ({added} added, {updated} updated).")

        async def ensure_user(email: str, password: str, is_admin: bool) -> User:
            u = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if u:
                return u
            u = User(
                email=email,
                hashed_password=hash_password(password),
                is_active=True,
                is_admin=is_admin,
                is_verified=True,
            )
            session.add(u)
            await session.commit()
            await session.refresh(u)
            return u

        await ensure_user("admin@nexcart.ai", "Admin@12345", is_admin=True)
        demo_user = await ensure_user("demo@nexcart.ai", "Demo@12345", is_admin=False)

        addr = (
            await session.execute(
                select(ShippingAddress).where(ShippingAddress.user_id == demo_user.id)
            )
        ).scalars().first()
        if not addr:
            addr = ShippingAddress(
                user_id=demo_user.id,
                name="Karthik Demo",
                address_line1="42 Indiranagar 100 Feet Road",
                address_line2="Near Metro Station, HAL 2nd Stage",
                city="Bengaluru",
                state="Karnataka",
                pin_code="560038",
                country="India",
            )
            session.add(addr)
            await session.commit()
            await session.refresh(addr)

        existing_orders = (
            await session.execute(select(Order).where(Order.user_id == demo_user.id))
        ).scalars().all()
        if not existing_orders:
            p1 = prod_map["keyforge-75-mechanical-keyboard"]
            p2 = prod_map["velvetstitch-xl-desk-mat"]
            p3 = prod_map["aether-quietpro-anc-headphones"]

            o1 = Order(
                user_id=demo_user.id,
                total_price=float(p1.price + p2.price),
                status=OrderStatusEnum.confirmed,
                shipping_address_id=addr.id,
                created_at=datetime.now(timezone.utc) - timedelta(days=9),
            )
            session.add(o1)
            await session.flush()
            session.add(OrderItem(order_id=o1.id, product_id=p1.id, quantity=1, price=p1.price))
            session.add(OrderItem(order_id=o1.id, product_id=p2.id, quantity=1, price=p2.price))
            session.add(ShippingStatus(order_id=o1.id, status=ShippingStatusEnum.delivered))
            session.add(
                Payment(
                    order_id=o1.id,
                    user_id=demo_user.id,
                    amount=int(p1.price + p2.price),
                    status=PaymentStatusEnum.success,
                    payment_gateway=PaymentGatewayEnum.mock,
                    is_paid=True,
                    pg_order_id="mock_ord_1001",
                    pg_payment_id="mock_pay_1001",
                    pg_signature="sig_verified_demo_1",
                )
            )

            o2 = Order(
                user_id=demo_user.id,
                total_price=float(p3.price),
                status=OrderStatusEnum.confirmed,
                shipping_address_id=addr.id,
                created_at=datetime.now(timezone.utc) - timedelta(hours=6),
            )
            session.add(o2)
            await session.flush()
            session.add(OrderItem(order_id=o2.id, product_id=p3.id, quantity=1, price=p3.price))
            session.add(ShippingStatus(order_id=o2.id, status=ShippingStatusEnum.pending))
            session.add(
                Payment(
                    order_id=o2.id,
                    user_id=demo_user.id,
                    amount=int(p3.price),
                    status=PaymentStatusEnum.success,
                    payment_gateway=PaymentGatewayEnum.mock,
                    is_paid=True,
                    pg_order_id="mock_ord_1002",
                    pg_payment_id="mock_pay_1002",
                    pg_signature="sig_verified_demo_2",
                )
            )
            await session.commit()

        print("Incrementally re-indexing catalog into Neon...")
        stats = await reindex_all(session, force=False)
        print("Index stats:", stats)


if __name__ == "__main__":
    asyncio.run(seed_database())
