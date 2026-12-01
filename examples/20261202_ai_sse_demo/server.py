import asyncio
import json
from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

app = FastAPI()

SECRET_TOKEN = "demo-secret-token"
TOKEN_DELAY = 0.06  # 토큰당 생성 지연 시간(초)


class ChatRequest(BaseModel):
    prompt: str


def build_reply(prompt: str) -> str:
    return (
        f"'{prompt}'에 대한 AI 응답입니다.\n"
        "세 가지 방식 모두 서버의 총 생성 시간은 완전히 동일하지만, "
        "일반 HTTP는 끝날 때까지 기다려야 하고 SSE와 WebSocket은 첫 토큰부터 즉시 화면에 출력됩니다. "
        "이때 단방향 텍스트 스트리밍이라면 기존 HTTP 인증과 인프라를 그대로 쓰는 SSE가 훨씬 단순합니다!"
    )


@app.get("/")
async def index():
    return FileResponse("index.html")


# 1) 일반 HTTP POST: 모든 토큰이 다 만들어질 때까지 대기 후 한 번에 반환
@app.post("/chat-sync")
async def chat_sync(
    req: ChatRequest,
    authorization: str | None = Header(default=None),
):
    if authorization != f"Bearer {SECRET_TOKEN}":
        raise HTTPException(status_code=401, detail="인증 실패")

    reply = build_reply(req.prompt)
    # 스트리밍과 동일한 총 연산 시간 시뮬레이션
    chunks = [reply[i : i + 2] for i in range(0, len(reply), 2)]
    await asyncio.sleep(len(chunks) * TOKEN_DELAY)
    return {"reply": reply}


# 2) SSE (POST + text/event-stream): 일반 HTTP 헤더 인증 + 단기 스트림(완료 후 종료)
async def sse_generator(prompt: str):
    reply = build_reply(prompt)
    for i in range(0, len(reply), 2):
        payload = json.dumps({"token": reply[i : i + 2]}, ensure_ascii=False)
        yield f"data: {payload}\n\n"
        await asyncio.sleep(TOKEN_DELAY)
    yield "data: [DONE]\n\n"


@app.post("/chat-sse")
async def chat_sse(
    req: ChatRequest,
    authorization: str | None = Header(default=None),
):
    if authorization != f"Bearer {SECRET_TOKEN}":
        raise HTTPException(status_code=401, detail="인증 실패")

    return StreamingResponse(
        sse_generator(req.prompt),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# 3) WebSocket: 브라우저 제약으로 커스텀 헤더 불가(쿼리 파라미터 인증) + 응답 후에도 연결 유지(Stateful)
@app.websocket("/ws")
async def chat_ws(websocket: WebSocket, token: str | None = None):
    if token != SECRET_TOKEN:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            reply = build_reply(data["prompt"])
            for i in range(0, len(reply), 2):
                await websocket.send_json({"token": reply[i : i + 2]})
                await asyncio.sleep(TOKEN_DELAY)
            await websocket.send_json({"done": True})
            # SSE와 달리 답변이 끝나도 연결을 닫지 않고 계속 유지(Stateful)
    except WebSocketDisconnect:
        pass