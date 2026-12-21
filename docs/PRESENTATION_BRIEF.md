# APWRS / ABCDry — Presentation Brief

> **How to use this file:** paste it whole into your AI presentation tool and ask it to
> "build a 15–20 slide professional presentation from this brief, following the design
> guidelines at the end." The content is written in plain language for a mixed
> audience: farmers, directors, scientists and partners.

---

## 1. Project identity

- **Name:** APWRS (Agricultural Production & Water Resource System), also called **ABCDry**
  (Agricultural Basin Climate, Drought risk and Yield platform)
- **Tagline (suggested):** *"See drought coming. Water smarter. Protect every harvest."*
- **Where:** Tunisia. The pilot is the **Ichkeul basin** (Bizerte). The platform also covers
  Medjerda, Siliana, Kairouan, Cap Bon, Zaghouan, Jendouba and Béja.
- **What it is:** a website and a phone app that warn farmers and decision makers about
  drought before it hits, and tell each farm when to irrigate and how much water to use.
- **Languages:** Arabic, French and English, in both the website and the app.

---

## 2. Questions and answers

### Part A: The problem

**Q: Why does this project exist?**
A: Tunisia is getting drier and hotter. Over the last 40 years, rainfall in the Ichkeul basin
has fallen by about 6 mm every ten years. Over the same period, the water that heat and sun
pull out of the soil has risen by about 19 mm every ten years. The summer of 2026 had the worst
water balance since 1981. Farmers lose crops, and water managers have to make hard choices
with very little warning.

**Q: What is missing today?**
A: Information exists (satellites, weather stations, soil probes), but it is scattered,
technical and in formats farmers cannot use. Decisions about sowing, irrigation and water
allocation are often made too late.

**Q: Who suffers most?**
A: Small and medium farmers growing wheat, barley, olives, citrus and vegetables, especially
rainfed farms that have no buffer when rain fails.

### Part B: The solution

**Q: What does the platform do, in one sentence?**
A: It gathers satellite, weather and soil data every day, turns them into a simple drought
risk score and forecast, and gives each farmer a clear daily action, in their own language.

**Q: What does a farmer see?**
A: On the phone app, the farmer draws the border of their field once. Then every day they get:
- **Today:** a short list of tasks, each with "what, why and how".
- **Water:** when to irrigate, how much, how much water is left in the soil, and what
  skipping a watering would cost.
- **Crop:** the growth stage of the crop, plus fertiliser and protection reminders.
- **Weather:** a 16-day forecast for that field, with alerts for heat, frost or heavy rain.
- **Assistant:** a chat helper that answers questions by text or voice in Arabic, French or
  English.

**Q: What does a director or water manager see?**
A: On the website:
- a **basin map** where each area is coloured from green (normal) to red (extreme drought);
- a **drought risk score from 0 to 100** for each region, for today, 7 days ahead and 30 days ahead;
- a **drought forecast map** of the Ichkeul basin, cut into 29 zones, showing the chance of
  drought for each zone up to several months ahead;
- **30 years of climate history** for comparison with today;
- a **planting calendar** for 9 key crops;
- **downloadable reports** (PDF, Excel, CSV) for meetings and planning.

**Q: How should the risk score be read?**
| Score | Level | What it means |
|---|---|---|
| 0–25 | 🟢 Normal | Enough water. Keep the usual schedule. |
| 26–50 | 🟡 Moderate | The soil is starting to dry. Watch it closely. |
| 51–75 | 🟠 Severe | Real water stress. Protect sensitive crops and save water. |
| 76–100 | 🔴 Extreme | Drought emergency. Ration water strictly. |

### Part C: How it works (for scientists, kept simple)

**Q: Where does the data come from?**
A:
- **Satellites:** plant health (NDVI), surface water (NDWI) and land temperature, from
  Sentinel and Google Earth Engine.
- **Rainfall records:** CHIRPS, daily since 1981.
- **Climate reanalysis:** ERA5-Land, for temperature, wind, sun and soil moisture.
- **Ground stations:** two weather stations in Ichkeul, updated daily.
- **Soil probes:** SmartFarm sensors that measure soil moisture at several depths.
- **Soil maps:** SoilGrids, for soil type and how much water the soil can hold.
- **Backup weather sources:** used automatically if the main weather service is down.

**Q: How is drought measured?**
A: The platform uses the **SPEI**, an international drought index. It compares rain with the
water that heat and sun pull out of the soil (FAO-56 Penman-Monteith), relative to what is
normal for that month since 1981. Different time windows answer different questions:
- **3 months:** sowing and early crop growth
- **6 months:** yield and soil water reserves
- **12 months:** dams, groundwater and Lake Ichkeul
- **24 months:** long, multi-year drought

**Q: How does the forecast work?**
A: The platform replays the weather of every past year, starting from today's conditions, to
build a range of possible futures (a "scenario ensemble"). The middle of that range is the
forecast. The share of futures that end in drought is the **probability of drought**.
A simple statistical model runs beside it to explain *what is driving* the risk: rain,
heat or soil.

**Q: Can we trust it?**
A: Every forecast is tested against more than 40 years of real history, and a forecast is
**shown only if it passes a quality bar**. If it cannot do better than guessing, it is not
published. Some results:
- **1 month ahead (6-month drought):** detection quality (AUC) 0.94, with 72% of droughts caught
- **1 month ahead (12-month drought):** AUC 0.98, with 86% of droughts caught and only 8% false alarms
- **Long-term drought (12-month index):** usable up to **9 months ahead**
- The website shows a live **reliability scoreboard**, so anyone can check the accuracy.

**Q: Is the science open and documented?**
A: Yes. Every formula is explained on a "Calculations" page and in a formula reference
document. The methods follow published standards (WMO 1981–2010 reference period, FAO-56,
McKee drought classes, Vicente-Serrano SPEI).

### Part D: Impact and value

**Q: What changes for a farmer?**
A: Less wasted water, fewer lost crops, better timing for sowing and irrigation, and advice
in their own language on the phone they already have.

**Q: What changes for directors and policymakers?**
A: Months of warning instead of days. A shared, objective map to plan water allocation,
target support to the most exposed zones, and back decisions with evidence.

**Q: What changes for scientists?**
A: A clean, verified daily dataset for the basin, open methods, and a test bed for new
forecasting models.

**Q: What makes this project different?**
A:
1. It joins **science and the field**: the same data feeds a research-grade forecast and a
   simple daily task for a farmer.
2. It is **honest about accuracy**: forecasts that fail the test are hidden.
3. It is **local**: built for Tunisian crops, soils and languages.
4. It is **practical**: it works on a phone and switches to backup data sources when one fails.

### Part E: Status and next steps

**Q: Where is the project today?**
A: The website is live. The phone app (Android) has farmer sign-up, field mapping and daily
advice. The Ichkeul drought forecast map with drought scenarios is being finalised.

**Q: What comes next?**
A: (Adapt to your plans.)
- Pilot with farmer groups in Ichkeul, then extend to the other basins
- More soil probes and ground stations
- SMS or voice alerts for farmers without smartphones
- Partnerships with ministries, water agencies and research institutes

**Q: How can partners help?**
A: Through data sharing, field pilots, funding for sensors, and help reaching farmers.

---

## 3. Suggested slide outline

1. Title: APWRS / ABCDry (logo, tagline)
2. The problem: a drier Tunisia (rain down, evaporation up, summer 2026)
3. Who is affected
4. Our solution in one sentence
5. How it works: data in → risk and forecast → daily action (simple flow diagram)
6. The farmer app: Today / Water / Crop / Weather / Assistant (phone mock-ups)
7. The decision maker dashboard: basin map and risk score
8. The drought forecast map: 29 zones, months ahead
9. Reading the risk score (green → red table)
10. Data sources (icons: satellite, station, soil probe)
11. Trust: tested on 40+ years of history (accuracy chart)
12. Impact for farmers / directors / scientists (3 columns)
13. What makes us different
14. Status today
15. Roadmap
16. Partners and call to action
17. Thank you / contact

---

## 4. Colors and template

### Brand colors (taken from the website and app)

| Role | Color | Hex | Use |
|---|---|---|---|
| **Primary: deep forest green** | ■ | `#012D1D` | Title slides, headers, main buttons |
| **Primary container: forest green** | ■ | `#1B4332` | Section backgrounds, cards |
| **Leaf green** | ■ | `#2D6A4F` | Accents, icons, highlights |
| **Mint** | ■ | `#D8F3E3` | Light backgrounds, callout boxes |
| **Secondary: teal / water blue** | ■ | `#00677D` | Water topics, links, second accent |
| **Light aqua** | ■ | `#69D4F4` | Highlights on dark green |
| **Water blue** | ■ | `#2563EB` | Irrigation and water charts |
| **Background** | ■ | `#F9F9FF` | Slide background (off-white) |
| **Soft surface** | ■ | `#F0F3FF` | Panels and boxes |
| **Text** | ■ | `#151C27` | Body text |
| **Muted text** | ■ | `#414844` | Captions and notes |
| **Outline / grey** | ■ | `#C1C8C2` | Lines and dividers |

**Status colors (risk levels):**
| Meaning | Hex |
|---|---|
| Good / normal | `#15803D` (background `#DCFCE7`) |
| Warning / moderate | `#9A5B00` (background `#FFF4D6`) |
| Danger / extreme | `#B3261E` (background `#FFE4E1`) |

**Drought map scale (dry → wet):** `#7F2704` → `#D94801` → `#FD8D3C` → `#FDD0A2` →
`#F2F2F2` (normal) → `#9ECAE1` → `#4292C6` → `#08519C`

### Fonts
- **Headings:** *Hanken Grotesk* (bold, 700–800)
- **Body text:** *Inter*
- **Numbers and labels:** *JetBrains Mono*
- **Icons:** Google *Material Symbols (Outlined)*

### Template guidelines
- **Style:** clean, modern and calm, "science meets the field". Lots of white space and
  rounded cards (about 12 px corners) with soft shadows.
- **Title and section slides:** full deep forest green background (`#012D1D`), white heading,
  light aqua (`#69D4F4`) accent line, logo in a corner.
- **Content slides:** off-white background (`#F9F9FF`), green headings, a thin teal or
  leaf-green accent bar on the left or top.
- **Cards:** mint (`#D8F3E3`) or soft surface (`#F0F3FF`) boxes, each with one icon and one
  short message.
- **Charts:** green for good, teal and blue for water, orange to dark red for drought. Never
  use red for anything other than risk.
- **Imagery:** Tunisian fields (wheat, olive groves), Lake Ichkeul, satellite views, farmers
  using phones. Avoid generic stock photos.
- **Logo:** `static/dashboard/img/apwrs-logo.png`. Use it on the title, section and closing
  slides.
- **Tone:** short sentences, one idea per slide, large numbers for key facts
  (for example "86% of droughts caught 1 month ahead").
- **Languages:** keep it ready for French and Arabic versions (Arabic slides must be
  right-to-left).
