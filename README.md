# StockPulse — Sales & Inventory Planner

A bilingual (**English / සිංහල**) inventory planning and sales forecasting web app built for small retail shops. Upload a raw CSV or Excel sales file to clean messy records, forecast 30-to-90 day demand, calculate urgent reorder quantities, and estimate restock budgets in LKR.

**Live Demo:** https://smart-stock-assistant-smart-stock-assistant-lk.streamlit.app/
*(Don't have a sales file handy? Open **Upload & Settings** inside the app and toggle on **Use sample shop dataset**.)*

---

## Key Features

- **Automatic Data Cleaning & Audit:** Removes duplicate bill rows, nets out customer returns, adjusts zero-sale stockout days, and merges inconsistent product naming before forecasting.
- **Auto Column Mapping:** Automatically detects Date, Product, Quantity, Current Stock, Unit Price, Supplier, and Shelf Life columns from header names and actual data values, with manual override options.
- **Practical Reorder Calculations:** Supports configurable safety stock %, supplier lead time, pack/case size rounding, wholesale profit margin conversion, and **perishable item caps** so short shelf-life items (bread, milk, yoghurt, eggs) are not over-ordered on a 30-day forecast.
- **Interactive Workbench & What-If Simulator:** Inspect individual product demand curves, simulate demand changes (±%), filter by supplier, export purchase orders, and copy ready-to-send WhatsApp PO messages.
- **Bilingual UI & Resilient AI Assistant:** One-click English / Sinhala interface switch. The assistant answers inventory and budget questions in English, Sinhala, or Singlish using a 3-tier fallback chain (**Gemini API → Groq API → local Python engine**) to handle free-tier API rate limits gracefully.

---

## Tech Stack

- **App & Visualization:** Python, Streamlit, Plotly
- **Data Processing & Forecasting:** Pandas
- **AI Assistant:** Google Gemini API, Groq API (`llama-3.3-70b-versatile`) with local fallback

---

## Project Structure

```text
smart-stock-assistant/
├── app.py                  # Main Streamlit UI, validation, and workflow
├── data/
│   └── lanka_shop_messy_sales.xlsx
├── src/
│   ├── cleaner.py          # Data loading, cleaning, and audit summary
│   ├── forecaster.py       # Time-series demand forecasting & WAPE evaluation
│   ├── recommender.py      # Reorder math, perishable caps, and cost estimates
│   ├── charts.py           # Plotly forecast, stock vs. demand, and budget charts
│   ├── assistant.py        # Bilingual AI assistant with 3-tier API fallback
│   ├── exporters.py        # Blank Excel template, PO exports, and WhatsApp PO formatter
│   └── ui_config.py        # Bilingual text dictionary and custom dark-theme styling
├── requirements.txt
└── packages.txt
```

---

## Run Locally

1. **Clone the repository**
   ```bash
   git clone [https://github.com/kethakachalakshana/smart-stock-assistant.git](https://github.com/kethakachalakshana/smart-stock-assistant.git)
   cd smart-stock-assistant
   ```

2. **Create a virtual environment and install dependencies**
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

3. **Add API keys (optional for AI Assistant)**
   Create `.streamlit/secrets.toml`:
   ```toml
   GEMINI_API_KEY = "your_gemini_api_key"
   GROQ_API_KEY = "your_groq_api_key"
   ```
   *(If no API keys are provided, the assistant automatically uses the local Python fallback engine.)*

4. **Launch the app**
   ```bash
   streamlit run app.py
   ```