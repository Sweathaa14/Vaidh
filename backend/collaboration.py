
import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from auth import get_current_user
from permissions import get_user_matter_role


router = APIRouter(tags=["Real-time Collaboration"])


class MatterConnectionManager:
    def __init__(self):
        self.connections = {}

    async def connect(self, matter_id, user, websocket):
        await websocket.accept()

        if matter_id not in self.connections:
            self.connections[matter_id] = {}

        user_id = user["id"]

        if user_id not in self.connections[matter_id]:
            self.connections[matter_id][user_id] = {
                "user": {
                    "id": user_id,
                    "name": user["name"],
                    "role": get_user_matter_role(user_id, matter_id)
                },
                "sockets": set()
            }

        self.connections[matter_id][user_id]["sockets"].add(websocket)

        await self.broadcast(
            matter_id,
            {
                "type": "presence",
                "event": "user_joined",
                "user": self.connections[matter_id][user_id]["user"],
                "users": self.get_online_users(matter_id)
            }
        )

    def disconnect(self, matter_id, user_id, websocket):
        if matter_id not in self.connections:
            return False

        user_connections = self.connections[matter_id].get(user_id)

        if not user_connections:
            return False

        user_connections["sockets"].discard(websocket)

        if not user_connections["sockets"]:
            del self.connections[matter_id][user_id]

            if not self.connections[matter_id]:
                del self.connections[matter_id]

            return True

        return False

    def get_online_users(self, matter_id):
        matter_connections = self.connections.get(matter_id, {})

        return [
            entry["user"]
            for entry in matter_connections.values()
        ]

    async def send_to_user(self, matter_id, user_id, message):
        user_connections = (
            self.connections.get(matter_id, {}).get(user_id)
        )

        if not user_connections:
            return

        disconnected = []

        for websocket in list(user_connections["sockets"]):
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.append(websocket)

        for websocket in disconnected:
            self.disconnect(matter_id, user_id, websocket)

    async def broadcast(self, matter_id, message, exclude=None):
        matter_connections = self.connections.get(matter_id, {})

        for user_id in list(matter_connections.keys()):
            if exclude and user_id in exclude:
                continue

            await self.send_to_user(
                matter_id,
                user_id,
                message
            )


manager = MatterConnectionManager()


@router.websocket("/ws/matters/{matter_id}")
async def matter_collaboration(websocket: WebSocket, matter_id: str):
    token = websocket.cookies.get("vaidh_session")

    user = get_current_user(token)

    if not user:
        await websocket.close(code=1008)
        return

    role = get_user_matter_role(user["id"], matter_id)

    if not role:
        await websocket.close(code=1008)
        return

    await manager.connect(matter_id, user, websocket)

    try:
        while True:
            raw_message = await websocket.receive_text()

            try:
                message = json.loads(raw_message)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid message format"
                })
                continue

            message_type = message.get("type")

            if message_type == "ping":
                await websocket.send_json({
                    "type": "pong",
                    "timestamp": datetime.now(
                        timezone.utc
                    ).isoformat()
                })

            elif message_type == "document_opened":
                await manager.broadcast(
                    matter_id,
                    {
                        "type": "presence",
                        "event": "document_opened",
                        "user_id": user["id"],
                        "document_id": message.get("document_id")
                    },
                    exclude={user["id"]}
                )

            elif message_type == "document_changed":
                await manager.broadcast(
                    matter_id,
                    {
                        "type": "document_update",
                        "user_id": user["id"],
                        "document_id": message.get("document_id"),
                        "revision_id": message.get("revision_id"),
                        "timestamp": datetime.now(
                            timezone.utc
                        ).isoformat()
                    },
                    exclude={user["id"]}
                )

            else:
                await websocket.send_json({
                    "type": "error",
                    "message": "Unsupported collaboration event"
                })

    except WebSocketDisconnect:
        pass

    finally:
        user_left = manager.disconnect(
            matter_id,
            user["id"],
            websocket
        )

        if user_left:
            await manager.broadcast(
                matter_id,
                {
                    "type": "presence",
                    "event": "user_left",
                    "user_id": user["id"],
                    "users": manager.get_online_users(matter_id)
                }
            )
