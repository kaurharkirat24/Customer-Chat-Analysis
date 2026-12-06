from pydantic import BaseModel


class MockEmailPayload(BaseModel):
    email: str
    name: str
    message: str
