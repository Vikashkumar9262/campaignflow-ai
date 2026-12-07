from datetime import datetime
from pydantic import BaseModel, Field, field_validator
import re

class CustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    city: str = Field(min_length=1, max_length=80)
    spend: float = Field(default=0, ge=0, le=1e9)
    consent: bool = False
    @field_validator('email')
    @classmethod
    def normalize(cls, v):
        v = v.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', v):
            raise ValueError('Invalid email')
        return v

class CampaignIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    subject_a: str = Field(min_length=1, max_length=200)
    subject_b: str = Field(default='', max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    city: str = Field(default='', max_length=80)
    min_spend: float = Field(default=0, ge=0, le=1e9)

class ScheduleIn(BaseModel):
    scheduled_at: datetime

class GenerateIn(BaseModel):
    product: str = Field(min_length=1, max_length=200)
    offer: str = Field(min_length=1, max_length=200)
    tone: str = Field(default='Professional', max_length=50)
