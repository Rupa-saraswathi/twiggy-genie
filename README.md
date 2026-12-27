*# Twiggy Genie · MCP Food Assistant*



*Order food safely over \*\*Model Context Protocol (MCP)\*\* using a FastAPI commerce backend, a Streamable HTTP MCP server (`/mcp`), and the Genie web app.*



*## Setup (Local)*

*```bash*

*git clone \[https://github.com/Rupa-saraswathi/twiggy-genie.git](https://github.com/Rupa-saraswathi/twiggy-genie.git)*

*cd twiggy-genie*

*python -m venv backend/venv*

*backend/venv/Scripts/activate*

*pip install -r backend/requirements.txt*

*python backend/seed.py*

*cd backend*

*uvicorn main:app --reload --port 8000*

