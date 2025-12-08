# Custom CSS for the Provider Validator Agent
# STRICTLY MINIMAL: Only Font Family. No Color Overrides.

CUSTOM_CSS = """
<style>
    /* Google Fonts Import */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');

    /* Global Typography - Only setting the font family */
    html, body, [class*="css"]  {
        font-family: 'Inter', sans-serif;
    }

    /* 
       NOTE: All color/background styling has been removed.
       We rely 100% on Streamlit's native theming (Light/Dark mode)
       to ensure text is ALWAYS visible.
    */

</style>
"""
