from fastapi import FastAPI
from pydantic import BaseModel
from main import processQuery

app = FastAPI()

class QueryRequest(BaseModel):
    prompt: str

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/query")
def query_stats(req: QueryRequest):
    return processQuery(req.prompt)
