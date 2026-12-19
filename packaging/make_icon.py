"""Original dark tile with a three-face pixel cube."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def draw():
    image = Image.new("RGBA",(512,512))
    p = ImageDraw.Draw(image)
    p.rounded_rectangle((8,8,503,503),116,fill="#171822",outline="#353649",width=9)
    p.polygon([(256,76),(421,167),(256,258),(91,167)],fill="#c0acff")
    p.polygon([(91,189),(246,275),(246,448),(91,359)],fill="#8662fa")
    p.polygon([(266,275),(421,189),(421,359),(266,448)],fill="#a584ff")
    p.polygon([(256,146),(320,181),(256,216),(192,181)],fill="#463193")
    p.polygon([(285,314),(348,279),(348,346),(285,381)],fill="#23194d")
    p.polygon([(111,225),(154,249),(154,293),(111,269)],fill="#8af2dd")
    return image


def generate_icon():
    art = draw()
    art.save(ROOT/"packaging"/"app.ico",sizes=[(s,s) for s in (16,20,24,32,40,48,64,96,128,256)])
    art.resize((96,96),Image.Resampling.LANCZOS).save(ROOT/"web"/"logo.png")


if __name__ == "__main__":
    generate_icon()
