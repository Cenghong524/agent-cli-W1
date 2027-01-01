"""main.py —— W1 周六：把 Agent 包成 HTTP 服务（FastAPI）。

启动：
  uv run uvicorn main:app --reload

接口：
  GET  /health          健康检查
  POST /chat            {"question": "..."} -> {"answer": "..."}
  POST /chat/stream     SSE 流，一步步推工具调用事件，最后推 final
"""
import json

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from async_agent import arun, arun_events

app = FastAPI(title="agent-cli-w1", version="0.1.0")


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class ChatOut(BaseModel):
    answer: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatOut)
async def chat(body: ChatIn):
    answer = await arun(body.question)
    return ChatOut(answer=answer)


@app.post("/chat/stream")
async def chat_stream(body: ChatIn):
    async def gen():
        async for ev in arun_events(body.question):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
