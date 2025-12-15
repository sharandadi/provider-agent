
CUSTOM_CSS = """
<style>
    /* Google Fonts Import */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    /* 
       --- THEME VARIABLES ---
    */
    :root {
        --primary-color: #0f172a;       /* Deep Navy */
        --text-color-force: #334155;    /* Dark Slate (Forced) */
        --bg-color-force: #f8fafc;      /* Light Slate (Forced) */
        --card-bg: #ffffff;
        --border-color: #e2e8f0;
    }

    /* 
       1. FORCE LIGHT BACKGROUND & DARK TEXT 
       Targeting Streamlit's Top-Level Containers to override Dark Mode defaults
    */
    [data-testid="stAppViewContainer"] {
        background-color: var(--bg-color-force) !important;
        color: var(--text-color-force) !important;
    }
    [data-testid="stHeader"] {
        background-color: var(--bg-color-force) !important; 
        color: var(--text-color-force) !important;
    }
    [data-testid="stSidebar"] {
        background-color: #ffffff !important;
        border-right: 1px solid var(--border-color);
        color: var(--text-color-force) !important;
    }
    
    /* 
       2. FORCE TEXT VISIBILITY (The "Mixing" Fix)
       Explicitly color text elements to ensure they aren't White/Light Gray 
    */
    h1, h2, h3, h4, h5, h6, p, li, label, .stMarkdown, .stText {
        color: var(--text-color-force) !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
    }
    
    /* Exceptions for Badges/Buttons where we want custom colors */
    button {
         color: uninherit; /* Let buttons handle themselves */
    }

    /* 
       3. COMPONENT STYLING 
    */
    
    /* Cards */
    .stat-card {
        background-color: var(--card-bg);
        border: 1px solid var(--border-color);
        border-radius: 12px;
        padding: 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }

    /* Metric Override */
    [data-testid="stMetric"] {
        background-color: white !important; /* Force white card */
        padding: 15px;
        border-radius: 10px;
        border: 1px solid var(--border-color);
        box-shadow: 0 1px 2px rgba(0,0,0,0.05);
    }
    [data-testid="stMetricLabel"] {
        color: #64748b !important; /* Muted slate */
    }
    [data-testid="stMetricValue"] {
        color: #0f172a !important; /* Dark Navy */
    }
    
    /* Inputs */
    input, select, textarea {
        color: #334155 !important;
        background-color: #ffffff !important;
        border: 1px solid #cbd5e1 !important;
    }
    
    /* 
       --- CUSTOM CLASSES --- 
    */
    .verdict-banner {
        padding: 1.5rem;
        border-radius: 12px;
        margin-bottom: 2rem;
        text-align: center;
        border: 1px solid transparent;
    }
    .banner-title {
        color: inherit !important; /* Inherit from banner class */
        font-weight: 800;
        font-size: 1.5rem;
    }
    
    /* Status Colors (Must override the global text force) */
    .banner-success { background-color: #ecfdf5 !important; border-color: #a7f3d0 !important; color: #065f46 !important; }
    .banner-warning { background-color: #fffbeb !important; border-color: #fde68a !important; color: #92400e !important; }
    .banner-error   { background-color: #fff1f2 !important; border-color: #fecdd3 !important; color: #be123c !important; }
    
    .status-badge {
        padding: 0.25rem 0.75rem;
        border-radius: 9999px;
        font-weight: 600;
    }
    .status-verified { background-color: #d1fae5; color: #065f46 !important; }
    .status-needs-review { background-color: #fef3c7; color: #92400e !important; }
    .status-rejected { background-color: #ffe4e6; color: #be123c !important; }

</style>
"""
