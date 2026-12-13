from pydantic import BaseModel


class DemoLoginOut(BaseModel):
    fin_code: str
    password: str
    full_name: str
    note: str
