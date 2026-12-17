"""Render the local DEM and modern rivers on the equirectangular grid of PostingAtlas."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

data = Path(__file__).resolve().parents[1] / 'web/public/data'
bbox = json.loads((data / 'dem/theatre.json').read_text())['bbox']
pixels = np.asarray(Image.open(data / 'dem/theatre.png')).astype(float)
elevation = pixels[:, :, 0]*256 + pixels[:, :, 1] + pixels[:, :, 2]/256 - 32768
height, width = elevation.shape
merc = lambda y: np.arcsinh(np.tan(np.radians(y)))
top = merc(bbox['north'])
x = (np.linspace(110, 122, 1200) - bbox['west']) / (bbox['east'] - bbox['west'])
y = (top - merc(np.linspace(36, 27, 1080))) / (top - merc(bbox['south']))
z = elevation[np.ix_(np.rint(y*(height-1)).astype(int), np.rint(x*(width-1)).astype(int))]
dy, dx = np.gradient(z)
light = np.clip((dx+dy)*0.22,-24,50) + np.clip(z/35,0,34)
rgb = np.array([30,54,55]) + light[:, :, None] * [0.89,1.05,0.83]
rgb[z < -2] = [15,29,36]
image = Image.fromarray(np.clip(rgb,0,255).astype('uint8')).filter(ImageFilter.GaussianBlur(.8))
draw = ImageDraw.Draw(image)
for line in json.loads((data/'geo/rivers.json').read_text())['lines']:
    draw.line([((x-110)*100,(36-y)*120) for x,y in line], fill='#54858f', width=2)
image.save(data / 'posting-map.png')
