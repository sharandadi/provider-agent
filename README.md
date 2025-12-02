# 🏥 Provider Data Validation Agent

An AI-powered application designed to automate the validation of healthcare provider data. It orchestrates multiple specialized agents (NPI Registry, Google Maps, Web Search, OCR) using **Microsoft AutoGen** and **Google Gemini** to verify provider details with high accuracy.

## 🌟 Features

-   **Multi-Agent Orchestration**: Uses AutoGen to coordinate specialized agents for complex verification tasks.
-   **Hybrid Validation Logic**:
    -   **Fast Path**: Code-based checks for NPI status, address verification, and name matching (handles ~95% of cases).
    -   **LLM Path**: AutoGen supervisor (Gemini 2.5 Flash) resolves ambiguities and synthesizes final verdicts for complex cases.
-   **NPI Registry Integration**: Real-time lookup against the CMS NPPES API.
-   **Address Verification**: Google Maps validation for rooftop accuracy.
-   **Web Intelligence**: AI-driven web search to verify contact details and practice existence.
-   **OCR Capabilities**: Extracts and structures data from scanned credential PDFs.
-   **Streamlit UI**: User-friendly interface for uploading CSVs/PDFs and viewing validation results.

## 🛠️ Tech Stack

-   **LLM**: Google Gemini (via `gemini-2.5-flash`)
-   **Orchestration**: Microsoft AutoGen
-   **Frontend**: Streamlit
-   **Data Processing**: Pandas, Pydantic
-   **Tools**: DuckDuckGo Search, TheFuzz, PyTesseract (optional)

## 🚀 Setup

### Prerequisites

-   Python 3.10+
-   A Google Gemini API Key (Get it [here](https://aistudio.google.com/app/apikey))

### Installation

1.  **Clone the repository:**
    ```bash
    git clone <your-repo-url>
    cd provider-agent
    ```

2.  **Create a virtual environment:**
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    ```

3.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Configure Environment:**
    Create a `.env` file in the root directory:
    ```bash
    touch .env
    ```
    Add your API keys:
    ```env
    GEMINI_API_KEY=your_gemini_api_key_here
    # OPENAI_API_KEY=... (Optional fallback)
    ```

## 🏃 Usage

1.  **Start the application:**
    ```bash
    streamlit run app.py
    ```

2.  **Upload Data:**
    -   Upload a CSV file containing provider details (see `data/provider.csv` for the template).
    -   (Optional) Upload a PDF of a medical license or credential.

3.  **Run Validation:**
    -   Select a Provider ID from the sidebar.
    -   Click **"🚀 Run Validation Supervisor"**.

4.  **View Results:**
    -   The app will display a final status (VERIFIED, NEEDS_REVIEW, etc.).
    -   If "NEEDS_REVIEW", the LLM reasoning and chat history will be shown.

## 📂 Project Structure

```
provider-agent/
├── app.py                      # Main Streamlit application
├── src/
│   ├── core/
│   │   └── autogen_supervisor.py # Main orchestration logic (AutoGen)
│   ├── agents/
│   │   ├── npi_agent.py        # NPI Registry lookup
│   │   ├── maps_agent.py       # Google Maps validation
│   │   ├── web_agent.py        # Web search & verification
│   │   └── ocr_agent.py        # PDF text extraction
│   └── models.py               # Pydantic data models
├── data/                       # Sample data and temp uploads
├── requirements.txt            # Python dependencies
└── .env                        # Environment variables (ignored by git)
```

## 🛡️ License

[MIT](LICENSE)
