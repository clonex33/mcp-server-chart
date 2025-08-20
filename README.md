# MCP Server Chart

Run the **@antv/mcp-server-chart** MCP server locally using either **SSE** or **Streamable** transport.

---

## 📦 Installation

### Install Globally

```bash
npm install -g @antv/mcp-server-chart
```

Run the server with your preferred transport option:

```bash
# For Streamable transport with custom endpoint
mcp-server-chart --transport streamable
```

Then you can access the server at:

- Streamable transport: `http://localhost:1122/mcp`