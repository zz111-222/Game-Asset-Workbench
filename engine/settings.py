from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Sprite(Settings):
    module: Literal["sprite"] = "sprite"
    fps: float = Field(12, ge=1, le=60)
    start: float = Field(0, ge=0, le=86400)
    limit: int = Field(120, ge=1, le=240)
    key: bool = False
    color: str = Field("#ffffff", pattern=r"^#[a-fA-F0-9]{6}$")
    tolerance: int = Field(24, ge=0, le=240)
    softness: int = Field(40, ge=0, le=200)
    despill: int = Field(90, ge=0, le=100)
    align: Literal["feet", "center", "none"] = "feet"
    pixel: int = Field(1, ge=1, le=16)
    columns: int = Field(4, ge=1, le=32)
    padding: int = Field(2, ge=0, le=32)
    targets: list[Literal["godot", "unity", "rpgmaker"]] = Field(
        default_factory=lambda: ["godot", "unity", "rpgmaker"], max_length=3
    )
    character: bool = False


class Art(Settings):
    module: Literal["art"] = "art"
    mode: Literal["tile", "portrait", "icon", "slice"] = "tile"
    blend: int = Field(24, ge=0, le=48)
    strength: float = Field(3, ge=0, le=12)
    invert_y: bool = False
    width: int = Field(512, ge=16, le=4096)
    height: int = Field(640, ge=16, le=4096)
    guide: int = Field(90, ge=10, le=100)
    center: int = Field(50, ge=5, le=95)
    reference: Literal["feet", "top", "middle"] = "feet"
    size: int = Field(256, ge=16, le=4096)
    margin: int = Field(12, ge=0, le=45)
    left: int = Field(12, ge=0, le=4095)
    right: int = Field(12, ge=0, le=4095)
    top: int = Field(12, ge=0, le=4095)
    bottom: int = Field(12, ge=0, le=4095)
    stretch_w: int = Field(480, ge=8, le=4096)
    stretch_h: int = Field(160, ge=8, le=4096)


class Audio(Settings):
    module: Literal["audio"] = "audio"
    mode: Literal["sfx", "bgm"] = "sfx"
    trim: bool = True
    threshold: int = Field(0, ge=0, le=32767)
    lead: int = Field(0, ge=0, le=2000)
    normalize: bool = True
    loudness: float = Field(-16, ge=-36, le=-6)
    variants: int = Field(3, ge=0, le=12)
    pitch: float = Field(3, ge=0, le=12)
    cutoff: int = Field(9500, ge=500, le=20000)
    start_ms: int = Field(0, ge=0, le=900000)
    end_ms: int = Field(0, ge=0, le=900000)
    fade_ms: int = Field(140, ge=1, le=5000)
    formats: list[Literal["wav", "ogg"]] = Field(default_factory=lambda: ["wav", "ogg"], min_length=1, max_length=2)


Options = Annotated[Sprite | Art | Audio, Field(discriminator="module")]


class Operation(Settings):
    asset: str
    options: Options
    original: bool = False
    index: int = Field(0, ge=0, le=9999)
    variant: int = Field(0, ge=0, le=12)
