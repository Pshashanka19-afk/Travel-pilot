# TravelPilot — Personal AI Tourist Guide & MCP Server

TravelPilot is an interactive, authenticated **AI Tourist Guide** web application and **Model Context Protocol (MCP) Server** powered by **FastAPI**, **MongoDB    Atlas**, **Three.js**, and live zero-key open travel APIs (**OpenStreetMap**, **Wikipedia**, **Open-Meteo**, and **Open ER-API / Frankfurter** live FX).

---

## Key Features

- **Authentication First**: Sign In / Create Account backed by salted `scrypt` password hashing and MongoDB Atlas session tokens.
- **2-Step Conversational Trip Planner**:
  1. **"Plan your trip to `_____`"** — supports both short place names and long 4,000-character trip descriptions, with **live place disambiguation autocomplete** (e.g., picking *Nandi Hills, Karnataka, India* vs *Nandi Hills, Kenya*, or *Mysuru, India*).
  2. **Travel Dates & Multi-Currency Budget** — supports **12 live currencies** (`USD`, `INR`, `EUR`, `GBP`, `JPY`, `AED`, `AUD`, `CAD`, `SGD`, `THB`, `CHF`, `KRW`) with real-time exchange rate conversion.
- **Expressive AI Tourist Guide**:
  - Greets users warmly with **regional greetings & local slang** (e.g., *Vanakkam* for Chennai, *Kya bhidu* for Mumbai, *Namaskara macha* for Bengaluru, *Bonjour* for Paris, *Konnichiwa* for Tokyo), name compliments, and internal name-based persona tone.
  - Builds a day-by-day tourist guide with morning/afternoon/evening stops, stays within budget, Google Maps & Wikipedia links, and a conversational **AI Guide Chat** (up to 8,000 characters) that can customize and re-save your itinerary.
- **Precise Live Weather**: Current conditions (`temp`, `feels like`, `humidity`, `wind`) plus daily forecast (`min/max`, `rain %`, `UV index`, `sunrise/sunset`) via Open-Meteo.
- **13 MCP Tools**: Full MCP Server (`main.py`) for AI clients and MCP Inspector.

---

## Step-by-Step Guide to Clone & Run

### Prerequisites

- **Python 3.11+** installed (`python --version`)
- **Git** installed (`git --version`)
- A free **MongoDB Atlas** cluster (or local MongoDB instance)

---

### Step 1: Clone the Repository

```bash
git clone https://github.com/shashanka-17/Travel-pilot.git
cd Travel-pilot
```

---

### Step 2: Create a Virtual Environment & Install Dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

### Step 3: Set Up MongoDB Atlas & Environment Variables

1. Log in to [MongoDB Atlas](https://cloud.mongodb.com/).
2. Create or select your cluster → click **Connect** → **Drivers** → **Python**.
3. Create a database user with read/write permissions for the `travelpilot` database.
4. Under **Network Access**, add your current IP address (or `0.0.0.0/0` for development).
5. Copy `.env.example` to `.env`:

   **Windows (PowerShell):**
   ```powershell
   Copy-Item .env.example .env
   ```

   **macOS / Linux:**
   ```bash
   cp .env.example .env
   ```

6. Open `.env` and replace `<username>`, `<password>`, and `<cluster-url>` in `MONGODB_URI`:

   ```env
   MONGODB_URI=mongodb+srv://<username>:<password>@<cluster-url>/?retryWrites=true&w=majority
   MONGODB_DATABASE=travelpilot

   # Optional keys (OpenStreetMap, Wikipedia, Open-Meteo, and live FX work with zero API keys!)
   GOOGLE_PLACES_API_KEY=
   AMADEUS_CLIENT_ID=
   AMADEUS_CLIENT_SECRET=
   AMADEUS_BASE_URL=https://test.api.amadeus.com
   ```

> **Security Note**: `.env` is excluded by `.gitignore`. Never commit real credentials to Git.

---

### Step 4: Run the Website & FastAPI Backend

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\python.exe run_api.py
```

**macOS / Linux:**
```bash
.venv/bin/python run_api.py
```

Then open your browser to:
- **TravelPilot Website UI:** `http://127.0.0.1:8000`
- **Interactive Swagger API Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/health`

*(To run on a different port, set `API_PORT=8001` before running `run_api.py`.)*

---

### Step 5: Run Automated Tests (No Live DB or Network Needed)

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

### Step 6 (Optional): Run as an MCP Server

To start the MCP server over `stdio`:
```powershell
.\.venv\Scripts\python.exe main.py
```

To inspect MCP tools in a browser using MCP Inspector:
```powershell
npx.cmd --yes @modelcontextprotocol/inspector ".\.venv\Scripts\python.exe" main.py
```

---

## MongoDB Collections (Auto-Initialized)

On startup, TravelPilot creates and indexes these collections in `travelpilot`:
`users`, `sessions`, `user_preferences`, `hotel_searches`, `place_searches`, `trips`, `itineraries`, and `bookings`.
