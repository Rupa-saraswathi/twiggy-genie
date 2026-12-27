*# Architecture*



*```text*

*Genie Web UI (static/index.html) / External MCP Client*

&#x20;               *│  Bearer JWT Auth*

&#x20;               *▼*

&#x20;    *FastAPI App (backend/main.py)*

&#x20;     *├── REST API (/api/eval/token, /api/chat, /api/cart, /api/preview, /api/place)*

&#x20;     *└── Streamable HTTP MCP Server (/mcp)*

&#x20;               *│*

&#x20;               *▼*

&#x20;    *Guardrails Layer (backend/guardrails.py)*

&#x20;     *├── Diet enforcement (veg / jain / eggetarian / nonveg)*

&#x20;     *├── Allergen conflict blocking*

&#x20;     *├── Closed-restaurant rejection*

&#x20;     *└── Haversine ETA calculation (prep\_minutes + distance\_km \* 3)*

&#x20;               *│*

&#x20;               *▼*

&#x20;    *SQLite Database (backend/twiggy.db)*

