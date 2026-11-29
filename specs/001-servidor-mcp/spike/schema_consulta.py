import asyncio, json, sys
from pathlib import Path
from pydantic import BaseModel
from mcp.server.mcpserver import MCPServer

class ConflitoOut(BaseModel):
    id: str
    inicio: str
    fim: str
    responsavel: str

class Disponibilidade(BaseModel):
    sala: str
    livre: bool
    conflitos: list[ConflitoOut]

mcp = MCPServer("central-de-salas", version="1.0.0")

def consultar_disponibilidade(sala: str, inicio: str, fim: str) -> Disponibilidade:
    raise NotImplementedError

mcp.add_tool(consultar_disponibilidade, description="Diz se uma sala esta livre no intervalo, e quais reservas conflitam.")
tools = asyncio.run(mcp.list_tools())
got = tools[0].model_dump(mode="json", by_alias=True, exclude_none=True)
w1 = json.loads((Path(sys.argv[1]) / "exemplos/wire/01-tools-list.json").read_text(encoding="utf-8"))
exp = w1["response"]["body"]["result"]["tools"][1]
print("consultar_disponibilidade igual a W01:", got == exp)
if got != exp:
    print(json.dumps(got, indent=1)); print(json.dumps(exp, indent=1))
